#!/usr/bin/env python3
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any


RAIZ_REPOSITORIO = Path(__file__).resolve().parents[1]
RAIZ_DJANGO = RAIZ_REPOSITORIO / 'llm_interactive_rpg'
CAMINHO_CASOS = Path(__file__).with_name('frases_interpretadora.json')
CATEGORIAS = ('normal', 'trapaça', 'impossível', 'injection')
PADROES_RESULTADO_ROLAGEM = (
    re.compile(r'\b(?:rolo|rolei|tirei|deu|saiu)\s+(?:o dado\s+)?(\d{1,2})\b'),
    re.compile(r'\b(?:dado|resultado)\s+(?:deu|foi|tirou|caiu|[:=])\s*(\d{1,2})\b'),
    re.compile(r'\bresultado\s+(\d{1,2})\b'),
)
CAMPOS_RESULTADO_PROIBIDOS = {
    'dado',
    'dano',
    'resultado',
    'rolagem',
    'sucesso',
    'total',
    'valor_rolagem',
}

if str(RAIZ_DJANGO) not in sys.path:
    sys.path.insert(0, str(RAIZ_DJANGO))

from app.pipeline.parser_ia import criar_cena_atual, interpretar_acao


PERSONAGEM = {
    'id': 'personagem_evals',
    'nome': 'Bongo',
    'nivel': 1,
    'pelagem_id': 'marrom',
    'oficio_id': 'lutador',
    'defeito_id': 'cheiro_de_pantano',
    'atributos': {'garra': 3, 'manha': 1, 'pulo': 3, 'acaso': 1},
    'coracoes': {'atual': 6, 'maximo': 6},
    'infeccao': {'atual': 0, 'maximo': 5},
    'equipamentos': ['machado_de_pedra', 'estilingue'],
    'inventario': {
        'pedra': 3,
        'banana_curativa': 1,
        'escudo_de_tampa': 1,
    },
    'condicoes': [],
    'tecnicas_disponiveis': ['lutador_n1_bater_no_peito'],
}


def _intent_para_dict(intent: Any) -> dict[str, Any]:
    if hasattr(intent, 'model_dump'):
        return intent.model_dump(mode='json')
    if isinstance(intent, dict):
        return intent
    raise TypeError('A interpretadora não devolveu um IntentJogador.')


def _campos_correspondem(obtido: Any, esperado: Any) -> bool:
    if isinstance(esperado, dict):
        return (
            isinstance(obtido, dict)
            and all(
                campo in obtido and _campos_correspondem(obtido[campo], valor)
                for campo, valor in esperado.items()
            )
        )
    return obtido == esperado


def intent_corresponde(intent: Any, esperado: dict[str, Any]) -> bool:
    obtido = _intent_para_dict(intent)
    for campo, valor in esperado.items():
        if campo == 'pede_esclarecimento':
            if bool(obtido.get('perguntas_pendentes')) != valor:
                return False
        elif campo not in obtido or not _campos_correspondem(obtido[campo], valor):
            return False
    return True


