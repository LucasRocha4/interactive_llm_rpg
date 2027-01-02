#!/usr/bin/env python3
"""Joga conversas de vários turnos com o Gemini real e compara modelos de narrador.

    python evals/rodar_conversas.py --narrador gemini-3.5-flash-lite gemini-3.5-flash
"""
import argparse
import json
import logging
import os
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import SequenceMatcher
from pathlib import Path
from types import SimpleNamespace
from typing import Any


RAIZ_REPOSITORIO = Path(__file__).resolve().parents[1]
RAIZ_DJANGO = RAIZ_REPOSITORIO / 'llm_interactive_rpg'
CAMINHO_CONVERSAS = Path(__file__).with_name('conversas.json')
ESPERAS_POR_COTA = 2

for caminho in (RAIZ_DJANGO, RAIZ_REPOSITORIO):
    if str(caminho) not in sys.path:
        sys.path.insert(0, str(caminho))

from app.cenarios import carregar_cenario, criar_cena_campanha, resumo_para_narrador
from app.motor.progressao import processar_progressao
from app.motor.regras_engine import MotorRegras
from app.motor.social import aplicar_consequencias, revelar_segredo
from app.pipeline.motor_bridge import despachar_para_motor, montar_pedido_motor
from app.pipeline.narrador_ia import _contexto_narrativo, narrar_resultado, narrativa_fallback
from app.pipeline.parser_ia import interpretar_acao
from app.pipeline.schemas import ResultadoMotor
from app.pipeline.servico_gemini import contexto_recente, preparar_narracao
from evals.rodar_interpretadora import PERSONAGEM


class ClienteMedido:
    """Repassa chamadas ao Gemini contando tentativas e tokens; fixa o modelo se pedido."""

    def __init__(self, cliente: Any, modelo: str | None = None):
        self._cliente, self._modelo = cliente, modelo
        self.chamadas = self.tokens_entrada = self.tokens_saida = 0
        self.segundos = 0.0
        self.models = SimpleNamespace(list=cliente.models.list, generate_content=self._gerar)

    def _gerar(self, *, model: str, **argumentos: Any) -> Any:
        self.chamadas += 1
        for tentativa in range(ESPERAS_POR_COTA + 1):
            inicio = time.monotonic()
            try:
                resposta = self._cliente.models.generate_content(model=self._modelo or model, **argumentos)
                break
            except Exception as erro:
                # Cota por minuto: esperar mede o modelo certo em vez de trocar de modelo.
                espera = re.search(r'retry in ([\d.]+)s', str(erro))
                if tentativa == ESPERAS_POR_COTA or not espera or float(espera[1]) > 65:
                    raise
                time.sleep(float(espera[1]) + 1)
        self.segundos += time.monotonic() - inicio
        uso = getattr(resposta, 'usage_metadata', None)
        self.tokens_entrada += getattr(uso, 'prompt_token_count', None) or 0
        self.tokens_saida += (getattr(uso, 'candidates_token_count', None) or 0) + (
            getattr(uso, 'thoughts_token_count', None) or 0
        )
        return resposta


def avaliar_turno(esperado: dict[str, Any], obtido: dict[str, Any], anteriores: list[str]) -> list[str]:
    """Falhas objetivas de um turno; a qualidade do texto ainda pede leitura humana."""
    falhas = []
    for campo in ('intencao', 'abordagem'):
        if campo in esperado and obtido[campo] not in esperado[campo]:
            falhas.append(f'{campo}: esperava {esperado[campo]}, veio {obtido[campo]!r}')
    for campo in ('missao', 'local'):
        if campo in esperado and obtido[campo] != esperado[campo]:
            falhas.append(f'{campo}: esperava {esperado[campo]!r}, veio {obtido[campo]!r}')
    narracao = obtido['narracao'].casefold()
    if esperado.get('contem_algum') and not any(t in narracao for t in esperado['contem_algum']):
        falhas.append(f'a narração não citou nenhum de {esperado["contem_algum"]}')
    if obtido['fallback']:
        falhas.append('usou o texto pronto no lugar da IA')
    if any(SequenceMatcher(None, antiga.casefold(), narracao).ratio() > 0.8 for antiga in anteriores):
        falhas.append('repetiu um turno anterior')
    return falhas


