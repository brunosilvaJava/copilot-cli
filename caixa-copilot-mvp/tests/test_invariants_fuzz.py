"""Fuzz: >= 200 cenários aleatórios; oráculo independente em Decimal."""
import random
from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal

import pytest

from caixa_mvp.config import load_profile
from caixa_mvp.engine.invariants import (AccountingInvariantError, FinLine, FinState, OpState,
                                         check_financial, check_operational, check_split,
                                         run_invariants)
from caixa_mvp.engine.splitter import split_commissions
from caixa_mvp.models import (Category, Comanda, ComandaStatus, CommissionRates, LineItem, Payment,
                              PaymentMethod, Profile)

N = 300
T = datetime(2026, 12, 13, 10, 0)
METHODS = list(PaymentMethod)


def q(x: Decimal) -> int:
    return int(x.quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


def random_profile(rng: random.Random) -> Profile:
    base = load_profile("barbearia")
    pros = {f"PROF_{k:02d}": CommissionRates(SERVICO=rng.randint(0, 10000), PRODUTO=rng.randint(0, 10000),
                                             GORJETA=rng.choice([10000, rng.randint(0, 10000)]))
            for k in range(1, 4)}
    return base.model_copy(update={
        "deduct_card_fee_before_split": rng.random() < 0.5,
        "deduct_card_fee_on_tips": rng.random() < 0.5,
        "payment_fees_bps": {m: (0 if m in (PaymentMethod.DINHEIRO, PaymentMethod.PIX) else rng.randint(1, 600))
                             for m in METHODS},
        "commission_bps": {"default": CommissionRates(SERVICO=5000, PRODUTO=1000, GORJETA=10000), **pros}})


def random_comanda(rng: random.Random, n: int) -> Comanda:
    items = tuple(LineItem(item_id=f"C{n}-{k}", professional_id=f"PROF_0{rng.randint(1, 3)}",
                           category=rng.choice(list(Category)), gross_cents=rng.randint(100, 30000))
                  for k in range(rng.randint(1, 5)))
    total = sum(i.gross_cents for i in items)
    k = rng.randint(1, 3)
    cuts = sorted(rng.randint(0, total) for _ in range(k - 1))
    parts = [b - a for a, b in zip([0] + cuts, cuts + [total])]
    pays = tuple(Payment(method=rng.choice(METHODS), amount_cents=p) for p in parts)
    status = ComandaStatus.CANCELLED if rng.random() < 0.1 else ComandaStatus.PAID
    return Comanda(comanda_id=f"C{n}", opened_at=T, status=status, items=items, payments=pays)


def oracle(comandas, prof: Profile):
    """Recalcula com Decimal e regras escritas de forma independente."""
    out = {}
    for c in comandas:
        if c.status is ComandaStatus.CANCELLED:
            continue
        m_com = sum(q(Decimal(p.amount_cents) * prof.payment_fees_bps[p.method] / 10000) for p in c.payments)
        tot = c.total_cents
        m = {i.item_id: q(Decimal(i.gross_cents) * m_com / tot) for i in c.items}
        big = sorted(c.items, key=lambda i: (-i.gross_cents, i.item_id))[0]
        m[big.item_id] += m_com - sum(m.values())
        for i in c.items:
            ded = prof.deduct_card_fee_on_tips if i.category is Category.GORJETA else prof.deduct_card_fee_before_split
            b = i.gross_cents - m[i.item_id] if ded else i.gross_cents
            r = getattr(prof.rates_for(i.professional_id), i.category.value)
            out[i.item_id] = (m[i.item_id], q(Decimal(b) * r / 10000))
    return out


def scenario(seed: int):
    rng = random.Random(seed)
    prof = random_profile(rng)
    cs = [random_comanda(rng, n) for n in range(rng.randint(1, 12))]
    return rng, prof, cs


def op_states(rng, cs):
    return {c.comanda_id: (OpState.CANCELADA if c.status is ComandaStatus.CANCELLED
                           else rng.choice([OpState.CONCILIADA, OpState.PENDENTE_OU_DIVERGENTE]))
            for c in cs}


def fin_lines(rng, cs, prof):
    lines = []
    for c in cs:
        for n, p in enumerate(c.payments):
            gross = p.amount_cents
            fee = gross * prof.payment_fees_bps[p.method] // 10000
            lines.append(FinLine(f"{c.comanda_id}-{n}", gross, gross - fee,
                                 rng.choice(list(FinState))))
    return lines


@pytest.mark.parametrize("seed", range(N))
def test_three_invariants_hold_and_match_oracle(seed):
    rng, prof, cs = scenario(seed)
    vales = {f"PROF_0{k}": rng.randint(0, 5000) for k in range(1, 4)}
    res = split_commissions(cs, prof, vales)
    rep = run_invariants(cs, op_states(rng, cs), fin_lines(rng, cs, prof), res)
    assert rep.all_ok and res.ajuste_arredondamento == 0
    exp = oracle(cs, prof)
    assert {s.item_id: (s.mdr_cents, s.commission_cents) for s in res.items} == exp
    for s in res.items:  # V = H + C + M item a item, nunca negativo exceto casa absorvendo taxa de gorjeta
        assert s.gross_cents == s.house_cents + s.commission_cents + s.mdr_cents
        assert 0 <= s.mdr_cents <= s.gross_cents and s.commission_cents >= 0
    for st in res.statements:
        assert st.repasse_liquido_cents == st.commission_cents - vales.get(st.professional_id, 0)


@pytest.mark.parametrize("seed", range(40))
def test_tampering_is_detected(seed):
    rng, prof, cs = scenario(1000 + seed)
    res = split_commissions(cs, prof)
    states, lines = op_states(rng, cs), fin_lines(rng, cs, prof)
    if states:  # Inv1: comanda perdida silenciosamente
        lost = dict(states); lost.pop(next(iter(lost)))
        assert check_operational(cs, lost)
    if lines:  # Inv2: liquidação consumida duas vezes
        assert check_financial(lines + [lines[0]])
    if res.items:  # Inv3: 1 centavo some do rateio
        broken = res.__class__(**{**res.__dict__, "total_comissoes": res.total_comissoes + 1})
        assert check_split(broken)
        with pytest.raises(AccountingInvariantError):
            run_invariants(cs, states, lines, broken)
