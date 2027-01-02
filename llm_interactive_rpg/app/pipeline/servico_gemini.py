from __future__ import annotations

from typing import Any

from ..motor.social import definicao_npc, pagamento_acordado, rotulo_humor
from .narrador_ia import _rotulo_seguro, texto_para_narrador
from .parser_ia import criar_cena_atual, interpretar_acao
from .schemas import IntentJogador, ResultadoMotor


TURNOS_PARA_PARSER = 3


def contexto_recente(estado: dict[str, Any]) -> dict[str, Any] | None:
    """Memória curta do interpretador, para entender referências e respostas."""
    turnos = [
        {"jogador": texto_para_narrador(turno["texto"]), "narracao": turno["narracao"][:300]}
        for turno in estado.get("historico", [])[-TURNOS_PARA_PARSER:]
    ]
    contexto: dict[str, Any] = {"turnos_recentes": turnos} if turnos else {}
    if estado.get("pergunta_aberta"):
        contexto["pergunta_aberta"] = estado["pergunta_aberta"]
    return contexto or None


_SERVICO = {
    "disponivel": "oferecido, ainda sem resposta do jogador",
    "em_andamento": "aceito pelo jogador",
    "recusada": "recusado pelo jogador",
    "ignorada": "deixado de lado pelo jogador",
    "concluida": "cumprido e pago",
    "cancelada": "desfeito depois de uma agressão",
}


def preparar_narracao(
    resultado: ResultadoMotor,
    *,
    texto: str,
    historico: list[dict[str, Any]],
    cena: dict[str, Any],
    cenario: dict[str, Any] | None = None,
    missoes: dict[str, str] | None = None,
    ouro: int | None = None,
    divida: int | None = None,
) -> None:
    """Dá ao narrador a fala do jogador, a memória da conversa e a interpretação dos NPCs."""
    cenario = cenario or {}
    resultado.texto_jogador = texto_para_narrador(texto)
    resultado.historico_narrativo = [
        {
            "jogador": texto_para_narrador(entrada.get("texto", "")),
            **{campo: entrada[campo] for campo in ("turno", "acao", "alvo", "sucesso", "narracao")},
        }
        for entrada in historico if entrada["status"] == "executado"
    ]
    memorias = cena.get("social", {}).get("npcs", {})
    resultado.npcs_narrativos = []
    for npc in cena.get("npcs", []) + [
        inimigo for inimigo in cena.get("inimigos", []) if inimigo.get("id") in memorias
    ]:
        definicao = definicao_npc(cenario, npc.get("id"))
        memoria = memorias.get(npc.get("id"), {})
        resultado.npcs_narrativos.append({
            "nome": npc.get("nome"),
            "descricao": npc.get("descricao", ""),
            **{
                campo: definicao[campo]
                for campo in ("personalidade", "quer", "fala", "limites", "sabe") if definicao.get(campo)
            },
            "humor": "hostil" if memoria.get("hostil") else rotulo_humor(memoria.get("humor", 0)),
            "lembra": memoria.get("fatos", []),
        })

    personagem = resultado.estado_atualizado.get("personagem", {})
    situacao: dict[str, Any] = {
        "personagem": {
            "nome": _rotulo_seguro(personagem.get("nome"), "Aventureiro"),
            "oficio": personagem.get("oficio_id"),
            "defeito": personagem.get("defeito_id"),
        },
        "objetos_a_vista": [objeto.get("nome") for objeto in cena.get("objetos", [])],
        "caminhos": [saida.get("descricao") for saida in cena.get("saidas", [])],
    }
    if resultado.transicao_realizada or not historico:
        # Só na chegada: repetida a cada turno, a descrição vira bordão na narração.
        situacao["lugar"] = cenario.get("cenas", {}).get(cena.get("cena_id"), {}).get("descricao", "")
    if ouro is not None:
        situacao["ouro_do_jogador"] = ouro
    if divida:
        situacao["divida_do_jogador"] = divida
    objetivo = cenario.get("objetivo", {})
    status = (missoes or {}).get(objetivo.get("id"))
    if status:
        situacao["servico"] = f"{objetivo['descricao']} Situação: {_SERVICO.get(status, status)}."
        recompensa = cenario.get("recompensa", {}).get("ouro")
        if recompensa and status not in {"concluida", "cancelada"}:
            situacao["pagamento_do_servico"] = f"{pagamento_acordado(cena, recompensa)} peças, na entrega"
    resultado.situacao = situacao


def montar_contexto_do_banco(campanha: Any, ficha: Any, personagem: dict[str, Any] | None = None) -> dict[str, Any]:
    estado_personagem = personagem or ficha.para_estado_motor()
    cena = criar_cena_atual(estado_personagem)
    cena["personagem"] = estado_personagem
    cena["campanha"] = {
        "id": campanha.pk,
        "nome": campanha.nome,
        "descricao": campanha.descricao,
        "local_atual": campanha.local_atual,
    }
    cena["npcs"] = [
        {
            "id": f"npc_{npc.pk}",
            "nome": npc.nome,
            "tipo": "npc",
            "descricao": npc.descricao,
            "local": npc.local,
            "condicoes": list(npc.condicoes or []),
            **({"coracoes": npc.coracoes} if npc.coracoes else {}),
            **({"defesa": npc.defesa} if npc.defesa is not None else {}),
        }
        for npc in campanha.npcs.filter(ativo=True).order_by("pk")
    ]
    if campanha.local_atual:
        cena["locais"] = [{"id": campanha.local_atual, "nome": campanha.local_atual}]

    from app.models import Item

    itens = list(Item.objects.order_by("id"))
    cena["equipamentos_validos"] = [item.pk for item in itens]
    cena["catalogo_equipamentos"] = [
        {
            "id": item.pk,
            "nome": item.nome,
            "categoria": item.categoria,
            "dano": item.dano,
            "protecao": item.protecao,
            "a_distancia": item.a_distancia,
            "arremessavel": item.arremessavel,
            "area_m": item.area_m,
            "recarga_turnos": item.recarga_turnos,
        }
        for item in itens
    ]
    return cena


def interpretar_acao_da_campanha(
    texto: str,
    campanha: Any,
    ficha: Any,
    personagem: dict[str, Any],
    cena_atual: dict[str, Any],
) -> IntentJogador:
    contexto = montar_contexto_do_banco(campanha, ficha, personagem)
    contexto.update(cena_atual)
    return interpretar_acao(texto, personagem, contexto)


def persistir_npcs_da_cena(campanha: Any, cena: dict[str, Any]) -> None:
    from app.models import NPC

    for dados in cena.get("npcs", []):
        identificador = str(dados.get("id", ""))
        if not identificador.startswith("npc_"):
            continue
        try:
            npc_id = int(identificador.removeprefix("npc_"))
        except ValueError:
            continue
        npc = NPC.objects.filter(pk=npc_id, campanha=campanha).first()
        if npc is None:
            continue
        campos = []
        for campo in ("coracoes", "defesa", "condicoes"):
            if campo in dados:
                setattr(npc, campo, dados[campo])
                campos.append(campo)
        if campos:
            npc.save(update_fields=campos)