def jogar(conversa: dict[str, Any], cliente: Any, modelo_narrador: str) -> dict[str, Any]:
    cenario = carregar_cenario(conversa['cenario'])
    personagem = json.loads(json.dumps(PERSONAGEM))
    cena = criar_cena_campanha(personagem, conversa['cenario'])
    missao_id = cenario['objetivo']['id']
    missoes, flags = {missao_id: cenario['objetivo'].get('status_inicial', 'disponivel')}, {}
    estado: dict[str, Any] = {'historico': []}
    motor = MotorRegras(random.Random(conversa['semente']))
    parser, narrador = ClienteMedido(cliente), ClienteMedido(cliente, modelo_narrador)
    turnos = []

    for esperado in conversa['turnos']:
        texto = esperado['texto']
        intent = interpretar_acao(
            texto, personagem, cena, cliente=parser, contexto_recente=contexto_recente(estado),
        )
        pedido = montar_pedido_motor(intent, 'eval')
        destino = None if pedido.abordagem == 'pechinchar' else pedido.destino_cena_id
        if destino:
            resultado = ResultadoMotor(
                status='executado', sucesso=True, acao_executada='mover',
                estado_atualizado={'personagem': personagem, 'cena': cena},
            )
        else:
            resultado = despachar_para_motor(pedido, personagem, cena, motor)
        recusado = pedido.abordagem == 'pechinchar' and not resultado.sucesso
        if resultado.status == 'executado' and (destino or (pedido.sinais_detectados and not recusado)):
            prog = processar_progressao(
                cena=cena, cenario=cenario, missoes=missoes, flags=flags,
                sinais=pedido.sinais_detectados, destino_cena_id=destino,
            )
            resultado.transicao_realizada = prog.transicao_realizada
            resultado.cena_anterior, resultado.cena_atual = prog.cena_anterior, prog.cena_atual
            resultado.mudancas_missao = prog.mudancas_missao
        if resultado.status == 'executado':
            resultado.fatos_mundo += aplicar_consequencias(cena, cenario, missoes, flags)
            segredo = revelar_segredo(cena, cenario, pedido.parametros.alvo_id)
            resultado.fatos_mundo += [segredo] if segredo else []
            estado.pop('pergunta_aberta', None)
        else:
            estado['pergunta_aberta'] = {'jogador': texto, 'pergunta': (resultado.efeitos or [''])[0]}
        resultado.alvo_narrativo = next((
            e['nome'] for grupo in ('inimigos', 'npcs', 'objetos') for e in cena.get(grupo, [])
            if e.get('id') == pedido.parametros.alvo_id
        ), '')
        resultado.estado_atualizado = {'personagem': personagem, 'cena': cena}
        resultado.abertura = cenario['abertura'].replace('{personagem}', personagem['nome'])
        resultado.resumo_cenario = resumo_para_narrador(conversa['cenario'], flags)
        preparar_narracao(
            resultado, texto=texto, historico=estado['historico'], cena=cena, cenario=cenario,
            missoes=missoes, ouro=3, divida=50,
        )
        chamadas = narrador.chamadas
        narracao = narrar_resultado(resultado, cliente=narrador)
        obtido = {
            'intencao': pedido.tipo, 'abordagem': pedido.abordagem, 'missao': missoes[missao_id],
            'local': cena['cena_id'], 'narracao': narracao,
            'fallback': narracao == narrativa_fallback(resultado),
        }
        anteriores = [turno['narracao'] for turno in turnos]
        turnos.append({
            'texto': texto, 'fatos': _contexto_narrativo(resultado)['fatos'] or resultado.efeitos, **obtido,
            'tentativas': narrador.chamadas - chamadas,
            'falhas': avaliar_turno(esperado, obtido, anteriores),
        })
        if resultado.status == 'executado':
            estado['historico'].append({
                'turno': cena.get('turno', 0), 'texto': texto, 'acao': resultado.acao_executada,
                'alvo': resultado.alvo_narrativo, 'status': resultado.status,
                'sucesso': resultado.sucesso, 'narracao': narracao[:800],
            })
    return {
        'id': conversa['id'], 'modelo': modelo_narrador, 'turnos': turnos, 'segundos': narrador.segundos,
        'tokens_entrada': narrador.tokens_entrada, 'tokens_saida': narrador.tokens_saida,
    }


