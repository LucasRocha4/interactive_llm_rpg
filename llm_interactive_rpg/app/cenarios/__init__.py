from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from ..motor.progressao import aplicar_cena_do_cenario, sem_campos_narrativos
from ..pipeline.parser_ia import metadados_cena


CENARIOS_ROOT = Path(__file__).resolve().parent
# Resumo de "Ambientação - O Mundo de Tetragon", comum a todos os cenários.
LORE_MUNDO = (
    "O mundo é Tetragon, um platô quadrado cercado por abismos onde os oceanos viram névoa. "
    "A Espinha de Obsidiana, uma cordilheira negra, separa dois reinos. Auria, a noroeste, tem campos "
    "dourados e cidades de mármore; é governada pela Ordem da Vigília, que preza lei, agricultura e magia de cura. "
    "Vesper, a sudeste, tem pântanos e cânions vermelhos; é governada pelo Conclave de Ferro, pragmático, "
    "de mineração e alquimia. A Fenda do Meio é a única passagem segura entre eles, neutra e cheia de mercadores. "
    "A Praga, ou Mancha Cinzenta, brota do solo: a terra vira cinza, a água fica oleosa, animais se deformam "
    "e não sentem dor. Cura só a retarda; fogo químico e sal negro só a contêm. Ninguém sabe a origem dela."
)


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
        "npcs": [sem_campos_narrativos(npc) for npc in cenario["npcs"]],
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
    if "cenas" in cenario:
        aplicar_cena_do_cenario(cena, cenario, cenario["cena_inicial"])
    return cena


def migrar_cena_para_saidas(cena: dict[str, Any], cenario_id: str) -> bool:
    """Leva cenas salvas antes do modelo de saídas para ele, sem perder o estado mecânico."""
    if not cenario_id or cena.get("cena_id"):
        return False
    cenario = carregar_cenario(cenario_id)
    if "cenas" not in cenario:
        return False
    local = next((l["id"] for l in cenario["locais"] if l["nome"] == cena.get("local_atual")), None)
    destino = local if local in cenario["cenas"] else cenario["cena_inicial"]
    aplicar_cena_do_cenario(cena, cenario, destino)
    return True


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
    return f"{resumo}\n{LORE_MUNDO}"
