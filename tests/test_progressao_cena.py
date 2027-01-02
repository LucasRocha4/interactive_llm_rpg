import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from app.cenarios import carregar_cenario, criar_cena_campanha
from app.models import Campaign, Character
from app.motor.progressao import (
    aplicar_cena_do_cenario, contexto_para_parser, processar_progressao,
)
from app.pipeline.narrador_ia import (
    narracao_compativel_com_motor,
    narrar_resultado,
    narrativa_fallback,
)
from app.pipeline.parser_ia import interpretar_acao
from app.pipeline.schemas import AlvoJogador, IntentJogador, ResultadoMotor


def intent(*, destino=None, sinais=(), intencao='mover', **extra):
    return IntentJogador(
        intencao=intencao, alvo=AlvoJogador(tipo='nenhum'),
        destino_cena_id=destino, sinais_detectados=list(sinais), **extra,
    )


@patch('app.pipeline.narrador_ia.narrar_resultado', side_effect=narrativa_fallback)
class TestLiberdadeNaTaverna(TestCase):
    """Fluxo completo: Parser (mockado) → progressão/motor → narradora (fallback)."""

    def setUp(self):
        dono = get_user_model().objects.create_user(email='auria@example.com')
        self.campanha = Campaign.objects.create(dono=dono, nome='Auria')
        self.ficha = Character.objects.create(
            campanha=self.campanha, nome='Bongo', pelagem_id='marrom',
            oficio_id='lutador', defeito_id='cheiro_de_pantano',
            equipamentos=['machado_de_pedra'],
        )
        self.client.force_login(dono)
        resposta = self.client.post(
            reverse('iniciar_jogo'),
            {'campanha_id': self.campanha.pk, 'cenario_id': 'auria'},
            content_type='application/json',
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('Escoltar a carga', resposta.json()['objetivo'])

    def turno(self, texto, parser_intent):
        with patch('app.pipeline.parser_ia.interpretar_acao', return_value=parser_intent):
            return self.client.post(
                reverse('turno_campanha'),
                {'campanha_id': self.campanha.pk, 'acao': texto},
                content_type='application/json',
            )

    def estado(self):
        self.campanha.refresh_from_db()
        return self.campanha.estado_jogo

    def missao(self):
        return self.estado()['missoes']['entregar_carga']

    def derrotar_inimigos(self):
        estado = self.estado()
        for inimigo in estado['cena']['inimigos']:
            inimigo['coracoes']['atual'] = 0
        self.campanha.estado_jogo = estado
        self.campanha.save(update_fields=('estado_jogo',))

    def falar(self, texto, *, dado=None, alvo='taverneiro_auria', **extra):
        """Fala com um NPC; ``dado`` confirma a rolagem que a fala exigir."""
        pedido = IntentJogador(intencao='falar', alvo=AlvoJogador(tipo='npc', id=alvo), **extra)
        return self.com_dado(self.turno(texto, pedido), dado)

    def atacar(self, alvo, dado):
        pedido = IntentJogador(
            intencao='atacar', acao_id='golpear', equipamento_id='machado_de_pedra',
            alvo=AlvoJogador(tipo='npc', id=alvo),
        )
        return self.com_dado(self.turno(f'ataco {alvo}', pedido), dado)

    def com_dado(self, resposta, dado):
        pendente = resposta.json()['rolagem_pendente']
        self.assertEqual(pendente is not None, dado is not None)
        if dado is None:
            return resposta.json()
        def postar(**corpo):
            return self.client.post(
                reverse('turno_campanha'), {'campanha_id': self.campanha.pk, **corpo},
                content_type='application/json',
            ).json()
        with patch('app.motor.regras_engine.random.Random.randint', return_value=dado):
            dados = postar(rolagem_id=pendente)
        # O número do dado sai primeiro; a narração é a 2ª etapa e só então o turno está completo.
        return {**dados, **postar(narrar=True)} if dados.get('narracao_pendente') else dados

    def test_pedido_absurdo_e_recusado_sem_dado_e_irrita(self, _narrador):
        dados = self.falar(
            'mil peças de ouro e vou!', abordagem='pechinchar', valor_pedido=1000,
            sinais_detectados=['missao_escolta_aceita'],
        )
        self.assertIn('1000 peças', dados['narracao'])
        self.assertIn('continua em 8 peças', dados['narracao'])
        self.assertEqual(self.missao(), 'disponivel')
        self.assertIn('Parece irritado', dados['npcs'][0]['descricao'])

    def test_pechincha_com_sucesso_vale_no_pagamento(self, _narrador):
        dados = self.falar('faz por 11?', dado=18, abordagem='pechinchar', valor_pedido=11)
        self.assertIn('11 peças', dados['narracao'])
        self.assertIn('Pagamento combinado: 11 peças.', dados['objetivo'])
        self.turno('vamos', intent(destino='carroca', sinais=['missao_escolta_aceita']))
        self.turno('estrada', intent(destino='estrada_espinha'))
        self.derrotar_inimigos()
        ouro = Character.objects.get(pk=self.ficha.pk).ouro
        dados = self.turno('fenda', intent(destino='fenda_do_meio')).json()
        self.assertEqual(Character.objects.get(pk=self.ficha.pk).ouro, ouro + 11)
        self.assertIn('Você recebe 11 peças', dados['narracao'])
        self.assertEqual([n['id'] for n in dados['npcs']], ['bras_fenda', 'salvia_fenda'])

    def test_pechincha_respeita_o_teto_e_se_encerra_apos_falhas(self, _narrador):
        self.falar('15?', dado=20, abordagem='pechinchar', valor_pedido=15)
        self.assertEqual(self.estado()['cena']['social']['acordo'], 12)

        estado = self.estado()
        estado['cena']['social'] = {}
        self.campanha.estado_jogo = estado
        self.campanha.save(update_fields=('estado_jogo',))
        for _ in range(2):
            self.falar('10?', dado=2, abordagem='pechinchar', valor_pedido=10)
        dados = self.falar('10?', abordagem='pechinchar', valor_pedido=10)
        self.assertIn('se recusa a continuar', dados['narracao'])
        self.assertNotIn('acordo', self.estado()['cena']['social'])

    def test_segredo_so_aparece_quando_o_npc_se_abre(self, _narrador):
        dados = self.falar('e a estrada?', abordagem='conversar')
        self.assertNotIn('mão cinzenta', json.dumps(dados, ensure_ascii=False))
        self.assertNotIn('segredo', json.dumps(self.estado()['cena'], ensure_ascii=False))
        dados = self.falar('me conta, vai', dado=19, abordagem='persuadir')
        self.assertIn('mão cinzenta', dados['narracao'])
        dados = self.falar('e mais?', dado=19, abordagem='persuadir')
        self.assertNotIn('mão cinzenta', dados['narracao'])

    def test_atacar_o_taverneiro_tem_consequencias_duradouras(self, _narrador):
        dados = self.atacar('taverneiro_auria', dado=18)
        self.assertEqual([i['id'] for i in dados['inimigos']], ['taverneiro_auria'])
        self.assertEqual(dados['npcs'], [])
        self.assertEqual(len(dados['reacoes_inimigos']), 1)
        self.assertEqual(self.missao(), 'cancelada')
        self.assertIn('Missão perdida', dados['objetivo'])
        ferido = dados['inimigos'][0]['coracoes']['atual']

        rua = self.turno('saio', intent(destino='rua_auria')).json()
        self.assertEqual([i['id'] for i in rua['inimigos']], ['guarda_vigilia'])
        volta = self.turno('volto', intent(destino='taverna_auria')).json()
        self.assertEqual(volta['npcs'], [])
        self.assertEqual(volta['inimigos'][0]['coracoes']['atual'], ferido)
        self.turno('carroça', intent(destino='carroca'))
        self.assertEqual(self.missao(), 'cancelada')

    def test_duvida_vira_pergunta_especifica_e_memoria_do_interpretador(self, _narrador):
        duvida = IntentJogador(
            intencao='outro', alvo=AlvoJogador(tipo='npc', id='taverneiro_auria'),
            perguntas_pendentes=['texto do modelo que não pode vazar'], duvida='acao',
        )
        dados = self.turno('o taverneiro é o meu alvo', duvida).json()
        self.assertIn('fazer com Taverneiro de Auria', dados['narracao'])
        self.assertNotIn('vazar', dados['narracao'])
        with patch(
            'app.pipeline.parser_ia.interpretar_acao',
            return_value=IntentJogador(
                intencao='falar', alvo=AlvoJogador(tipo='npc', id='taverneiro_auria'),
            ),
        ) as parser:
            self.client.post(
                reverse('turno_campanha'), {'campanha_id': self.campanha.pk, 'acao': 'conversar'},
                content_type='application/json',
            )
        contexto = parser.call_args.kwargs['contexto_recente']
        self.assertEqual(contexto['pergunta_aberta']['jogador'], 'o taverneiro é o meu alvo')
        self.assertNotIn('pergunta_aberta', self.estado())

    def test_narrador_recebe_fala_memoria_e_personalidade(self, narrador):
        self.falar('mil!', abordagem='pechinchar', valor_pedido=1000)
        self.falar('e aí, velho?')
        resultado = narrador.call_args.args[0]
        self.assertEqual(resultado.texto_jogador, 'e aí, velho?')
        self.assertEqual(resultado.historico_narrativo[0]['jogador'], 'mil!')
        npc = resultado.npcs_narrativos[0]
        self.assertIn('pão-duro', npc['personalidade'])
        self.assertEqual(npc['humor'], 'irritado')
        self.assertIn('1000', npc['lembra'][0])
        self.assertNotIn('segredo', npc)
        self.assertIn('8 peças', resultado.situacao['pagamento_do_servico'])

    def assert_diegetico(self, narracao):
        for termo in ('objetivo desta cena', 'gatilho', 'missão pendente', 'sistema'):
            self.assertNotIn(termo, narracao.lower())

    def test_aceita_e_vai_para_a_carroca_sem_concluir_a_missao(self, _narrador):
        self.turno('aceito o serviço', intent(intencao='falar', sinais=['missao_escolta_aceita']))
        self.assertEqual(self.missao(), 'em_andamento')

        resposta = self.turno('vou para a carroça', intent(destino='carroca'))
        dados = resposta.json()
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(dados['local_atual'], 'Carroça de carga')
        self.assertEqual(self.missao(), 'em_andamento')
        self.assertEqual(dados['objetivo'], 'Escoltar a carga até a Fenda do Meio.')
        self.assertEqual(self.estado()['cena']['cena_id'], 'carroca')
        self.assertFalse(self.estado()['flags']['objetivo_concluido'])
        self.assert_diegetico(dados['narracao'])

    def test_acao_composta_aplica_aceite_e_transicao_no_mesmo_turno(self, _narrador):
        resposta = self.turno(
            'fechou, bora pra carroça',
            intent(destino='carroca', sinais=['missao_escolta_aceita']),
        )
        self.assertEqual(resposta.json()['local_atual'], 'Carroça de carga')
        self.assertEqual(self.missao(), 'em_andamento')

    def test_ir_para_a_carroca_sem_dizer_nada_compromete_a_missao(self, _narrador):
        self.turno('vou para a carroça', intent(destino='carroca'))
        self.assertEqual(self.missao(), 'em_andamento')

    def test_variacoes_semanticas_do_aceite(self, _narrador):
        for texto in ('tô dentro', 'pode deixar comigo'):
            with self.subTest(texto=texto):
                estado = self.estado()
                estado['missoes']['entregar_carga'] = 'disponivel'
                self.campanha.estado_jogo = estado
                self.campanha.save(update_fields=('estado_jogo',))
                resposta = self.turno(texto, intent(intencao='falar', sinais=['missao_escolta_aceita']))
                self.assertEqual(resposta.status_code, 200)
                self.assertEqual(self.missao(), 'em_andamento')

    def test_recusa_e_sai_da_taverna_sem_bloqueio(self, _narrador):
        resposta = self.turno(
            'não quero esse trabalho, vou embora da taverna',
            intent(destino='rua_auria', sinais=['missao_escolta_recusada']),
        )
        dados = resposta.json()
        self.assertEqual(dados['local_atual'], 'Rua de Auria')
        self.assertEqual(self.missao(), 'recusada')
        self.assertIn('Missão recusada', dados['objetivo'])
        self.assertNotIn('objetivo desta cena', dados['narracao'].lower())

    def test_ignorar_e_sair_para_a_rua_nao_trava(self, _narrador):
        resposta = self.turno(
            'ignoro o contratante e saio para a rua',
            intent(destino='rua_auria', sinais=['missao_escolta_ignorada']),
        )
        self.assertEqual(resposta.json()['local_atual'], 'Rua de Auria')
        self.assertEqual(self.missao(), 'ignorada')

    def test_sair_sem_responder_mantem_a_oferta_disponivel(self, _narrador):
        self.turno('saio para a rua', intent(destino='rua_auria'))
        self.assertEqual(self.missao(), 'disponivel')
        resposta = self.turno('volto', intent(destino='taverna_auria'))
        self.assertEqual(resposta.json()['local_atual'], 'Taverna do Reino de Auria')

    def test_cumprir_a_escolta_conclui_a_missao_e_paga_uma_vez(self, _narrador):
        self.turno('vamos', intent(destino='carroca', sinais=['missao_escolta_aceita']))
        ouro_antes = Character.objects.get(pk=self.ficha.pk).ouro
        self.turno('pego a estrada', intent(destino='estrada_espinha'))
        bloqueada = self.turno('sigo para a Fenda', intent(destino='fenda_do_meio'))
        self.assertIn('lobo', bloqueada.json()['narracao'].lower())
        self.assertEqual(self.missao(), 'em_andamento')
        self.derrotar_inimigos()
        resposta = self.turno('sigo para a Fenda', intent(destino='fenda_do_meio'))
        self.assertEqual(self.missao(), 'concluida')
        self.assertEqual(resposta.json()['objetivo'], 'Objetivo da missão concluído.')
        self.assertEqual(Character.objects.get(pk=self.ficha.pk).ouro, ouro_antes + 8)

    def test_destino_e_sinal_alucinados_sao_descartados(self, _narrador):
        resposta = self.turno(
            'vou para lugar nenhum',
            intent(destino='castelo_do_rei', sinais=['missao_inexistente']),
        )
        self.assertEqual(resposta.status_code, 200)
        estado = self.estado()
        self.assertEqual(estado['cena']['cena_id'], 'taverna_auria')
        self.assertEqual(estado['missoes']['entregar_carga'], 'disponivel')
        self.assertNotIn('missao_inexistente', estado['flags'])
        self.assertIn('para onde', resposta.json()['narracao'].lower())

    def test_campanha_salva_no_modelo_antigo_e_migrada_sem_travar(self, _narrador):
        cena = criar_cena_campanha(self.ficha.para_estado_motor(), 'auria')
        for chave in ('cena_id', 'saidas', 'sinais_aceitos'):
            cena.pop(chave)
        estado = self.estado()
        estado.pop('missoes')
        estado['cena'] = cena
        self.campanha.estado_jogo = estado
        self.campanha.save(update_fields=('estado_jogo',))
        resposta = self.turno('vou para a carroça', intent(destino='carroca'))
        self.assertEqual(resposta.json()['local_atual'], 'Carroça de carga')


class TestProgressao(SimpleTestCase):
    def setUp(self):
        self.cenario = carregar_cenario('auria')
        self.cena = criar_cena_campanha({}, 'auria')
        self.missoes = {'entregar_carga': 'disponivel'}
        self.flags = {}

    def processar(self, **kwargs):
        argumentos = dict(sinais=[], destino_cena_id=None)
        argumentos.update(kwargs)
        return processar_progressao(
            cena=self.cena, cenario=self.cenario, missoes=self.missoes,
            flags=self.flags, **argumentos,
        )

    def test_bloqueio_diegetico_real_impede_a_transicao(self):
        self.cena['saidas'][1]['bloqueio'] = {
            'tipo': 'fixo',
            'motivo': 'A porta dos fundos está trancada com corrente.',
            'pendencia': 'Uma corrente grossa prende a porta, e a chave não está à vista.',
        }
        res = self.processar(destino_cena_id='rua_auria', sinais=['missao_escolta_recusada'])
        self.assertFalse(res.transicao_realizada)
        self.assertEqual(res.motivo_bloqueio, 'A porta dos fundos está trancada com corrente.')
        self.assertIn('corrente', res.pendencia_em_cena)
        self.assertEqual(self.cena['cena_id'], 'taverna_auria')
        self.assertEqual(self.missoes['entregar_carga'], 'recusada')

    def test_saida_bloqueada_nao_aplica_o_aceite_implicito(self):
        self.cena['saidas'][0]['bloqueio'] = {'tipo': 'fixo', 'motivo': 'O cocheiro barra a passagem.'}
        self.processar(destino_cena_id='carroca')
        self.assertEqual(self.missoes['entregar_carga'], 'disponivel')

    def test_combate_ativo_bloqueia_ate_os_inimigos_cairem(self):
        self.cena['inimigos'] = [{'id': 'bruto', 'coracoes': {'atual': 3, 'maximo': 3}}]
        self.cena['saidas'][1]['bloqueio'] = {
            'tipo': 'combate',
            'motivo': 'O bruto barra a porta com os braços abertos.',
        }
        self.assertTrue(self.processar(destino_cena_id='rua_auria').motivo_bloqueio)
        self.cena['inimigos'][0]['coracoes']['atual'] = 0
        self.assertTrue(self.processar(destino_cena_id='rua_auria').transicao_realizada)

    def test_ids_inexistentes_sao_rejeitados(self):
        res = self.processar(destino_cena_id='lua', sinais=['x', 'missao_escolta_aceita'])
        self.assertEqual(res.ids_rejeitados, ['x', 'lua'])
        self.assertFalse(res.transicao_realizada)
        self.assertEqual(self.missoes['entregar_carga'], 'em_andamento')

    def test_sinal_de_outra_cena_nao_e_aceito(self):
        self.processar(destino_cena_id='rua_auria')
        res = self.processar(sinais=['missao_escolta_aceita'])
        self.assertEqual(res.ids_rejeitados, ['missao_escolta_aceita'])
        self.assertEqual(self.missoes['entregar_carga'], 'disponivel')

    def test_contexto_do_parser_lista_saidas_e_sinais(self):
        contexto = contexto_para_parser(self.cena)
        self.assertEqual(
            [s['id'] for s in contexto['saidas_disponiveis']], ['carroca', 'rua_auria'],
        )
        self.assertIn('missao_escolta_ignorada', [s['id'] for s in contexto['sinais_de_estado_aceitos']])

    def test_parser_recebe_o_contexto_e_nao_depende_de_frase_exata(self):
        cliente = Mock()
        cliente.models.list.return_value = []
        cliente.models.generate_content.return_value = SimpleNamespace(
            parsed=None,
            text=intent(destino='carroca', sinais=['missao_escolta_aceita']).model_dump_json(),
        )
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'fake'}):
            resultado = interpretar_acao('fechou, bora lá', {}, self.cena, cliente=cliente)
        prompt = cliente.models.generate_content.call_args.kwargs['config'].system_instruction
        self.assertIn('"saidas_disponiveis"', prompt)
        self.assertIn('missao_escolta_recusada', prompt)
        self.assertEqual(resultado.destino_cena_id, 'carroca')
        self.assertNotIn('"negociacao"', prompt)

    def test_parser_usa_contexto_recente_e_completa_o_interlocutor(self):
        cliente = Mock()
        cliente.models.list.return_value = []
        cliente.models.generate_content.return_value = SimpleNamespace(
            parsed=None, text=intent(intencao='falar').model_dump_json(),
        )
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'fake'}):
            resultado = interpretar_acao(
                '"e aí?"', {}, self.cena, cliente=cliente,
                contexto_recente={'turnos_recentes': [{'jogador': 'oi', 'narracao': 'Ele acena.'}]},
            )
        enviado = json.loads(cliente.models.generate_content.call_args.kwargs['contents'])
        self.assertEqual(enviado['texto_do_jogador'], '"e aí?"')
        self.assertEqual(enviado['turnos_recentes'][0]['jogador'], 'oi')
        self.assertEqual(resultado.alvo.id, 'taverneiro_auria')

    def test_todas_as_cenas_de_auria_sao_consistentes(self):
        cenas = self.cenario['cenas']
        for cena_id, definicao in cenas.items():
            with self.subTest(cena=cena_id):
                self.assertTrue(definicao['descricao'])
                self.assertTrue(definicao['saidas'])
                self.assertTrue({s['id'] for s in definicao['saidas']} <= set(cenas))
                aplicar_cena_do_cenario(self.cena, self.cenario, cena_id)

    def test_parser_converte_outro_com_sinal_em_acao_valida(self):
        cliente = Mock()
        cliente.models.list.return_value = []
        cliente.models.generate_content.return_value = SimpleNamespace(
            parsed=None,
            text=intent(intencao='outro', sinais=['missao_escolta_aceita']).model_dump_json(),
        )
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'fake'}):
            resultado = interpretar_acao('tô dentro', {}, self.cena, cliente=cliente)
        self.assertEqual(resultado.intencao, 'falar')
        self.assertEqual(resultado.perguntas_pendentes, [])

    def test_parser_nao_pergunta_arma_para_ataque_comum_com_alvo(self):
        cliente = Mock()
        cliente.models.list.return_value = []
        resposta = IntentJogador(
            intencao='atacar', acao_id='golpear',
            alvo=AlvoJogador(tipo='npc', id='taverneiro_auria'),
            perguntas_pendentes=['Com qual arma você vai atacar?'],
        )
        cliente.models.generate_content.return_value = SimpleNamespace(
            parsed=None, text=resposta.model_dump_json(),
        )
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'fake'}):
            resultado = interpretar_acao(
                'eu ataco o taverneiro',
                {"equipamentos": ["machado_de_pedra"], "arma_favorita_id": "machado_de_pedra"},
                self.cena, cliente=cliente,
            )

        prompt = cliente.models.generate_content.call_args.kwargs['config'].system_instruction
        self.assertIn('não pergunte qual arma', prompt)
        self.assertEqual(resultado.perguntas_pendentes, [])

    def test_narradora_recebe_contexto_diegetico_e_rejeita_quarta_parede(self):
        resultado = ResultadoMotor(
            status='bloqueado_condicao', sucesso=False,
            transicao_realizada=False, cena_anterior='Taverna', cena_atual='Taverna',
            pendencia_em_cena='Uma corrente prende a porta.',
        )
        cliente = Mock()
        cliente.models.list.return_value = []
        cliente.models.generate_content.return_value = SimpleNamespace(
            text='Antes de sair, precisamos resolver o objetivo desta cena.',
        )
        narracao = narrar_resultado(resultado, cliente=cliente)
        instrucao = cliente.models.generate_content.call_args.kwargs['config'].system_instruction
        self.assertIn('Nunca quebre a quarta parede', instrucao)
        self.assertNotIn('objetivo desta cena', narracao)
        self.assertFalse(narracao_compativel_com_motor(resultado, 'Há um gatilho pendente.'))
        self.assertTrue(narracao_compativel_com_motor(resultado, 'Uma corrente prende a porta.'))
