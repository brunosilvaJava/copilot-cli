"""As três equações de conservação (seção 4.4). Falha => AccountingInvariantError."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ..models import Comanda, ComandaStatus
from .splitter import SplitResult


class AccountingInvariantError(Exception):
    def __init__(self, failures: list[str]):
        self.failures = failures
        super().__init__("; ".join(failures))


class OpState(str, Enum):
    CONCILIADA = "CONCILIADA"
    CANCELADA = "CANCELADA"
    PENDENTE_OU_DIVERGENTE = "PENDENTE_OU_DIVERGENTE"


class FinState(str, Enum):
    CONCILIADA = "CONCILIADA"
    SOBRA_NAO_LANCADA = "SOBRA_NAO_LANCADA"


@dataclass(frozen=True)
class FinLine:
    """Liquidação (banco/adquirente) ou entrada de dinheiro (gross == net)."""
    line_id: str
    gross_cents: int
    net_cents: int
    state: FinState


@dataclass(frozen=True)
class InvariantReport:
    inv1_ok: bool
    inv2_ok: bool
    inv3_ok: bool
    failures: tuple[str, ...]

    @property
    def all_ok(self) -> bool:
        return self.inv1_ok and self.inv2_ok and self.inv3_ok


def check_operational(comandas: list[Comanda] | tuple[Comanda, ...],
                      states: dict[str, OpState]) -> list[str]:
    """Inv. 1: toda comanda tem exatamente um estado final; os totais fecham."""
    fails: list[str] = []
    ids = [c.comanda_id for c in comandas]
    if len(set(ids)) != len(ids):
        fails.append("INV1: comanda_id duplicado")
    missing = [i for i in ids if i not in states]
    extra = [i for i in states if i not in set(ids)]
    if missing:
        fails.append(f"INV1: comandas sem estado final: {missing}")
    if extra:
        fails.append(f"INV1: estados para comandas inexistentes: {extra}")
    for c in comandas:
        st = states.get(c.comanda_id)
        if st is OpState.CANCELADA and c.status is not ComandaStatus.CANCELLED:
            fails.append(f"INV1: {c.comanda_id} marcada CANCELADA mas status operacional é PAID")
        if st is OpState.CONCILIADA and c.status is ComandaStatus.CANCELLED:
            fails.append(f"INV1: {c.comanda_id} cancelada não pode ser CONCILIADA")
    if missing:
        return fails
    total = sum(c.total_cents for c in comandas)
    by = {s: sum(c.total_cents for c in comandas if states[c.comanda_id] is s) for s in OpState}
    if total != sum(by.values()):
        fails.append(f"INV1: operacional {total} != conciliado+cancelado+pendente {sum(by.values())}")
    return fails


def check_financial(lines: list[FinLine] | tuple[FinLine, ...]) -> list[str]:
    """Inv. 2: liquido + taxas reais == conciliado bruto + sobras não lançadas."""
    fails: list[str] = []
    ids = [l.line_id for l in lines]
    if len(set(ids)) != len(ids):
        fails.append("INV2: linha financeira duplicada (consumo duplo)")
    for l in lines:
        if l.net_cents > l.gross_cents:
            fails.append(f"INV2: {l.line_id} líquido > bruto")
    liquido = sum(l.net_cents for l in lines)
    taxas = sum(l.gross_cents - l.net_cents for l in lines)
    conc = sum(l.gross_cents for l in lines if l.state is FinState.CONCILIADA)
    sobras = sum(l.gross_cents for l in lines if l.state is FinState.SOBRA_NAO_LANCADA)
    if liquido + taxas != conc + sobras:
        fails.append(f"INV2: {liquido}+{taxas} != {conc}+{sobras}")
    return fails


def check_split(r: SplitResult) -> list[str]:
    """Inv. 3: comissionável == casa + comissões + MDR alocado + ajuste (que deve ser 0)."""
    fails: list[str] = []
    rhs = r.total_liquido_casa + r.total_comissoes + r.total_mdr_alocado + r.ajuste_arredondamento
    if r.total_comissionavel_bruto != rhs:
        fails.append(f"INV3: comissionável {r.total_comissionavel_bruto} != {rhs}")
    if r.ajuste_arredondamento != 0:
        fails.append(f"INV3: ajuste_arredondamento={r.ajuste_arredondamento} (deve ser 0)")
    soma_stmt = sum(s.commission_cents for s in r.statements)
    if soma_stmt != r.total_comissoes:
        fails.append(f"INV3: extratos por profissional {soma_stmt} != comissões {r.total_comissoes}")
    return fails


def run_invariants(comandas, op_states: dict[str, OpState], fin_lines, split: SplitResult,
                   *, raise_on_fail: bool = True) -> InvariantReport:
    f1, f2, f3 = check_operational(comandas, op_states), check_financial(fin_lines), check_split(split)
    rep = InvariantReport(not f1, not f2, not f3, tuple(f1 + f2 + f3))
    if raise_on_fail and not rep.all_ok:
        raise AccountingInvariantError(list(rep.failures))
    return rep