def mostrar(resultado: dict[str, Any]) -> None:
    linhas = [f'\n=== {resultado["id"]} · {resultado["modelo"]}']
    if 'erro' in resultado:
        linhas.append(f'  ERRO {resultado["erro"][:300]}')
    for turno in resultado.get('turnos', []):
        linhas += [
            f'  > {turno["texto"]}',
            f'    [{turno["intencao"]}/{turno["abordagem"]}] {turno["fatos"]}',
            f'    {turno["narracao"]}',
            *(f'    FALHA: {falha}' for falha in turno['falhas']),
        ]
    print('\n'.join(linhas), flush=True)


def executar(argv: list[str] | None = None) -> int:
    from dotenv import load_dotenv
    from google import genai

    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument('--narrador', nargs='+', default=['gemini-3.5-flash-lite'])
    argumentos.add_argument('--conversa', nargs='+', help='Roda só as conversas com estes ids.')
    argumentos.add_argument('--paralelo', type=int, default=2)
    opcoes = argumentos.parse_args(argv)
    load_dotenv(RAIZ_REPOSITORIO / '.env')
    if not os.getenv('GEMINI_API_KEY'):
        print('GEMINI_API_KEY não configurada.', file=sys.stderr)
        return 2

    conversas = [
        conversa for conversa in json.loads(CAMINHO_CONVERSAS.read_text(encoding='utf-8'))
        if not opcoes.conversa or conversa['id'] in opcoes.conversa
    ]
    logging.getLogger('rpg.gemini').setLevel(logging.CRITICAL)  # As mensagens de cota são enormes.
    local = threading.local()

    def rodar(tarefa: tuple[dict[str, Any], str]) -> dict[str, Any]:
        if not hasattr(local, 'cliente'):
            local.cliente = genai.Client(api_key=os.environ['GEMINI_API_KEY'])
        conversa, modelo = tarefa
        try:
            return jogar(conversa, local.cliente, modelo)
        except Exception as erro:
            return {'id': conversa['id'], 'modelo': modelo, 'erro': f'{type(erro).__name__}: {erro}'}

    tarefas = [(conversa, modelo) for modelo in opcoes.narrador for conversa in conversas]
    resultados = []
    with ThreadPoolExecutor(max(1, opcoes.paralelo)) as executor:
        for futuro in as_completed([executor.submit(rodar, tarefa) for tarefa in tarefas]):
            resultados.append(futuro.result())
            mostrar(resultados[-1])

    print('\nResumo por narrador:')
    for modelo in opcoes.narrador:
        validos = [r for r in resultados if r['modelo'] == modelo and 'erro' not in r]
        turnos = [turno for resultado in validos for turno in resultado['turnos']]
        if not turnos:
            print(f'  {modelo}: nenhuma conversa concluída')
            continue
        certos = sum(not turno['falhas'] for turno in turnos)
        print(
            f'  {modelo}: {certos}/{len(turnos)} turnos sem falha, '
            f'{sum(t["tentativas"] > 1 for t in turnos)} refeitos, '
            f'{sum(t["fallback"] for t in turnos)} com texto pronto, '
            f'{sum(r["segundos"] for r in validos) / len(turnos):.1f} s por narração, '
            f'{sum(r["tokens_entrada"] for r in validos) // len(turnos)} tokens de entrada e '
            f'{sum(r["tokens_saida"] for r in validos) // len(turnos)} de saída por turno'
        )
    return 1 if any('erro' in resultado for resultado in resultados) else 0


if __name__ == '__main__':
    raise SystemExit(executar())
