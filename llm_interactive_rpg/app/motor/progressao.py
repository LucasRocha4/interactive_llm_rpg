"""Progressão de cena e de missão, desacopladas.

Ordem determinística de cada turno (``processar_progressao``):

1. validar os IDs vindos do Parser (sinais e destino) contra a cena atual;
2. aplicar os sinais do turno (inclusive o sinal implícito da saída escolhida);
3. atualizar o status da missão macro;
4. só então avaliar a transição, checando apenas bloqueios diegéticos reais.

A missão nunca é pré-requisito para sair de uma cena.
"""
from __future__ import annotations

import logging
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from .social import npc_hostil


LOGGER = logging.getLogger("rpg.progressao")

STATUS_MISSAO_FINAIS = {"concluida", "cancelada"}
# Interpretação e segredos ficam no cenário; só chegam ao narrador, nunca ao navegador.
CAMPOS_NARRATIVOS = {"personalidade", "quer", "fala", "limites", "sabe", "segredo"}


@dataclass
class ResultadoProgressao:
    sinais_aplicados: list[str] = field(default_factory=list)
    ids_rejeitados: list[str] = field(default_factory=list)
    mudancas_missao: list[str] = field(default_factory=list)
    missao_concluida: bool = False
    destino_solicitado: bool = False
    transicao_realizada: bool = False
    cena_anterior: str | None = None
    cena_atual: str | None = None
    motivo_bloqueio: str | None = None
    pendencia_em_cena: str | None = None


def cena_usa_saidas(cena: dict[str, Any]) -> bool:
    return bool(cena.get("cena_id")) and "saidas" in cena


