"""Pareamento em 3 camadas + catálogo de divergências (seção 5). Determinístico, sem chute."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable

from ..models import (BPS_TOTAL, Comanda, ComandaStatus, DrawerDay, PaymentMethod, Profile,
                      Settlement, SettlementSource)
from .cash_drawer import evaluate_drawer
from .invariants import FinLine, FinState, OpState
from .splitter import div_half_even

CARD = {PaymentMethod.DEBITO, PaymentMethod.CREDITO_AVISTA, PaymentMethod.CREDITO_PARCELADO}
SEVERITY = {"MISSING_SETTLEMENT": "Alta", "UNMATCHED_SETTLEMENT": "Média", "AMBIGUOUS_MATCH": "Média",
            "PAYMENT_METHOD_SWAP": "Média", "FEE_DISCREPANCY": "Média", "DUPLICATE_SETTLEMENT": "Alta",
            "CANCELLED_SALE": "Média", "EXPECTED_CASH_MISMATCH": "Alta"}
ORDER = list(SEVERITY)


@dataclass(frozen=True)
class Divergence:
    code: str
    op_refs: tuple[str, ...] = ()     # "C001#0" = pagamento 0 da comanda C001
    fin_refs: tuple[str, ...] = ()    # "ACQUIRER:884401:0"
    amount_cents: int = 0
    at: datetime | None = None
    methods: tuple[str, ...] = ()
    numbers: tuple[tuple[str, int], ...] = ()  # só inteiros: nunca texto livre / PII

    @property
    def severity(self) -> str:
        return SEVERITY[self.code]


@dataclass
class ReconciliationResult:
    divergences: list[Divergence]
    op_states: dict[str, OpState]
    fin_lines: list[FinLine]
    matched_pairs: int = 0
    reconciled_blocks: int = 0
    confirmed: list[tuple[str, str]] = field(default_factory=list)            # (op_ref, fin_ref) aceitos
    rejected: list[tuple[str, str, str]] = field(default_factory=list)        # (op_ref, fin_ref, motivo)

    def codes(self) -> list[str]:
        return [d.code for d in self.divergences]


@dataclass
class _Op:
    ref: str
    comanda_id: str
    method: PaymentMethod
    amount: int
    nsu: str | None
    at: datetime
    done: bool = False


@dataclass
class _Fin:
    ref: str
    s: Settlement
    pool: SettlementSource
    used: bool = False       # consumido por algum pareamento ou divergência
    linked: bool = False     # conciliado de fato (vira CONCILIADA em Inv. 2)


def _pool(m: PaymentMethod) -> SettlementSource:
    return SettlementSource.BANK if m is PaymentMethod.PIX else SettlementSource.ACQUIRER


def _compatible(o: _Op, f: _Fin, tol: int, window: int, same_method: bool = True) -> bool:
    if same_method and (f.pool is not _pool(o.method)
                        or (f.pool is SettlementSource.ACQUIRER and f.s.method is not o.method)):
        return False
    if abs(f.s.gross_cents - o.amount) > tol:
        return False
    if not f.s.has_time:  # só a data: não dá para aplicar a janela de minutos
        return f.s.occurred_at.date() == o.at.date()
    return abs((f.s.occurred_at - o.at).total_seconds()) <= window * 60


class _UF:
    def __init__(self) -> None:
        self.p: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: str, b: str) -> None:
        self.p[self.find(a)] = self.find(b)


def index_refs(comandas: list[Comanda], settlements: list[Settlement]):
    """Referências usadas nas divergências -> objetos (para a tela do gestor). Mesma numeração do reconcile()."""
    ops = {f"{c.comanda_id}#{k}": (c, p) for c in comandas for k, p in enumerate(c.payments)}
    fins, seen = {}, {}
    for s in settlements:
        if s.gross_cents <= 0:
            continue
        key = (s.source.value, s.settlement_id)
        occ = seen.get(key, 0)
        seen[key] = occ + 1
        fins[f"{s.source.value}:{s.settlement_id}:{occ}"] = s
    return ops, fins


def reconcile(comandas: list[Comanda], settlements: list[Settlement], profile: Profile,
              drawer: DrawerDay | None = None,
              confirmations: Iterable[tuple[str, str]] = ()) -> ReconciliationResult:
    """confirmations: vínculos (op_ref, fin_ref) que o gestor confirmou à mão para resolver AMBIGUOUS_MATCH."""
    tol, window = profile.amount_tolerance_cents, profile.match_window_minutes
    divs: list[Divergence] = []

    # --- entradas operacionais ---
    paid_ops: list[_Op] = []
    cancelled_ops: list[_Op] = []
    cash_lines: list[FinLine] = []
    for c in comandas:
        for k, p in enumerate(c.payments):
            if p.method is PaymentMethod.DINHEIRO:
                if c.status is ComandaStatus.PAID:
                    cash_lines.append(FinLine(f"CASH:{c.comanda_id}#{k}", p.amount_cents, p.amount_cents,
                                              FinState.CONCILIADA))
                continue
            op = _Op(f"{c.comanda_id}#{k}", c.comanda_id, p.method, p.amount_cents, p.nsu, c.opened_at)
            (paid_ops if c.status is ComandaStatus.PAID else cancelled_ops).append(op)

    # --- entradas financeiras (créditos; débitos bancários não são vendas) ---
    fins: list[_Fin] = []
    seen: dict[tuple[str, str], int] = {}
    for s in settlements:
        if s.gross_cents <= 0:
            continue
        key = (s.source.value, s.settlement_id)
        occ = seen.get(key, 0)
        seen[key] = occ + 1
        f = _Fin(f"{s.source.value}:{s.settlement_id}:{occ}", s, s.source)
        if occ > 0:  # mesmo NSU/E2EID repetido: extra nunca entra no pareamento
            f.used = True
            divs.append(Divergence("DUPLICATE_SETTLEMENT", (), (f.ref,), s.gross_cents, s.occurred_at,
                                   (s.method.value,) if s.method else ()))
        fins.append(f)

    pairs = blocks = 0

    def fee_check(o: _Op, f_list: list[_Fin], ops: list[_Op]) -> None:
        gross = sum(f.s.gross_cents for f in f_list)
        net = sum(f.s.net_cents for f in f_list)
        expected = sum(div_half_even(x.amount * profile.payment_fees_bps[x.method], BPS_TOTAL) for x in ops)
        actual = gross - net
        if abs(actual - expected) > profile.fee_tolerance_cents * len(f_list):
            divs.append(Divergence("FEE_DISCREPANCY", tuple(x.ref for x in ops), tuple(f.ref for f in f_list),
                                   gross, f_list[0].s.occurred_at, (o.method.value,),
                                   (("fee_esperada_cents", expected), ("fee_real_cents", actual),
                                    ("diferenca_cents", actual - expected))))

    def link(o: _Op, f: _Fin) -> None:
        nonlocal pairs
        o.done = f.used = f.linked = True
        pairs += 1
        fee_check(o, [f], [o])

    # --- Camada 1: identificador forte ---
    by_id = {(f.pool, f.s.settlement_id): f for f in fins if not f.used}
    for o in paid_ops:
        if o.nsu:
            f = by_id.get((_pool(o.method), o.nsu))
            if f and not f.used and abs(f.s.gross_cents - o.amount) <= tol:
                link(o, f)

    # --- Camada 2: agregado por modalidade/dia (maquininha avulsa) ---
    groups: dict[tuple, tuple[list[_Op], list[_Fin]]] = {}
    for o in paid_ops:
        if not o.done and o.method in CARD:
            groups.setdefault((o.at.date(), o.method), ([], []))[0].append(o)
    for f in fins:
        if not f.used and f.pool is SettlementSource.ACQUIRER and f.s.method in CARD:
            g = groups.get((f.s.occurred_at.date(), f.s.method))
            if g:
                g[1].append(f)
    for (_, _), (ops, fl) in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1].value)):
        if ops and fl and abs(sum(o.amount for o in ops) - sum(f.s.gross_cents for f in fl)) <= tol * max(len(ops), len(fl)):
            for o in ops:
                o.done = True
            for f in fl:
                f.used = f.linked = True
            blocks += 1
            fee_check(ops[0], fl, ops)

    # --- Confirmação manual do gestor (antes da camada 3, para reduzir os grupos ambíguos) ---
    confirmed: list[tuple[str, str]] = []
    rejected: list[tuple[str, str, str]] = []
    ops_by_ref = {o.ref: o for o in paid_ops}
    fins_by_ref = {f.ref: f for f in fins}
    for oref, fref in confirmations:
        o, f = ops_by_ref.get(oref), fins_by_ref.get(fref)
        if o is None or f is None:
            rejected.append((oref, fref, "referência inexistente"))
        elif o.done:
            rejected.append((oref, fref, "venda já conciliada"))
        elif f.used:
            rejected.append((oref, fref, "liquidação já usada"))
        elif f.pool is not _pool(o.method) or (f.pool is SettlementSource.ACQUIRER and f.s.method is not o.method):
            rejected.append((oref, fref, "forma de pagamento incompatível"))
        elif abs(f.s.gross_cents - o.amount) > tol:
            rejected.append((oref, fref, "valores diferentes"))
        else:
            link(o, f)
            confirmed.append((oref, fref))

    # --- Camada 3: valor + janela, com trava anti-ambiguidade ---
    def components(ops: list[_Op], fl: list[_Fin], same_method: bool):
        uf, edges = _UF(), 0
        for o in ops:
            for f in fl:
                if _compatible(o, f, tol, window, same_method):
                    uf.union("o:" + o.ref, "f:" + f.ref)
                    edges += 1
        comp: dict[str, tuple[list[_Op], list[_Fin]]] = {}
        for o in ops:
            if "o:" + o.ref in uf.p:
                comp.setdefault(uf.find("o:" + o.ref), ([], []))[0].append(o)
        for f in fl:
            if "f:" + f.ref in uf.p:
                comp.setdefault(uf.find("f:" + f.ref), ([], []))[1].append(f)
        return sorted(comp.values(), key=lambda c: (c[0][0].ref if c[0] else c[1][0].ref))

    open_ops = [o for o in paid_ops if not o.done]
    open_fins = [f for f in fins if not f.used]
    for ops, fl in components(open_ops, open_fins, True):
        if len(ops) == 1 and len(fl) == 1:
            link(ops[0], fl[0])
        else:
            for f in fl:
                f.used = True
            for o in ops:
                o.done = True  # tratado (como divergência), não vira MISSING depois
            divs.append(Divergence("AMBIGUOUS_MATCH", tuple(o.ref for o in ops), tuple(f.ref for f in fl),
                                   ops[0].amount if ops else fl[0].s.gross_cents, ops[0].at if ops else None,
                                   tuple(sorted({o.method.value for o in ops}))))

    # --- Vendas canceladas com liquidação ativa ---
    for o in cancelled_ops:
        cands = [f for f in fins if not f.used and ((o.nsu and f.s.settlement_id == o.nsu
                                                      and f.pool is _pool(o.method))
                                                     or _compatible(o, f, tol, window))]
        if len(cands) >= 1:
            f = cands[0] if o.nsu and cands[0].s.settlement_id == o.nsu else (cands[0] if len(cands) == 1 else None)
            if f is None:
                for c in cands:
                    c.used = True
                divs.append(Divergence("AMBIGUOUS_MATCH", (o.ref,), tuple(c.ref for c in cands), o.amount, o.at,
                                       (o.method.value,)))
                continue
            f.used = True
            divs.append(Divergence("CANCELLED_SALE", (o.ref,), (f.ref,), o.amount, o.at, (o.method.value,)))

    # --- Troca de forma de pagamento (par único e mútuo, métodos diferentes) ---
    open_ops = [o for o in paid_ops if not o.done]
    open_fins = [f for f in fins if not f.used]
    swap_edges = {o.ref: [f for f in open_fins if _compatible(o, f, tol, window, False)
                          and not _compatible(o, f, tol, window, True)] for o in open_ops}
    for o in open_ops:
        cs = swap_edges[o.ref]
        if len(cs) == 1 and sum(1 for x in open_ops if cs[0] in swap_edges[x.ref]) == 1:
            f = cs[0]
            o.done = f.used = True
            divs.append(Divergence("PAYMENT_METHOD_SWAP", (o.ref,), (f.ref,), o.amount, o.at,
                                   (o.method.value, f.s.method.value if f.s.method else "")))

    # --- Sobras e faltas ---
    for o in paid_ops:
        if not o.done:
            divs.append(Divergence("MISSING_SETTLEMENT", (o.ref,), (), o.amount, o.at, (o.method.value,)))
    for f in fins:
        if not f.used:
            f.used = True
            divs.append(Divergence("UNMATCHED_SETTLEMENT", (), (f.ref,), f.s.gross_cents, f.s.occurred_at,
                                   (f.s.method.value,) if f.s.method else ()))

    # --- Gaveta ---
    if drawer is not None:
        r = evaluate_drawer(drawer, comandas)
        if r.mismatch_code:
            divs.append(Divergence("EXPECTED_CASH_MISMATCH", (), (), abs(r.diferenca_cents), None, ("DINHEIRO",),
                                   (("saldo_esperado_cents", r.saldo_esperado_cents),
                                    ("contagem_fisica_cents", r.contagem_fisica_cents),
                                    ("diferenca_cents", r.diferenca_cents),
                                    ("despesas_cents", r.despesas_cents))))

    # --- Estados finais (um por linha) ---
    bad_ops = {r for d in divs if d.code not in {"FEE_DISCREPANCY", "EXPECTED_CASH_MISMATCH", "CANCELLED_SALE"}
               for r in d.op_refs} | {o.ref for o in paid_ops if not o.done}
    states: dict[str, OpState] = {}
    for c in comandas:
        if c.status is ComandaStatus.CANCELLED:
            states[c.comanda_id] = OpState.CANCELADA
        else:
            pending = any(f"{c.comanda_id}#{k}" in bad_ops for k in range(len(c.payments)))
            states[c.comanda_id] = OpState.PENDENTE_OU_DIVERGENTE if pending else OpState.CONCILIADA
    fin_lines = cash_lines + [FinLine(f.ref, f.s.gross_cents, f.s.net_cents,
                                      FinState.CONCILIADA if f.linked else FinState.SOBRA_NAO_LANCADA)
                              for f in fins]
    divs.sort(key=lambda d: (ORDER.index(d.code), d.op_refs, d.fin_refs))
    return ReconciliationResult(divs, states, fin_lines, pairs, blocks, confirmed, rejected)
