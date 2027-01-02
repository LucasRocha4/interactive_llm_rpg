import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from app.models import Campaign, Character
from app.views import _estado_campanha
from app.pipeline.narrador_ia import narrar_resultado, narracao_compativel_com_motor, narrativa_fallback
from app.pipeline.parser_ia import criar_cena_atual
from app.pipeline.schemas import AlvoJogador, IntentJogador


class TestTurnoCampanha(TestCase):
    def setUp(self):
        dono = get_user_model().objects.create_user(email='turnos@example.com')
        self.campanha = Campaign.objects.create(
            dono=dono, nome='A clareira', abertura='A lua ilumina a mata. O que você faz?',
        )
        self.ficha = Character.objects.create(
            campanha=self.campanha, nome='Bongo', pelagem_id='marrom',
            oficio_id='lutador', defeito_id='cheiro_de_pantano',
            equipamentos=['machado_de_pedra'],
        )
        self.client.force_login(dono)
        self.url = reverse('turno_campanha')

    def enviar(self, **payload):
        return self.client.post(
            self.url, {'campanha_id': self.campanha.pk, **payload},
            content_type='application/json',
        )

    def estado(self):
        self.campanha.refresh_from_db()
        return self.campanha.estado_jogo

    def test_estado_mostra_favorita_equipada_com_fallback_para_outra_arma(self):
        self.ficha.equipamentos = ['machado_de_pedra', 'lanca_de_graveto']
        self.ficha.arma_favorita_id = 'lanca_de_graveto'
        self.ficha.save(update_fields=('equipamentos', 'arma_favorita_id'))
        cena = criar_cena_atual(self.ficha.para_estado_motor())
        dados = _estado_campanha(self.campanha, self.ficha, cena)
        self.assertEqual(dados['personagem']['equipamento'], 'lanca_de_graveto')

        self.ficha.equipamentos = ['machado_de_pedra']
        self.ficha.save(update_fields=('equipamentos',))
        dados = _estado_campanha(self.campanha, self.ficha, cena)
        self.assertEqual(dados['personagem']['equipamento'], 'machado_de_pedra')

    @patch('app.pipeline.narrador_ia.narrar_resultado', side_effect=narrativa_fallback)
    def test_proxima_cena_exige_objetivo_e_realmente_muda_o_encontro(self, narrador):
        resposta = self.enviar(acao='quero seguir pra proxima cena')
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(self.estado()['cena']['objetivo'], 'derrotar:rato_01')
        self.assertEqual([i['id'] for i in resposta.json()['inimigos']], ['rato_01'])

        cena = criar_cena_atual(self.ficha.para_estado_motor())
        cena['inimigos'][0]['coracoes']['atual'] = 1
        self.campanha.estado_jogo = {'cena': cena}
        self.campanha.save(update_fields=('estado_jogo',))
        ataque = IntentJogador(
            intencao='atacar', acao_id='golpear', equipamento_id='machado_de_pedra',
            alvo=AlvoJogador(tipo='inimigo', id='rato_01'),
        )
        with patch('app.pipeline.parser_ia.interpretar_acao', return_value=ataque):
            pendencia = self.enviar(acao='Ataco o rato').json()['rolagem_pendente']
        with patch('app.motor.regras_engine.random.Random.randint', return_value=18):
            dados = self.enviar(rolagem_id=pendencia).json()
        dados = {**dados, **self.enviar(narrar=True).json()}
        self.assertEqual(dados['rolagens'], [18])
        self.assertEqual(dados['totais_testes'], [21])
        self.assertNotIn('D20', dados['narracao'])
        self.assertIn('Rato Selvagem', dados['narracao'])
        self.assertIn('derrotado', dados['narracao'])
        self.assertFalse(narracao_compativel_com_motor(narrador.call_args.args[0], 'O dado caiu em 21.'))
        self.assertIn('próxima cena', dados['objetivo'])

        proxima = self.enviar(acao='próxima cena')
        self.assertEqual(proxima.status_code, 200)
        self.assertEqual(proxima.json()['rolagens'], [])
        self.assertEqual(proxima.json()['local_atual'], 'Margem do Rio')
        self.assertEqual([i['id'] for i in proxima.json()['inimigos']], ['cobra_margem_01'])
        self.assertEqual(self.estado()['cena']['objetivo'], 'derrotar:cobra_margem_01')
        pagina = self.client.get(reverse('jogo_campanha', args=[self.campanha.pk]))
        self.assertContains(pagina, 'Margem do Rio')
        self.assertContains(pagina, 'Cobra-d')
        self.assertNotContains(pagina, 'Rato Selvagem')

    @patch('app.pipeline.narrador_ia.narrar_resultado')
    @patch('app.pipeline.parser_ia.interpretar_acao')
    def test_narracao_do_turno_atual_chega_na_mesma_resposta(self, parser, narrador):
        parser.side_effect = [
            IntentJogador(intencao='mover', alvo=AlvoJogador(tipo='local', id='rio')),
            IntentJogador(intencao='investigar', alvo=AlvoJogador(tipo='objeto', id='barril_01')),
        ]
        cena = criar_cena_atual(self.ficha.para_estado_motor())
        self.campanha.estado_jogo = {'cena': cena}
        self.campanha.save(update_fields=('estado_jogo',))
        narrador.side_effect = ['Você segue até o rio.', 'Você examina o barril.']
        primeira = self.enviar(acao='Vou para o <rio>')
        segunda = self.enviar(acao='Examino o barril')
        self.assertEqual(primeira.json()['narracao'], 'Você segue até o rio.')
        self.assertEqual(segunda.json()['narracao'], 'Você examina o barril.')
        self.assertIsNone(primeira.json()['rolagem_pendente'])
        self.assertIsNone(segunda.json()['rolagem_pendente'])
        self.assertEqual(primeira.json()['rolagens'], [])
        self.assertEqual(self.estado()['cena']['turno'], 2)
        self.assertEqual(self.estado()['historico'][0]['texto'], 'Vou para o <rio>')
        self.assertEqual(primeira.json()['ultimas_acoes'], ['Vou para o <rio>'])
        self.assertEqual(segunda.json()['ultimas_acoes'], ['Examino o barril', 'Vou para o <rio>'])

        resultado = narrador.call_args.args[0]
        self.assertEqual(resultado.alvo_narrativo, 'Barril')
        self.assertEqual(resultado.historico_narrativo[0]['narracao'], 'Você segue até o rio.')
        cliente = Mock()
        cliente.models.list.return_value = []
        cliente.models.generate_content.return_value = SimpleNamespace(text='Você vê marcas na madeira.')
        narrar_resultado(resultado, cliente=cliente)
        dados = json.loads(cliente.models.generate_content.call_args.kwargs['contents'])['resultado_do_motor']
        self.assertEqual(dados['abertura_salva'], '')
        self.assertEqual(dados['turnos_anteriores'][0]['alvo'], 'Rio')
        self.assertEqual(dados['turnos_anteriores'][0]['jogador'], 'Vou para o <rio>')
        enviado = json.loads(cliente.models.generate_content.call_args.kwargs['contents'])
        self.assertEqual(enviado['fala_do_jogador'], 'Examino o barril')

        pagina = self.client.get(reverse('jogo_campanha', args=[self.campanha.pk]))
        self.assertContains(pagina, 'Você examina o barril.')
        self.assertContains(pagina, '<li>Examino o barril</li>', html=True)
        self.assertContains(pagina, '<li>Vou para o &lt;rio&gt;</li>', html=True)
        self.assertNotContains(pagina, '<rio>')
        with patch('app.pipeline.narrador_ia.gerar_abertura') as gerar_abertura:
            repetida = self.client.post(
                reverse('iniciar_jogo'), {'campanha_id': self.campanha.pk, 'tema_inicial': ''},
            )
        gerar_abertura.assert_not_called()
        self.assertEqual(repetida.json()['narracao'], 'Você examina o barril.')

    def test_pagina_recarregada_com_narracao_pendente_avisa_o_front_para_retomar(self):
        cena = criar_cena_atual(self.ficha.para_estado_motor())
        resultado = {'status': 'executado', 'sucesso': True, 'acao_executada': 'golpear'}
        self.campanha.estado_jogo = {'cena': cena, 'narracao_pendente': {'resultado': resultado, 'historico': False}}
        self.campanha.save(update_fields=('estado_jogo',))
        pagina = self.client.get(reverse('jogo_campanha', args=[self.campanha.pk]))
        self.assertContains(pagina, '"narracao_pendente": true')
        # ...e o turno novo segue bloqueado até a narração terminar
        self.assertEqual(self.enviar(acao='Outra ação').status_code, 409)

    @patch('app.pipeline.narrador_ia.narrar_resultado', return_value='O rato cambaleia.')
    @patch('app.pipeline.parser_ia.interpretar_acao')
    @patch('app.motor.regras_engine.random.Random.randint', return_value=14)
    def test_dado_so_rola_na_confirmacao_do_teste_pendente(self, sorteio, parser, narrador):
        cena = criar_cena_atual(self.ficha.para_estado_motor())
        cena['inimigos'][0]['coracoes']['atual'] = 20
        self.campanha.estado_jogo = {'cena': cena}
        self.campanha.save(update_fields=('estado_jogo',))
        parser.return_value = IntentJogador(
            intencao='atacar', acao_id='golpear',
            equipamento_id='machado_de_pedra', alvo=AlvoJogador(tipo='inimigo', id='rato_01'),
        )
        self.assertEqual(self.enviar(rolagem_id='a' * 32).status_code, 409)
        primeira = self.enviar(acao='Ataco o rato')
        self.assertEqual(primeira.status_code, 200)
        dados = primeira.json()
        pendencia = dados['rolagem_pendente']
        self.assertTrue(pendencia)
        self.assertEqual(dados['rolagens'], [])
        self.assertEqual(dados['reacoes_inimigos'], [])
        self.assertEqual(dados['ultimas_acoes'], [])
        self.assertNotIn('historico', self.estado())
        self.assertEqual(dados['inimigos'][0]['coracoes']['atual'], 20)
        sorteio.assert_not_called()
        narrador.assert_not_called()

        pagina = self.client.get(reverse('jogo_campanha', args=[self.campanha.pk]))
        self.assertContains(pagina, pendencia)
        self.assertEqual(self.enviar(acao='Outra ação').status_code, 409)
        self.assertEqual(self.enviar(rolagem_id='b' * 32).status_code, 409)
        sorteio.assert_not_called()

        resolvida = self.enviar(rolagem_id=pendencia, rolagem=20)
        self.assertEqual(resolvida.status_code, 200)
        self.assertEqual(resolvida.json()['rolagens'], [14])
        self.assertEqual(len(resolvida.json()['reacoes_inimigos']), 1)
        self.assertEqual(
            resolvida.json()['reacoes_inimigos'][0]['inimigo_id'],
            'rato_01',
        )
        self.assertEqual(resolvida.json()['ultimas_acoes'], ['Ataco o rato'])
        self.assertIsNone(resolvida.json()['rolagem_pendente'])
        self.assertEqual(self.enviar(rolagem_id=pendencia).status_code, 409)
        self.assertEqual(sorteio.call_count, 2)
        parser.assert_called_once()
        # O dado já tem o número; o narrador ainda não foi chamado e o turno novo fica bloqueado.
        self.assertTrue(resolvida.json()['narracao_pendente'])
        self.assertEqual(resolvida.json()['tipo_acao'], 'atacar')
        narrador.assert_not_called()
        self.assertEqual(self.enviar(acao='Outra ação').status_code, 409)
        # 2ª etapa: o narrador recebe o resultado completo (rolagens, reações, fatos) de uma só vez.
        narrada = self.enviar(narrar=True)
        self.assertEqual(narrada.status_code, 200)
        self.assertEqual(narrada.json()['narracao'], 'O rato cambaleia.')
        self.assertFalse(narrada.json()['narracao_pendente'])
        narrador.assert_called_once()
        enviado = narrador.call_args.args[0]
        self.assertEqual(enviado.acao_executada, 'golpear')
        self.assertTrue(enviado.rolagens and enviado.reacoes_inimigos)
        self.assertEqual(self.estado()['historico'][-1]['narracao'], 'O rato cambaleia.')
        self.assertEqual(self.enviar(narrar=True).status_code, 409)
        estado = self.estado()
        self.assertEqual(estado['cena']['turno'], 1)
        coracoes = estado['cena']['inimigos'][0]['coracoes']['atual']
        self.assertLess(coracoes, 20)

        parser.return_value = IntentJogador(intencao='mover', alvo=AlvoJogador(tipo='local', id='rio'))
        seguinte = self.enviar(acao='Vou para o rio')
        self.assertEqual(seguinte.json()['inimigos'][0]['coracoes']['atual'], coracoes)
        self.assertIsNone(seguinte.json()['rolagem_pendente'])
        self.assertEqual(seguinte.json()['rolagens'], [])
        self.assertEqual(len(seguinte.json()['reacoes_inimigos']), 1)
        self.assertEqual(self.estado()['cena']['turno'], 2)