def contexto_para_parser(cena: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    """Contexto permitido da cena atual, injetado no prompt do Parser."""
    return {
        "saidas_disponiveis": [
            {"id": s["id"], "descricao": s.get("descricao", s.get("nome", ""))}
            for s in cena.get("saidas", [])
        ],
        "sinais_de_estado_aceitos": [
            {"id": s["id"], "descricao": s.get("descricao", "")}
            for s in cena.get("sinais_aceitos", [])
        ],
    }


def _resolver_entidades(cenario: dict[str, Any], itens: list[Any], grupo: str) -> list[dict[str, Any]]:
    catalogo = {e["id"]: e for e in cenario.get(grupo, [])}
    return [sem_campos_narrativos(i if isinstance(i, dict) else catalogo[i]) for i in itens]


def sem_campos_narrativos(entidade: dict[str, Any]) -> dict[str, Any]:
    return deepcopy({k: v for k, v in entidade.items() if k not in CAMPOS_NARRATIVOS})


def _trocar_inimigos(
    cena: dict[str, Any], cenario: dict[str, Any], cena_id: str, flags: dict[str, Any],
) -> None:
    """Cada cena guarda os próprios inimigos, com os ferimentos que já tinham."""
    definicao = cenario["cenas"][cena_id]
    if cena.get("cena_id") != cena_id:
        guardados = cena.setdefault("inimigos_por_cena", {})
        if cena.get("cena_id"):
            guardados[cena["cena_id"]] = cena.get("inimigos", [])
        cena["inimigos"] = guardados.pop(cena_id, None)
        if cena["inimigos"] is None:
            cena["inimigos"] = _resolver_entidades(cenario, definicao.get("inimigos", []), "inimigos")
    presentes = {i.get("id") for i in cena.setdefault("inimigos", [])}
    cena["inimigos"] += _resolver_entidades(cenario, [
        a["inimigo"] for a in definicao.get("aparicoes", [])
        if flags.get(a["se_flag"]) and a["inimigo"]["id"] not in presentes
    ], "inimigos")


def aplicar_cena_do_cenario(
    cena: dict[str, Any], cenario: dict[str, Any], cena_id: str, flags: dict[str, Any] | None = None,
) -> None:
    """Coloca ``cena`` (dict de estado) na cena ``cena_id`` do cenário, in-place.

    Reaplicar a cena atual apenas a atualiza com o cenário, preservando os inimigos.
    """
    definicao = cenario["cenas"][cena_id]
    _trocar_inimigos(cena, cenario, cena_id, flags or {})
    nomes = {c["id"]: c["nome"] for c in cenario.get("locais", [])}
    nomes.update({k: v["nome"] for k, v in cenario["cenas"].items()})
    saidas = [
        {**deepcopy(s), "nome": nomes.get(s["id"], s["id"])}
        for s in definicao.get("saidas", [])
    ]
    cena.update(
        cena_id=cena_id,
        local_atual=definicao["nome"],
        saidas=saidas,
        sinais_aceitos=deepcopy(definicao.get("sinais", [])),
        locais=[{"id": s["id"], "nome": s["nome"]} for s in saidas],
        npcs=[
            npc for npc in _resolver_entidades(cenario, definicao.get("npcs", []), "npcs")
            if not npc_hostil(cena, npc["id"])
        ],
        objetos=_resolver_entidades(cenario, definicao.get("objetos", []), "objetos"),
    )


def _bloqueio_da_saida(saida: dict[str, Any], cena: dict[str, Any], flags: dict[str, Any]) -> tuple[str, str] | None:
    """Devolve (motivo, pendência) em linguagem de mundo se a saída está fisicamente bloqueada."""
    bloqueio = saida.get("bloqueio")
    if not bloqueio:
        return None
    tipo = bloqueio.get("tipo", "fixo")
    if tipo == "combate":
        ativo = any(
            (i.get("coracoes") or {}).get("atual", 1) > 0 for i in cena.get("inimigos", [])
        )
        if not ativo:
            return None
    elif tipo == "flag" and flags.get(bloqueio.get("flag")):
        return None
    return bloqueio["motivo"], bloqueio.get("pendencia", bloqueio["motivo"])


def _novo_status(status_atual: str, sinal: str, mapa: dict[str, str]) -> str | None:
    novo = mapa.get(sinal)
    if novo is None or novo == status_atual or status_atual in STATUS_MISSAO_FINAIS:
        return None
    if novo == "ignorada" and status_atual != "disponivel":
        return None
    return novo


_DESCRICAO_MUDANCA = {
    "em_andamento": "O serviço de escolta foi aceito.",
    "recusada": "O serviço de escolta foi recusado.",
    "ignorada": "O serviço de escolta foi deixado de lado, sem resposta.",
    "concluida": "A escolta foi cumprida e a carga chegou ao destino.",
}


def processar_progressao(
    *,
    cena: dict[str, Any],
    cenario: dict[str, Any],
    missoes: dict[str, str],
    flags: dict[str, Any],
    sinais: list[str],
    destino_cena_id: str | None,
) -> ResultadoProgressao:
    """Aplica sinais, missão e transição. Altera ``cena``, ``missoes`` e ``flags`` in-place."""
    res = ResultadoProgressao(cena_anterior=cena.get("local_atual"), cena_atual=cena.get("local_atual"))
    objetivo = cenario.get("objetivo", {})
    missao_id = objetivo.get("id")
    mapa = objetivo.get("sinais", {})

    # 1. Validar IDs (proteção contra alucinação do LLM).
    aceitos = {s["id"] for s in cena.get("sinais_aceitos", [])}
    sinais_validos: list[str] = []
    for sinal in sinais or []:
        if sinal in aceitos and sinal not in sinais_validos:
            sinais_validos.append(sinal)
        else:
            res.ids_rejeitados.append(str(sinal))
    saidas = {s["id"]: s for s in cena.get("saidas", [])}
    destino = destino_cena_id
    res.destino_solicitado = destino is not None
    if destino is not None and destino not in saidas:
        res.ids_rejeitados.append(str(destino))
        destino = None
    if res.ids_rejeitados:
        LOGGER.warning("IDs inválidos do Parser descartados: %s", res.ids_rejeitados)

    bloqueio = _bloqueio_da_saida(saidas[destino], cena, flags) if destino else None

    # 2. Sinais do turno. O sinal implícito da saída só vale se ela for realmente
    #    atravessada e o jogador não recusou/ignorou a oferta no mesmo turno.
    if destino and bloqueio is None:
        implicito = saidas[destino].get("sinal_implicito")
        contrario = {"missao_escolta_recusada", "missao_escolta_ignorada"}
        if implicito and implicito not in sinais_validos and not contrario.intersection(sinais_validos):
            sinais_validos.append(implicito)
    res.sinais_aplicados = sinais_validos
    for sinal in sinais_validos:
        flags[sinal] = True

    # 3. Status da missão.
    if missao_id:
        for sinal in sinais_validos:
            atual = missoes.get(missao_id, objetivo.get("status_inicial", "disponivel"))
            novo = _novo_status(atual, sinal, mapa)
            if novo:
                missoes[missao_id] = novo
                res.mudancas_missao.append(_DESCRICAO_MUDANCA[novo])

    # 4. Transição: somente bloqueios diegéticos reais.
    if destino:
        if bloqueio:
            res.motivo_bloqueio, res.pendencia_em_cena = bloqueio
        else:
            aplicar_cena_do_cenario(cena, cenario, destino, flags)
            res.transicao_realizada = True
            res.cena_atual = cena["local_atual"]
            conclusao = objetivo.get("conclusao", {})
            if (
                missao_id
                and conclusao.get("cena_id") == destino
                and missoes.get(missao_id) == "em_andamento"
            ):
                missoes[missao_id] = "concluida"
                res.missao_concluida = True
                res.mudancas_missao.append(_DESCRICAO_MUDANCA["concluida"])
    return res


def texto_objetivo(cenario: dict[str, Any], status: str) -> str:
    descricao = cenario["objetivo"]["descricao"]
    return {
        "concluida": "Objetivo da missão concluído.",
        "recusada": f"Missão recusada: {descricao}",
        "ignorada": f"Missão deixada de lado: {descricao}",
        "cancelada": f"Missão perdida: {descricao}",
        "disponivel": f"Missão oferecida: {descricao}",
    }.get(status, descricao)
