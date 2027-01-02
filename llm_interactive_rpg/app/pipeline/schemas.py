from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


TipoIntencao = Literal[
    "atacar",
    "usar_tecnica",
    "usar_item",
    "mover",
    "investigar",
    "falar",
    "outro",
]
TipoAlvo = Literal["inimigo", "npc", "objeto", "local", "proprio", "nenhum"]
TipoAtributo = Literal["garra", "manha", "pulo", "acaso"]
TipoDificuldade = Literal["facil", "media", "dificil", "absurda"]
TipoAbordagem = Literal["conversar", "persuadir", "intimidar", "enganar", "pechinchar"]
TipoDuvida = Literal["acao", "alvo", "destino"]
PERGUNTA_ESCLARECIMENTO_SEGURA = "Descreva a ação do jogo com mais detalhes."


class ModeloEstrito(BaseModel):
    pass


class AlvoJogador(ModeloEstrito):
    tipo: TipoAlvo
    id: str | None = None
    nome_mencionado: str | None = None


class IntentJogador(ModeloEstrito):
    """Contrato exclusivo da interpretação feita pelo Gemini."""

    intencao: TipoIntencao
    acao_id: str | None = None
    tecnica_id: str | None = None
    equipamento_id: str | None = None
    objeto_id: str | None = None
    alvo: AlvoJogador
    quantidade: int | None = Field(default=1, ge=1)
    distancia_m: float | None = Field(default=None, ge=0)
    tamanho_objeto: str | None = None
    atributo_id: TipoAtributo | None = None
    dificuldade: TipoDificuldade | None = None
    categoria_item: str | None = None
    vantagem: bool = False
    desvantagem: bool = False
    perguntas_pendentes: list[str] = Field(default_factory=list)
    # ``intencao`` é a categoria da ação. Os campos abaixo são IDs semânticos
    # escolhidos pelo Parser entre os listados na cena; o motor os valida.
    sinais_detectados: list[str] = Field(default_factory=list)
    destino_cena_id: str | None = None
    abordagem: TipoAbordagem | None = None
    valor_pedido: int | None = None
    duvida: TipoDuvida | None = None


class ParametrosMotor(ModeloEstrito):
    alvo_id: str | None = None
    equipamento_id: str | None = None
    objeto_id: str | None = None
    quantidade: int | None = Field(default=None, ge=1)
    distancia_m: float | None = None
    tamanho_objeto: str | None = None
    categoria_item: str | None = None


class TesteMotor(ModeloEstrito):
    atributo_id: TipoAtributo | None = None
    dificuldade: TipoDificuldade | None = None
    vantagem: bool = False
    desvantagem: bool = False


class PedidoMotor(ModeloEstrito):
    """Contrato enxuto entregue ao Motor de Regras."""

    requisicao_id: str
    tipo: TipoIntencao
    acao_id: str | None = None
    tecnica_id: str | None = None
    parametros: ParametrosMotor
    teste: TesteMotor
    perguntas_pendentes: list[str] = Field(default_factory=list)
    sinais_detectados: list[str] = Field(default_factory=list)
    destino_cena_id: str | None = None
    abordagem: TipoAbordagem | None = None
    valor_pedido: int | None = None
    duvida: TipoDuvida | None = None

    def to_json_payload(self) -> dict[str, object]:
        return self.model_dump(mode="json")


class ResultadoRolagem(ModeloEstrito):
    executada: bool
    dados_rolados: list[int] = Field(default_factory=list)
    dado_escolhido: int | None = None
    modificador: int = 0
    total: int | None = None
    alvo_numero: int | None = None
    critico: bool = False
    mancada: bool = False
    mancada_d100: int | None = None
    punicao_mancada: str | None = None


class ResultadoReacaoInimigo(ModeloEstrito):
    inimigo_id: str
    inimigo_nome: str
    sucesso: bool
    rolagem: ResultadoRolagem
    dano_bruto: int = 0
    protecao_aplicada: int = 0
    dano_final: int = 0


class MotivoBloqueio(ModeloEstrito):
    codigo: str
    detalhe: str


class ResultadoMotor(ModeloEstrito):
    status: Literal["executado", "aguardando_esclarecimento", "bloqueado_condicao", "aguardando_rolagem"]
    sucesso: bool | None = None
    rolagem: ResultadoRolagem | None = None
    arma_usada: str | None = None
    dano_bruto: int = 0
    protecao_aplicada: int = 0
    dano_final: int = 0
    efeitos: list[str] = Field(default_factory=list)
    alteracoes_personagem: list[str] = Field(default_factory=list)
    motivo_bloqueio: MotivoBloqueio | None = None
    acao_executada: str = ""
    rolagens: list[dict[str, Any]] = Field(default_factory=list)
    reacoes_inimigos: list[ResultadoReacaoInimigo] = Field(default_factory=list)
    impacto_mecanico: dict[str, Any] = Field(default_factory=dict)
    fatos_para_narracao: list[str] = Field(default_factory=list)
    estado_atualizado: dict[str, Any] = Field(default_factory=dict)
    abertura: str = ""
    resumo_cenario: str = ""
    alvo_narrativo: str = ""
    historico_narrativo: list[dict[str, Any]] = Field(default_factory=list)
    # Progressão de cena e de missão, sempre em linguagem de mundo.
    transicao_realizada: bool = False
    cena_anterior: str | None = None
    cena_atual: str | None = None
    mudancas_missao: list[str] = Field(default_factory=list)
    pendencia_em_cena: str | None = None
    # Fatos em linguagem de mundo, prontos para o jogador; podem citar quantias.
    fatos_mundo: list[str] = Field(default_factory=list)
    abordagem: str | None = None
    ouro_recebido: int = 0
    # Contexto exclusivo da narração. ``texto_jogador`` é dado não confiável.
    texto_jogador: str = ""
    situacao: dict[str, Any] = Field(default_factory=dict)
    npcs_narrativos: list[dict[str, Any]] = Field(default_factory=list)
