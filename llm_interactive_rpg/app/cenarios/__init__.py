from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from ..pipeline.parser_ia import metadados_cena


CENARIOS_ROOT = Path(__file__).resolve().parent


def carregar_cenario(cenario_id: str) -> dict[str, Any]:
    if not isinstance(cenario_id, str) or not cenario_id:
        raise ValueError("Informe um cenário válido.")
    caminho = CENARIOS_ROOT / f"{cenario_id}.json"
    if caminho.parent != CENARIOS_ROOT or not caminho.is_file():
        raise ValueError("Cenário inicial desconhecido.")
    with caminho.open(encoding="utf-8") as arquivo:
        cenario = json.load(arquivo)
    if cenario.get("id") != cenario_id:
        raise ValueError(f"O ID do cenário não corresponde ao arquivo {caminho.name}.")
    return cenario


def listar_cenarios() -> list[dict[str, str]]:
    cenarios = []
    for caminho in sorted(CENARIOS_ROOT.glob("*.json")):
        cenario = carregar_cenario(caminho.stem)
        cenarios.append({
            "id": cenario["id"],
            "nome": cenario["nome"],
            "resumo_curto": cenario["resumo_curto"],
            "texto_card": cenario["texto_card"],
        })
    ordem = ["auria", "vesper", "obsidiana"]
    cenarios.sort(key=lambda c: ordem.index(c["id"]) if c["id"] in ordem else len(ordem))
    return cenarios


def criar_cena_campanha(personagem: dict[str, Any], cenario_id: str = "") -> dict[str, Any]:
    if not cenario_id:
        from ..pipeline.parser_ia import criar_cena_atual

        return criar_cena_atual(personagem)

    cenario = carregar_cenario(cenario_id)
    objetivo = deepcopy(cenario["objetivo"])
    cena = {
        **metadados_cena(),
        "cenario_id": cenario["id"],
        "inimigos": deepcopy(cenario["inimigos"]),
        "npcs": deepcopy(cenario["npcs"]),
        "locais": deepcopy(cenario["locais"]),
        "objetos": deepcopy(cenario["objetos"]),
        "local_atual": cenario["local_atual"],
        "objetivo": f"cenario:{objetivo['id']}",
        "objetivo_descricao": objetivo["descricao"],
        "objetivo_cenario": objetivo,
        "fatos": [],
        "abertura_transicao": False,
        "turno": 0,
        "dia": 1,
    }
    return cena


def resumo_para_narrador(cenario_id: str, flags: dict[str, Any]) -> str:
    if not cenario_id:
        return ""
    cenario = carregar_cenario(cenario_id)
    resumo = cenario["resumo_curto"]
    segredos = [
        segredo["texto"]
        for segredo in cenario.get("segredos", [])
        if flags.get(segredo["revelar_quando"])
    ]
    if segredos:
        resumo += "\nSegredo revelado: " + " ".join(segredos)
    return resumo
