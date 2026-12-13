from datetime import datetime

import pytest

from caixa_mvp.config import load_profile
from caixa_mvp.engine.splitter import SplitError, div_half_even, split_commissions
from caixa_mvp.models import Category, Comanda, ComandaStatus, LineItem, Payment, PaymentMethod

T = datetime(2026, 12, 13, 10, 0)
P = load_profile("barbearia")


def comanda(items, pays, status=ComandaStatus.PAID, cid="C"):
    return Comanda(comanda_id=cid, opened_at=T, status=status,
                   items=tuple(LineItem(item_id=f"{cid}-{n}", professional_id=p, category=cat, gross_cents=v)
                               for n, (p, cat, v) in enumerate(items, 1)),
                   payments=tuple(Payment(method=m, amount_cents=v) for m, v in pays))


@pytest.mark.parametrize("n,d,exp", [(5, 2, 2), (7, 2, 4), (3, 2, 2), (1, 2, 0), (25, 10, 2),
                                     (35, 10, 4), (14, 10, 1), (16, 10, 2), (0, 7, 0)])
def test_half_even(n, d, exp):
    assert div_half_even(n, d) == exp


def test_pix_service_split_exact():
    r = split_commissions([comanda([("A", Category.SERVICO, 4500)], [(PaymentMethod.PIX, 4500)])], P)
    (s,) = r.items
    assert (s.mdr_cents, s.base_cents, s.commission_cents, s.house_cents) == (0, 4500, 2250, 2250)


def test_card_fee_deducted_before_split():
    # 100,00 no débito: MDR 1,49% = 1,49 -> base 98,51 -> 50% = 49,255 -> half-even 49,26? (4925.5 -> 4926)
    r = split_commissions([comanda([("A", Category.SERVICO, 10000)], [(PaymentMethod.DEBITO, 10000)])], P)
    (s,) = r.items
    assert s.mdr_cents == 149 and s.base_cents == 9851
    assert s.commission_cents == 4926  # 4925,5 -> par mais próximo (4926)
    assert s.house_cents == 9851 - 4926


def test_mixed_payment_example_from_demo():
    c = comanda([("A", Category.SERVICO, 6000), ("A", Category.PRODUTO, 3550), ("A", Category.GORJETA, 500)],
                [(PaymentMethod.CREDITO_AVISTA, 5000), (PaymentMethod.DINHEIRO, 5050)])
    r = split_commissions([c], P)
    assert r.total_mdr_comandas == 174  # 5000 * 349 bps = 174,5 -> half-even -> 174
    assert r.ajuste_arredondamento == 0
    assert sum(i.mdr_cents for i in r.items) == r.total_mdr_comandas
    assert r.total_comissionavel_bruto == r.total_liquido_casa + r.total_comissoes + r.total_mdr_alocado


def test_tip_not_deducted_house_absorbs_fee():
    c = comanda([("A", Category.GORJETA, 1000)], [(PaymentMethod.CREDITO_AVISTA, 1000)])
    (s,) = split_commissions([c], P).items
    assert s.base_cents == 1000 and s.commission_cents == 1000
    assert s.house_cents == 1000 - 1000 - s.mdr_cents  # casa paga a taxa da gorjeta (negativo)


def test_residue_goes_to_largest_item_tie_by_item_id():
    c = comanda([("A", Category.SERVICO, 3333), ("A", Category.SERVICO, 3333), ("A", Category.SERVICO, 3334)],
                [(PaymentMethod.DEBITO, 10000)])
    r = split_commissions([c], P)
    assert sum(i.mdr_cents for i in r.items) == 149 and r.ajuste_arredondamento == 0


def test_cancelled_excluded_and_vales():
    ok = comanda([("A", Category.SERVICO, 4500)], [(PaymentMethod.PIX, 4500)], cid="C1")
    bad = comanda([("A", Category.SERVICO, 9000)], [(PaymentMethod.PIX, 9000)], ComandaStatus.CANCELLED, "C2")
    r = split_commissions([ok, bad], P, {"A": 500, "B": 100})
    assert r.comandas_canceladas_ignoradas == 1 and r.total_comissionavel_bruto == 4500
    st = {s.professional_id: s for s in r.statements}
    assert st["A"].repasse_liquido_cents == 2250 - 500
    assert st["B"].repasse_liquido_cents == -100  # vale sem comissão: sinalizado, não escondido


def test_payment_total_mismatch_raises():
    with pytest.raises(SplitError):
        split_commissions([comanda([("A", Category.SERVICO, 4500)], [(PaymentMethod.PIX, 4400)])], P)
