import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from app.models import Campaign, Character


class TestIsolamentoCampanhas(TestCase):
    def setUp(self):
        usuarios = get_user_model().objects
        self.usuario_a = usuarios.create_user(email='jogador-a@example.com')
        self.usuario_b = usuarios.create_user(email='jogador-b@example.com')
        self.campanha_a, self.ficha_a = self.criar_campanha(
            self.usuario_a, 'Campanha de A', 'Bongo de A',
        )
        self.campanha_b, self.ficha_b = self.criar_campanha(
            self.usuario_b, 'Campanha de B', 'Bongo de B',
        )
        self.cliente_a = self.client_class()
        self.cliente_a.force_login(self.usuario_a)

    def criar_campanha(self, dono, nome, nome_ficha):
        campanha = Campaign.objects.create(
            dono=dono, nome=nome, abertura='A aventura começou.',
            estado_jogo={'estado': nome},
        )
        ficha = Character.objects.create(
            campanha=campanha, nome=nome_ficha, pelagem_id='marrom',
            oficio_id='lutador', defeito_id='cheiro_de_pantano',
            ouro=7, inventario={'pedra': 2},
        )
        return campanha, ficha

    def postar_json(self, cliente, url, payload):
        return cliente.post(
            url, data=json.dumps(payload), content_type='application/json',
        )

    def test_lista_campanhas_e_isolada_por_usuario(self):
        for usuario, propria, alheia in (
            (self.usuario_a, 'Campanha de A', 'Campanha de B'),
            (self.usuario_b, 'Campanha de B', 'Campanha de A'),
        ):
            cliente = self.client_class()
            cliente.force_login(usuario)
            resposta = cliente.get(reverse('campanhas'))
            self.assertContains(resposta, propria)
            self.assertNotContains(resposta, alheia)

    @patch('app.pipeline.parser_ia.interpretar_acao')
    @patch('app.pipeline.narrador_ia.narrar_resultado')
    @patch('app.pipeline.narrador_ia.gerar_abertura')
    def test_rotas_de_jogo_rejeitam_campanha_alheia_sem_chamar_gemini(
        self, gerar_abertura, narrar_resultado, interpretar_acao,
    ):
        jogo = reverse('jogo_campanha', args=[self.campanha_b.pk])
        self.assertEqual(self.cliente_a.get(jogo).status_code, 404)

        iniciar = self.postar_json(self.cliente_a, reverse('iniciar_jogo'), {
            'campanha_id': self.campanha_b.pk,
            'tema_inicial': 'Uma aventura na mata.',
        })
        self.assertEqual(iniciar.status_code, 404)

        turno_url = reverse('turno_campanha')
        for dados in (
            {'acao': 'Ataco o rato'},
            {'rolagem_id': 'a' * 32},
            {'escolha_cenario': 'aceitar_poder'},
        ):
            with self.subTest(dados=dados):
                resposta = self.postar_json(
                    self.cliente_a,
                    turno_url,
                    {'campanha_id': self.campanha_b.pk, **dados},
                )
                self.assertEqual(resposta.status_code, 404)

        gerar_abertura.assert_not_called()
        narrar_resultado.assert_not_called()
        interpretar_acao.assert_not_called()
        self.campanha_b.refresh_from_db()
        self.ficha_b.refresh_from_db()
        self.assertEqual(self.campanha_b.estado_jogo, {'estado': 'Campanha de B'})
        self.assertEqual(self.campanha_b.abertura, 'A aventura começou.')
        self.assertEqual(self.ficha_b.nome, 'Bongo de B')
        self.assertEqual(self.ficha_b.ouro, 7)
        self.assertEqual(self.ficha_b.inventario, {'pedra': 2})

    def test_exclusao_de_campanha_alheia_nao_altera_dados(self):
        url = reverse('excluir_campanha', args=[self.campanha_b.pk])
        self.assertEqual(self.cliente_a.get(url).status_code, 404)
        self.assertEqual(self.cliente_a.post(url).status_code, 404)
        self.assertTrue(Campaign.objects.filter(pk=self.campanha_b.pk).exists())
        self.assertTrue(Character.objects.filter(pk=self.ficha_b.pk).exists())
        self.ficha_b.refresh_from_db()
        self.assertEqual(self.ficha_b.nome, 'Bongo de B')

    def test_rotas_protegidas_redirecionam_usuario_sem_login(self):
        urls = (
            (reverse('campanhas'), 'GET'),
            (reverse('jogo_campanha', args=[self.campanha_a.pk]), 'GET'),
            (reverse('iniciar_jogo'), 'POST'),
            (reverse('turno_campanha'), 'POST'),
            (reverse('excluir_campanha', args=[self.campanha_a.pk]), 'GET'),
            (reverse('excluir_campanha', args=[self.campanha_a.pk]), 'POST'),
        )
        cliente = self.client_class()
        for url, metodo in urls:
            with self.subTest(url=url, metodo=metodo):
                resposta = (
                    cliente.get(url)
                    if metodo == 'GET'
                    else cliente.post(url, data='{}', content_type='application/json')
                )
                self.assertEqual(resposta.status_code, 302)
                self.assertTrue(resposta['Location'].startswith(reverse('login')))
