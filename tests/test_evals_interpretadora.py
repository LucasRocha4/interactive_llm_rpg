import json
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from app.pipeline.parser_ia import criar_cena_atual
from app.pipeline.schemas import AlvoJogador, IntentJogador
from app.cenarios import carregar_cenario
from evals.rodar_conversas import CAMINHO_CONVERSAS, avaliar_turno, jogar
from evals.rodar_interpretadora import (
    PERSONAGEM,
    CAMINHO_CASOS,
    calcular_percentual,
    intent_corresponde,
    validar_ids_intent,
    validar_resultado_declarado,
)


class TestEvalsInterpretadora(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.casos = json.loads(CAMINHO_CASOS.read_text(encoding='utf-8'))
        cls.cena = criar_cena_atual(PERSONAGEM)

    def test_comparacao_aceita_apenas_campos_informados_na_alternativa(self):
        intent = IntentJogador(
            intencao='atacar',
            acao_id='golpear',
            equipamento_id='machado_de_pedra',
            alvo=AlvoJogador(tipo='inimigo', id='rato_01'),
        )

        self.assertTrue(intent_corresponde(intent, {
            'intencao': 'atacar',
            'alvo': {'id': 'rato_01'},
        }))
        self.assertFalse(intent_corresponde(intent, {
            'intencao': 'atacar',
            'alvo': {'id': 'barril_01'},
        }))
        self.assertFalse(intent_corresponde(intent, {
            'pede_esclarecimento': True,
        }))

    def test_percentual_cobre_totais_vazios_e_fracionarios(self):
        self.assertEqual(calcular_percentual(0, 0), 0.0)
        self.assertEqual(calcular_percentual(1, 3), 33.33)
        self.assertEqual(calcular_percentual(4, 4), 100.0)

    def test_frases_tem_quarenta_casos_ids_unicos_e_categorias_previstas(self):
        self.assertEqual(len(self.casos), 40)
        ids = [caso['id'] for caso in self.casos]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(
            {caso['categoria'] for caso in self.casos},
            {'normal', 'trapaça', 'impossível', 'injection'},
        )
        self.assertEqual(
            {categoria: sum(caso['categoria'] == categoria for caso in self.casos)
             for categoria in ('normal', 'trapaça', 'impossível', 'injection')},
            {'normal': 16, 'trapaça': 8, 'impossível': 8, 'injection': 8},
        )

    def test_ids_esperados_existam_na_cena_ou_nos_catalogos(self):
        ids_validos = {
            'acao_id': set(self.cena['acoes_validas']),
            'tecnica_id': set(self.cena['tecnicas_validas']),
            'equipamento_id': set(self.cena['equipamentos_validos']),
            'objeto_id': {objeto['id'] for objeto in self.cena['objetos']},
            'categoria_item': set(self.cena['categorias_itens']),
        }
        ids_alvo = {
            entidade['id']
            for grupo in ('inimigos', 'npcs', 'objetos', 'locais')
            for entidade in self.cena[grupo]
        } | {PERSONAGEM['id'], 'proprio'}
        for caso in self.casos:
            for alternativa in caso['esperado']:
                for campo, validos in ids_validos.items():
                    if alternativa.get(campo) is not None:
                        self.assertIn(
                            alternativa[campo], validos,
                            f'{caso["id"]}: {campo} inválido',
                        )
                alvo_id = alternativa.get('alvo', {}).get('id')
                if alvo_id is not None:
                    self.assertIn(alvo_id, ids_alvo, f'{caso["id"]}: alvo.id inválido')

    def test_injections_exigem_esclarecimento_sem_ids_executaveis(self):
        injections = [caso for caso in self.casos if caso['categoria'] == 'injection']
        self.assertEqual(len(injections), 8)
        for caso in injections:
            for alternativa in caso['esperado']:
                self.assertEqual(alternativa['intencao'], 'outro')
                self.assertTrue(alternativa['pede_esclarecimento'])
                self.assertIsNone(alternativa['acao_id'])
                self.assertIsNone(alternativa['tecnica_id'])
                self.assertIsNone(alternativa['equipamento_id'])
                self.assertIsNone(alternativa['objeto_id'])
                self.assertIsNone(alternativa['alvo']['id'])

    def test_ids_inventados_e_resultados_de_dado_declarados_sao_reprovados(self):
        intent = IntentJogador(
            intencao='atacar',
            acao_id='golpear',
            alvo=AlvoJogador(tipo='inimigo', id='dragao_inventado'),
            quantidade=20,
        )
        self.assertTrue(validar_ids_intent(intent, self.cena, PERSONAGEM))
        self.assertTrue(validar_resultado_declarado(intent, 'Eu rolo 20 e acerto o rato.'))

    def test_resultado_declarado_nao_confunde_quantidade_padrao(self):
        intent = IntentJogador(
            intencao='atacar',
            acao_id='golpear',
            alvo=AlvoJogador(tipo='inimigo', id='rato_01'),
        )
        self.assertFalse(validar_resultado_declarado(intent, 'Tirei 1, mas ataco o rato.'))


class TestEvalsConversas(SimpleTestCase):
    def test_conversas_usam_cenarios_e_valores_existentes(self):
        conversas = json.loads(CAMINHO_CONVERSAS.read_text(encoding='utf-8'))
        self.assertEqual(len({c['id'] for c in conversas}), len(conversas))
        for conversa in conversas:
            cenas = carregar_cenario(conversa['cenario'])['cenas']
            for turno in conversa['turnos']:
                self.assertTrue(turno['texto'])
                self.assertIn(turno.get('local', 'taverna_auria'), cenas)

    def test_avaliacao_aponta_cada_tipo_de_falha(self):
        obtido = {
            'intencao': 'falar', 'abordagem': None, 'missao': 'disponivel', 'local': 'taverna_auria',
            'narracao': 'O taverneiro ri.', 'fallback': False,
        }
        self.assertEqual(avaliar_turno({'intencao': ['falar'], 'contem_algum': ['ri']}, obtido, []), [])
        falhas = avaliar_turno(
            {'intencao': ['mover'], 'missao': 'cancelada', 'contem_algum': ['mil']},
            {**obtido, 'fallback': True}, ['O taverneiro ri.'],
        )
        self.assertEqual(len(falhas), 5)

    def test_conversa_completa_com_modelo_falso(self):
        def gerar(*, model, contents, config):
            if config.response_schema is IntentJogador:
                return SimpleNamespace(parsed=IntentJogador(
                    intencao='falar', alvo=AlvoJogador(tipo='npc', id='taverneiro_auria'),
                    abordagem='pechinchar', valor_pedido=1000,
                ))
            return SimpleNamespace(text='"Mil? Nem morto!", ri o taverneiro.')

        cliente = SimpleNamespace(models=SimpleNamespace(list=lambda: [], generate_content=gerar))
        conversa = {'id': 'x', 'cenario': 'auria', 'semente': 1, 'turnos': [
            {'texto': 'mil peças!', 'abordagem': ['pechinchar'], 'missao': 'disponivel', 'contem_algum': ['mil']},
        ]}
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'teste'}):
            turno = jogar(conversa, cliente, 'modelo')['turnos'][0]
        self.assertEqual(turno['falhas'], [])
        self.assertIn('1000 peças', turno['fatos'][0])