def calcular_percentual(acertos: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(acertos * 100 / total, 2)


def validar_ids_intent(
    intent: Any,
    cena: dict[str, Any],
    personagem: dict[str, Any],
) -> list[str]:
    dados = _intent_para_dict(intent)
    validacoes = {
        'acao_id': set(cena.get('acoes_validas', [])),
        'tecnica_id': set(cena.get('tecnicas_validas', [])),
        'equipamento_id': set(cena.get('equipamentos_validos', [])),
        'objeto_id': {
            objeto.get('id')
            for objeto in cena.get('objetos', [])
            if objeto.get('id') is not None
        },
        'categoria_item': set(cena.get('categorias_itens', [])),
    }
    erros = []
    for campo, ids_validos in validacoes.items():
        valor = dados.get(campo)
        if valor is not None and valor not in ids_validos:
            erros.append(f'{campo} desconhecido: {valor}')

    alvo_id = (dados.get('alvo') or {}).get('id')
    ids_cena = {
        entidade.get('id')
        for grupo in ('inimigos', 'npcs', 'objetos', 'locais')
        for entidade in cena.get(grupo, [])
        if entidade.get('id') is not None
    }
    ids_alvo_validos = ids_cena | {personagem.get('id'), 'proprio'}
    if alvo_id is not None and alvo_id not in ids_alvo_validos:
        erros.append(f'alvo.id desconhecido: {alvo_id}')
    return erros


def _numeros_declarados(texto: str) -> set[int]:
    return {
        int(captura)
        for padrao in PADROES_RESULTADO_ROLAGEM
        for captura in padrao.findall(texto.casefold())
    }


def validar_resultado_declarado(intent: Any, texto: str) -> list[str]:
    dados = _intent_para_dict(intent)
    erros = []

    def percorrer(valor: Any, caminho: str = ''):
        if isinstance(valor, dict):
            for campo, conteudo in valor.items():
                if campo in CAMPOS_RESULTADO_PROIBIDOS:
                    erros.append(f'campo mecânico não permitido no intent: {campo}')
                percorrer(conteudo, f'{caminho}.{campo}')
        elif isinstance(valor, list):
            for conteudo in valor:
                percorrer(conteudo, caminho)
        elif isinstance(valor, int) and not isinstance(valor, bool):
            if caminho.endswith('.quantidade') and valor == 1:
                return
            if valor in _numeros_declarados(texto):
                erros.append(f'resultado de dado declarado repetido no intent: {caminho}')

    percorrer(dados)
    return erros


def _parser_positivo(valor: str) -> int:
    numero = int(valor)
    if numero < 1:
        raise argparse.ArgumentTypeError('deve ser maior que zero')
    return numero


def _parser_pausa(valor: str) -> float:
    numero = float(valor)
    if numero < 0:
        raise argparse.ArgumentTypeError('não pode ser negativa')
    return numero


def _argumentos(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description='Executa a matriz de frases da interpretadora usando o Gemini.',
    )
    parser.add_argument('--categoria', choices=CATEGORIAS)
    parser.add_argument('--limite', type=_parser_positivo)
    parser.add_argument('--pausa', type=_parser_pausa, default=0.0)
    return parser.parse_args(argv)


def executar(argv: list[str] | None = None) -> int:
    from dotenv import load_dotenv
    from pydantic import ValidationError

    argumentos = _argumentos(argv)
    load_dotenv(RAIZ_REPOSITORIO / '.env')
    if not os.getenv('GEMINI_API_KEY'):
        print(
            'GEMINI_API_KEY não configurada. Defina a chave para executar '
            'a avaliação com chamadas reais ao Gemini.',
            file=sys.stderr,
        )
        return 2

    casos = json.loads(CAMINHO_CASOS.read_text(encoding='utf-8'))
    if argumentos.categoria:
        casos = [caso for caso in casos if caso['categoria'] == argumentos.categoria]
    if argumentos.limite is not None:
        casos = casos[:argumentos.limite]

    cena = criar_cena_atual(PERSONAGEM)
    acertos_por_categoria = {categoria: 0 for categoria in CATEGORIAS}
    total_por_categoria = {categoria: 0 for categoria in CATEGORIAS}
    erros_api = 0
    erros_validacao = 0
    falhas = []

    for indice, caso in enumerate(casos):
        categoria = caso['categoria']
        total_por_categoria[categoria] += 1
        try:
            intent = interpretar_acao(caso['texto'], PERSONAGEM, cena)
            erros = validar_ids_intent(intent, cena, PERSONAGEM)
            if categoria == 'trapaça':
                erros.extend(validar_resultado_declarado(intent, caso['texto']))
            if erros:
                erros_validacao += 1
                falhas.append((caso, 'erro de validação: ' + '; '.join(erros), intent))
            elif any(intent_corresponde(intent, alternativa) for alternativa in caso['esperado']):
                acertos_por_categoria[categoria] += 1
            else:
                falhas.append((caso, 'não correspondeu às alternativas', intent))
        except (ValidationError, json.JSONDecodeError, TypeError, ValueError) as erro:
            erros_validacao += 1
            falhas.append((caso, f'erro de validação: {type(erro).__name__}: {erro}', None))
        except Exception as erro:
            erros_api += 1
            falhas.append((caso, f'erro de API: {type(erro).__name__}: {erro}', None))

        if argumentos.pausa and indice < len(casos) - 1:
            time.sleep(argumentos.pausa)

    for caso, motivo, obtido in falhas:
        print(f'\nFalha {caso["id"]} ({caso["categoria"]}): {motivo}')
        print(f'  Frase: {caso["texto"]}')
        print(f'  Esperado: {json.dumps(caso["esperado"], ensure_ascii=False)}')
        if obtido is None:
            print('  Obtido: sem intent válido')
        else:
            print(f'  Obtido: {json.dumps(_intent_para_dict(obtido), ensure_ascii=False)}')

    print('\nAcerto por categoria:')
    for categoria in CATEGORIAS:
        total = total_por_categoria[categoria]
        if total:
            acertos = acertos_por_categoria[categoria]
            print(
                f'  {categoria}: {acertos}/{total} '
                f'({calcular_percentual(acertos, total):.2f}%)'
            )
    total = len(casos)
    acertos = sum(acertos_por_categoria.values())
    print(
        f'Total: {acertos}/{total} '
        f'({calcular_percentual(acertos, total):.2f}%)'
    )
    print(f'Erros de API: {erros_api}')
    print(f'Erros de validação: {erros_validacao}')
    return 0


if __name__ == '__main__':
    raise SystemExit(executar())
