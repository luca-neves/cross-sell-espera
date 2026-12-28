"""Playbook como código: o YAML diz quem é elegível, o que ofertar e como decidir; este módulo aplica.

Mesmo critério para o time de negócio (lê o YAML) e para o de tecnologia (chama avaliar/ofertar):
o playbook deixa de ser um documento que diverge do que está em produção.
"""
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

OPERADORES = {
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    "in": lambda a, b: a in b,
    "not in": lambda a, b: a not in b,
}


class Regra(BaseModel):
    campo: str
    operador: Literal[">=", "<=", "==", "!=", "in", "not in"]
    valor: Any
    porque: str = Field(min_length=10)  # critério sem porquê vira regra que ninguém sabe se pode mudar


class Oferta(BaseModel):
    tipo: str
    top_k: int = Field(ge=1, le=10)
    min_compras: int = Field(ge=1)
    desempate: Literal["mais_recente"]
    excluir_departamentos: list[str] = []
    porque_exclusao: str = ""


class Metrica(BaseModel):
    nome: str
    direcao: Literal["maior", "menor", "maior_ou_igual"]
    descricao: str = ""
    linha_de_base: float | None = None


class Metricas(BaseModel):
    primaria: Metrica
    secundarias: list[Metrica]
    guardrails: list[Metrica] = Field(min_length=1)


class Desenho(BaseModel):
    unidade: Literal["cliente", "pedido", "loja"]
    porque_unidade: str
    divisao: list[float]
    alfa: float = Field(gt=0, lt=0.2)
    poder: float = Field(ge=0.5, lt=1)
    mde_relativo: float = Field(gt=0)
    covariavel_cuped: str | None = None
    duracao_minima_dias: int = Field(ge=7)


class Fase(BaseModel):
    fase: str
    fracao_trafego: float = Field(gt=0, le=1)
    dias: int | None
    condicao: str


class Playbook(BaseModel):
    id: str
    nome: str
    jornada: Literal["espera", "home_pos_pedido"]
    dono: str
    versao: int
    hipotese: str
    elegibilidade: list[Regra] = Field(min_length=1)
    oferta: Oferta
    metricas: Metricas
    desenho: Desenho
    decisao: dict
    escala: list[Fase]


def carregar(caminho: str | Path) -> Playbook:
    return Playbook(**yaml.safe_load(Path(caminho).read_text(encoding="utf-8")))


def avaliar(playbook: Playbook, cliente: dict) -> tuple[bool, list[str]]:
    """Elegível se passa em todas as regras. Devolve os motivos de recusa (vazio se elegível);
    campo ausente recusa com aviso, em vez de passar calado."""
    recusas = []
    for regra in playbook.elegibilidade:
        if regra.campo not in cliente or cliente[regra.campo] is None:
            recusas.append(f"sem dado: {regra.campo}")
        elif not OPERADORES[regra.operador](cliente[regra.campo], regra.valor):
            recusas.append(f"{regra.campo} {regra.operador} {regra.valor} (tem {cliente[regra.campo]})")
    return not recusas, recusas


def ofertar(playbook: Playbook, historico: dict[int, tuple[int, int, str]], carrinho: set[int]) -> list[int]:
    """Corredores para mostrar na espera.

    historico: corredor -> (compras anteriores, último pedido em que comprou, departamento)
    Ordena por compras (desc), depois o mais recente, depois o id (desempate estável, igual ao SQL).
    """
    o = playbook.oferta
    candidatos = [
        (compras, ultima, corredor) for corredor, (compras, ultima, departamento) in historico.items()
        if corredor not in carrinho and compras >= o.min_compras and departamento not in o.excluir_departamentos
    ]
    candidatos.sort(key=lambda c: (-c[0], -c[1], c[2]))
    return [corredor for _, _, corredor in candidatos[: o.top_k]]
