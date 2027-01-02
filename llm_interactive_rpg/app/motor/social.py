"""Regras sociais: negociação, humor e memória dos NPCs, e consequências de violência.

O estado fica em ``cena["social"]``, que sobrevive às trocas de cena:

    {"npcs": {id: {"humor": int, "fatos": [str], "hostil": bool}}, "acordo": int}

Os textos devolvidos em ``fatos_mundo`` são frases prontas para o jogador: servem de
fonte de verdade ao narrador e de narração quando a IA não está disponível.
"""
from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, Any

from ..pipeline.schemas import PedidoMotor, ResultadoMotor

if TYPE_CHECKING:
    from .regras_engine import MotorRegras


HUMOR_MINIMO, HUMOR_MAXIMO = -3, 3
LIMITE_FATOS_NPC = 6
FALHAS_PARA_ENCERRAR_NEGOCIACAO = 2
COMBATE_PADRAO = {
    "defesa": 10,
    "protecao": 0,
    "coracoes": {"atual": 6, "maximo": 6},
    "nivel": 1,
    "atributos": {"garra": 1, "manha": 1, "pulo": 1, "acaso": 1},
    "ataque": {"atributo_id": "garra", "dano": 1},
}


def memoria_npc(cena: dict[str, Any], npc_id: str) -> dict[str, Any]:
    npcs = cena.setdefault("social", {}).setdefault("npcs", {})
    return npcs.setdefault(npc_id, {"humor": 0, "fatos": []})


def lembrar(cena: dict[str, Any], npc_id: str, fato: str) -> None:
    memoria = memoria_npc(cena, npc_id)
    fatos = [item for item in memoria["fatos"] if item != fato]
    memoria["fatos"] = (fatos + [fato])[-LIMITE_FATOS_NPC:]


def mudar_humor(cena: dict[str, Any], npc_id: str, delta: int) -> None:
    memoria = memoria_npc(cena, npc_id)
    memoria["humor"] = max(HUMOR_MINIMO, min(HUMOR_MAXIMO, memoria["humor"] + delta))


def rotulo_humor(humor: int) -> str:
    if humor <= HUMOR_MINIMO:
        return "furioso"
    if humor < 0:
        return "irritado"
    return "simpático" if humor > 0 else "neutro"


def npc_hostil(cena: dict[str, Any], npc_id: str) -> bool:
    return bool(cena.get("social", {}).get("npcs", {}).get(npc_id, {}).get("hostil"))


def pagamento_acordado(cena: dict[str, Any], base: int) -> int:
    return cena.get("social", {}).get("acordo", base)


def _pecas(valor: int) -> str:
    return "1 peça de ouro" if valor == 1 else f"{valor} peças de ouro"


def _dificuldade(motor: MotorRegras, cena: dict[str, Any], npc: dict[str, Any], nivel: str) -> int:
    humor = memoria_npc(cena, npc["id"])["humor"]
    return max(5, min(20, motor.obter_valor_dificuldade(nivel) - 2 * humor))


def resolver_social(
    motor: MotorRegras, pedido: PedidoMotor, personagem: dict[str, Any],
    cena: dict[str, Any], npc: dict[str, Any],
) -> ResultadoMotor:
    if pedido.abordagem == "pechinchar":
        return _pechinchar(motor, pedido, personagem, cena, npc)

    abordagem = pedido.abordagem
    atributo = "garra" if abordagem == "intimidar" else "manha"
    nivel = npc.get("resistencia", {}).get(abordagem, "media")
    rolagem = motor._rolar_teste_jogador(
        personagem,
        motor._atributo(personagem, atributo), _dificuldade(motor, cena, npc, nivel),
        desvantagem="zonzo" in personagem.get("condicoes", []),
    )
    sucesso = motor._sucesso(rolagem)
    nome = npc["nome"]
    textos = {
        "persuadir": (f"Seus argumentos convencem {nome}.", f"{nome} não se deixa convencer."),
        "intimidar": (f"{nome} se intimida e recua.", f"{nome} não se intimida com você."),
        "enganar": (f"{nome} acredita na sua história.", f"{nome} percebe que você está mentindo."),
    }
    fato = textos[abordagem][0 if sucesso else 1]
    if sucesso:
        mudar_humor(cena, npc["id"], {"persuadir": 1, "intimidar": -1}.get(abordagem, 0))
        memoria_npc(cena, npc["id"])["abriu_se"] = True
    else:
        mudar_humor(cena, npc["id"], -1)
    lembrar(cena, npc["id"], fato)
    return ResultadoMotor(status="executado", sucesso=sucesso, rolagem=rolagem, fatos_mundo=[fato])


