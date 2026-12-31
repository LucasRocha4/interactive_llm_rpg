from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from app.models import Campaign, Character


class TestFichaPersonagem(TestCase):
    def setUp(self):
        usuarios = get_user_model().objects
        self.dono = usuarios.create_user(email='ficha-dono@example.com')
        self.outro = usuarios.create_user(email='ficha-outro@example.com')
        self.campanha = Campaign.objects.create(dono=self.dono, nome='A Mata')
        self.ficha = Character.objects.create(
            campanha=self.campanha,
            nome='Bongo',
            pelagem_id='marrom',
            oficio_id='atirador',
            defeito_id='rosto_marcado',
            ouro=12,
            divida=3,
            coracoes={'atual': 4, 'maximo': 6},
            infeccao={'atual': 2, 'maximo': 5},
            equipamentos=['estilingue', 'escudo_de_tampa'],
            inventario={'pedra': 2, 'banana_curativa': 0},
            condicoes=['cego', 'caido'],
            tecnicas_disponiveis=['atirador_n1_pedrada_certeira'],
        )
        self.url = reverse('ficha_personagem', args=[self.campanha.pk])
        self.client.force_login(self.dono)

    def test_dono_ve_dados_da_ficha_com_nomes_legiveis(self):
        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)
        for texto in (
            'Bongo', 'Nível 1', 'Marrom', 'Atirador', 'Rosto Marcado',
            'Garra: 2', 'Manha: 2', 'Pulo: 3', 'Acaso: 1', 'Defesa: 13',
            'Corações: 4/6', 'Infecção: 2/5', 'Ouro: 12', 'Dívida: 3',
            'Estilingue', 'Escudo de tampa', 'Pedra: 2', 'Cego', 'Caido',
            'Pedrada Certeira', 'ataque de estilingue com vantagem',
        ):
            with self.subTest(texto=texto):
                self.assertContains(resposta, texto)
        self.assertNotContains(resposta, 'banana_curativa')
        self.assertNotContains(resposta, 'atirador_n1_pedrada_certeira')
        self.assertNotContains(resposta, 'machado_de_pedra')

    def test_outro_usuario_recebe_404_em_get_e_post_sem_alterar_ficha(self):
        self.client.force_login(self.outro)
        antes = self.ficha.para_estado_motor()

        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url, {'nome': 'Invadido'}).status_code, 404)

        self.ficha.refresh_from_db()
        self.assertEqual(self.ficha.para_estado_motor(), antes)

    def test_usuario_sem_login_e_redirecionado(self):
        self.client.logout()
        resposta_get = self.client.get(self.url)
        resposta_post = self.client.post(self.url, {'nome': 'Novo nome'})
        destino = f'{reverse("login")}?next={self.url}'
        self.assertRedirects(resposta_get, destino)
        self.assertRedirects(resposta_post, destino)

    def test_editar_nome_remove_espacos_nas_pontas(self):
        resposta = self.client.post(self.url, {'nome': '  Kiko  '})

        self.assertRedirects(resposta, self.url)
        self.ficha.refresh_from_db()
        self.assertEqual(self.ficha.nome, 'Kiko')

    def test_nome_vazio_ou_acima_do_limite_nao_e_salvo(self):
        for nome in ('', ' ' * 3, 'x' * 101):
            with self.subTest(tamanho=len(nome)):
                resposta = self.client.post(self.url, {'nome': nome})
                self.assertEqual(resposta.status_code, 200)
                self.assertTrue(resposta.context['form'].errors)
                self.ficha.refresh_from_db()
                self.assertEqual(self.ficha.nome, 'Bongo')

    def test_campos_extras_no_post_nao_alteram_estado_da_ficha(self):
        resposta = self.client.post(self.url, {
            'nome': 'Kiko',
            'ouro': '999',
            'atributos': '{"garra": 99}',
            'coracoes': '{"atual": 99, "maximo": 99}',
            'equipamentos': 'machado_de_pedra',
            'inventario': '{"coco": 999}',
        })

        self.assertRedirects(resposta, self.url)
        self.ficha.refresh_from_db()
        self.assertEqual(self.ficha.nome, 'Kiko')
        self.assertEqual(self.ficha.ouro, 12)
        self.assertEqual(self.ficha.atributos, {
            'garra': 2, 'manha': 2, 'pulo': 3, 'acaso': 1,
        })
        self.assertEqual(self.ficha.coracoes, {'atual': 4, 'maximo': 6})
        self.assertEqual(self.ficha.equipamentos, ['estilingue', 'escudo_de_tampa'])
        self.assertEqual(self.ficha.inventario, {'pedra': 2, 'banana_curativa': 0})

    def test_campanha_sem_ficha_redireciona_para_campanhas(self):
        sem_ficha = Campaign.objects.create(dono=self.dono, nome='Sem ficha')
        url = reverse('ficha_personagem', args=[sem_ficha.pk])

        self.assertRedirects(self.client.get(url), reverse('campanhas'))