def _pechinchar(
    motor: MotorRegras, pedido: PedidoMotor, personagem: dict[str, Any],
    cena: dict[str, Any], npc: dict[str, Any],
) -> ResultadoMotor:
    nome, npc_id = npc["nome"], npc["id"]

    def resposta(*fatos: str, sucesso: bool, rolagem=None) -> ResultadoMotor:
        return ResultadoMotor(
            status="executado", sucesso=sucesso, rolagem=rolagem, fatos_mundo=list(fatos),
        )

    negociacao = npc.get("negociacao")
    if not negociacao:
        return resposta(f"{nome} não tem nenhum pagamento a negociar com você.", sucesso=False)
    if cena.get("objetivo") in cena.get("fatos", []):
        return resposta(f"O serviço já foi pago, e {nome} não reabre a conta.", sucesso=False)

    memoria = memoria_npc(cena, npc_id)
    atual = pagamento_acordado(cena, negociacao["base"])
    teto = negociacao["teto"]
    valor = pedido.valor_pedido if (pedido.valor_pedido or 0) > 0 else None
    oferta = f"O pagamento continua em {_pecas(atual)}, na entrega."

    if valor is not None and valor <= atual:
        return resposta(
            f"{nome} concorda na hora: o serviço já paga {_pecas(atual)}, na entrega.", sucesso=True,
        )
    if valor is not None and valor > teto * 2:
        # Absurdo: nenhum dado torna isso possível.
        mudar_humor(cena, npc_id, -1)
        lembrar(cena, npc_id, f"Você pediu {_pecas(valor)}, um valor absurdo, e ouviu um não.")
        return resposta(
            f"Você pede {_pecas(valor)}, e {nome} acha o valor absurdo e recusa.",
            oferta, sucesso=False,
        )
    if atual >= teto:
        return resposta(f"{nome} não tem mais de onde tirar dinheiro.", oferta, sucesso=False)
    if (
        memoria["humor"] <= HUMOR_MINIMO
        or memoria.get("falhas_negociacao", 0) >= FALHAS_PARA_ENCERRAR_NEGOCIACAO
    ):
        return resposta(f"{nome} se recusa a continuar discutindo preço.", oferta, sucesso=False)

    nivel = "dificil" if valor is not None and valor > teto else "media"
    rolagem = motor._rolar_teste_jogador(
        personagem,
        motor._atributo(personagem, "manha"), _dificuldade(motor, cena, npc, nivel),
        desvantagem="zonzo" in personagem.get("condicoes", []),
    )
    if motor._sucesso(rolagem):
        novo = min(teto, valor if valor is not None else atual + 2)
        cena["social"]["acordo"] = novo
        lembrar(cena, npc_id, f"Combinou pagar {_pecas(novo)} na entrega.")
        return resposta(
            f"{nome} cede e aumenta o pagamento para {_pecas(novo)}, na entrega.",
            sucesso=True, rolagem=rolagem,
        )
    memoria["falhas_negociacao"] = memoria.get("falhas_negociacao", 0) + 1
    mudar_humor(cena, npc_id, -1)
    lembrar(cena, npc_id, "Você tentou aumentar o pagamento e ouviu um não.")
    return resposta(f"{nome} recusa aumentar o pagamento.", oferta, sucesso=False, rolagem=rolagem)


def preparar_para_combate(npc: dict[str, Any]) -> None:
    """Completa os dados de combate de um NPC que nunca precisou deles."""
    for campo, padrao in COMBATE_PADRAO.items():
        if campo not in npc:
            npc[campo] = deepcopy(npc.get("combate", {}).get(campo, padrao))


def tornar_hostil(cena: dict[str, Any], npc: dict[str, Any]) -> None:
    """Move o NPC agredido para os inimigos; quem assistiu passa a desconfiar do jogador."""
    cena["npcs"] = [outro for outro in cena.get("npcs", []) if outro is not npc]
    npc["tipo"] = "inimigo"
    cena.setdefault("inimigos", []).append(npc)
    memoria_npc(cena, npc["id"]).update(humor=HUMOR_MINIMO, hostil=True)
    lembrar(cena, npc["id"], "Você atacou sem aviso.")
    for testemunha in cena["npcs"]:
        mudar_humor(cena, testemunha["id"], -2)
        lembrar(cena, testemunha["id"], f"Viu você atacar {npc['nome']}.")


def definicao_npc(cenario: dict[str, Any], npc_id: str | None) -> dict[str, Any]:
    grupos = [cenario.get("npcs", [])] + [c.get("npcs", []) for c in cenario.get("cenas", {}).values()]
    return next(
        (npc for grupo in grupos for npc in grupo if isinstance(npc, dict) and npc.get("id") == npc_id),
        {},
    )


def aplicar_consequencias(
    cena: dict[str, Any], cenario: dict[str, Any], missoes: dict[str, str], flags: dict[str, Any],
) -> list[str]:
    """Efeitos duradouros de ter atacado NPCs do cenário. Cada um acontece uma única vez."""
    fatos = []
    regra = cenario.get("consequencia_ataque")
    agredidos = [
        npc_id for npc_id in cena.get("social", {}).get("npcs", {})
        if npc_hostil(cena, npc_id) and definicao_npc(cenario, npc_id)
    ]
    if regra and agredidos and not flags.get(regra["flag"]):
        flags[regra["flag"]] = True
        fatos.append(regra["fato"])

    objetivo = cenario.get("objetivo", {})
    missao_id = objetivo.get("id")
    if (
        objetivo.get("contratante_id") in agredidos
        and missoes.get(missao_id) not in {"concluida", "cancelada"}
    ):
        missoes[missao_id] = "cancelada"
        fatos.append("Depois da agressão, a oferta de trabalho está desfeita.")
    return fatos


def revelar_segredo(cena: dict[str, Any], cenario: dict[str, Any], npc_id: str | None) -> str | None:
    """Entrega o segredo do NPC que se abriu com o jogador, uma única vez."""
    memoria = cena.get("social", {}).get("npcs", {}).get(npc_id or "")
    if not memoria or not memoria.get("abriu_se") or memoria.get("segredo_revelado"):
        return None
    definicao = definicao_npc(cenario, npc_id)
    if not definicao.get("segredo"):
        return None
    memoria["segredo_revelado"] = True
    lembrar(cena, npc_id, f"Contou a você: {definicao['segredo']}")
    return f"{definicao['nome']} deixa escapar: {definicao['segredo']}"
