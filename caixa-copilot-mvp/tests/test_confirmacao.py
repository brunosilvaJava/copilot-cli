from datetime import datetime, timedelta
from pathlib import Path

import pytest

from caixa_mvp.config import load_profile
from caixa_mvp.engine.invariants import check_financial, check_operational
from caixa_mvp.engine.reconciler import index_refs, reconcile
from caixa_mvp.extractors.deterministic import (parse_acquirer_report, parse_drawer, parse_ofx,
                                                parse_system_report)
from caixa_mvp.models import (Category, Comanda, ComandaStatus, LineItem, Payment, PaymentMethod, Settlement,
                              SettlementSource)
from caixa_mvp.pipeline import run_closing

P = load_profile("barbearia")
T0 = datetime(2026, 12, 13, 10, 0)
D = Path(__file__).resolve().parents[1] / "demo_data" / "barbearia_sabado_divergencias"


def com(cid, at, method=PaymentMethod.PIX, amount=4500, nsu=None):
    return Comanda(comanda_id=cid, opened_at=at, status=ComandaStatus.PAID,
                   items=(LineItem(item_id=cid + "-1", professional_id="PROF_01", category=Category.SERVICO,
                                   gross_cents=amount),),
                   payments=(Payment(method=method, amount_cents=amount, nsu=nsu),))


def pix(sid, at, amount=4500):
    return Settlement(source=SettlementSource.BANK, settlement_id=sid, occurred_at=at, method=PaymentMethod.PIX,
                      gross_cents=amount, net_cents=amount)


def ambiguous():
    cs = [com("A", T0), com("B", T0 + timedelta(minutes=5))]
    ss = [pix("1", T0 + timedelta(minutes=1)), pix("2", T0 + timedelta(minutes=6))]
    return cs, ss


def test_without_confirmation_it_stays_ambiguous():
    cs, ss = ambiguous()
    assert reconcile(cs, ss, P).codes() == ["AMBIGUOUS_MATCH"]


def test_confirming_one_pair_resolves_the_whole_group():
    cs, ss = ambiguous()
    r = reconcile(cs, ss, P, confirmations=[("A#0", "BANK:1:0")])
    assert r.codes() == [] and r.matched_pairs == 2          # o outro par sobra 1x1 e fecha sozinho
    assert r.confirmed == [("A#0", "BANK:1:0")] and r.rejected == []


def test_manager_may_confirm_a_crossed_pairing():
    cs, ss = ambiguous()
    r = reconcile(cs, ss, P, confirmations=[("A#0", "BANK:2:0"), ("B#0", "BANK:1:0")])
    assert r.codes() == [] and len(r.confirmed) == 2


def test_invalid_confirmations_are_rejected_with_reason():
    cs, ss = ambiguous()
    r = reconcile(cs, ss, P, confirmations=[
        ("Z#0", "BANK:1:0"),            # venda inexistente
        ("A#0", "BANK:1:0"),            # válido
        ("B#0", "BANK:1:0"),            # liquidação já usada
        ("A#0", "BANK:2:0")])           # venda já conciliada
    assert r.confirmed == [("A#0", "BANK:1:0")]
    assert [x[2] for x in r.rejected] == ["referência inexistente", "liquidação já usada", "venda já conciliada"]


def test_value_and_method_mismatch_are_rejected():
    cs = [com("A", T0, amount=4500)]
    ss = [pix("1", T0, amount=5000)]
    assert reconcile(cs, ss, P, confirmations=[("A#0", "BANK:1:0")]).rejected[0][2] == "valores diferentes"
    cs = [com("A", T0, PaymentMethod.DEBITO, 4500)]
    ss = [pix("1", T0)]
    assert reconcile(cs, ss, P, confirmations=[("A#0", "BANK:1:0")]).rejected[0][2] == "forma de pagamento incompatível"


def test_confirmation_does_not_override_other_ambiguous_groups():
    cs = [com("A", T0), com("B", T0 + timedelta(minutes=5)),
          com("C", T0 + timedelta(hours=3), amount=8000), com("D", T0 + timedelta(hours=3, minutes=5), amount=8000)]
    ss = [pix("1", T0 + timedelta(minutes=1)), pix("2", T0 + timedelta(minutes=6)),
          pix("3", T0 + timedelta(hours=3, minutes=1), 8000), pix("4", T0 + timedelta(hours=3, minutes=6), 8000)]
    r = reconcile(cs, ss, P, confirmations=[("A#0", "BANK:1:0")])
    assert r.codes() == ["AMBIGUOUS_MATCH"] and set(r.divergences[0].op_refs) == {"C#0", "D#0"}


def test_invariants_hold_after_confirmation():
    cs, ss = ambiguous()
    r = reconcile(cs, ss, P, confirmations=[("A#0", "BANK:1:0")])
    assert check_operational(cs, r.op_states) == [] and check_financial(r.fin_lines) == []
    assert all(s.value == "CONCILIADA" for s in r.op_states.values())


def test_confirmed_card_pair_still_gets_fee_check():
    cs = [com("A", T0, PaymentMethod.DEBITO, 4500), com("B", T0 + timedelta(minutes=2), PaymentMethod.DEBITO, 4500)]

    def acq(sid, at, gross, net):
        return Settlement(source=SettlementSource.ACQUIRER, settlement_id=sid, occurred_at=at,
                          method=PaymentMethod.DEBITO, gross_cents=gross, net_cents=net)

    # a liquidação extra de 10,00 impede o fechamento por agregado e força a camada 3 (ambígua)
    ss = [acq("1", T0, 4500, 4433), acq("2", T0 + timedelta(minutes=2), 4500, 4400),
          acq("3", T0 + timedelta(hours=5), 1000, 985)]
    base = reconcile(cs, ss, P)
    assert "AMBIGUOUS_MATCH" in base.codes() and "FEE_DISCREPANCY" not in base.codes()
    r = reconcile(cs, ss, P, confirmations=[("B#0", "ACQUIRER:2:0")])
    assert "AMBIGUOUS_MATCH" not in r.codes()
    fee = next(d for d in r.divergences if d.code == "FEE_DISCREPANCY")
    assert fee.op_refs == ("B#0",) and dict(fee.numbers)["diferenca_cents"] == 33 and r.matched_pairs == 2


def test_index_refs_covers_every_reference_in_divergences():
    cs = parse_system_report(D / "relatorio_sistema.csv")
    ss = parse_ofx(D / "extrato_pix.ofx") + parse_acquirer_report(D / "relatorio_adquirente.csv")
    r = reconcile(cs, ss, P, parse_drawer(D / "movimentacao_gaveta.json"))
    ops, fins = index_refs(cs, ss)
    for d in r.divergences:
        assert all(x in ops for x in d.op_refs) and all(x in fins for x in d.fin_refs)


def test_planted_dataset_group_is_resolved_by_one_confirmation():
    cs = parse_system_report(D / "relatorio_sistema.csv")
    ss = parse_ofx(D / "extrato_pix.ofx") + parse_acquirer_report(D / "relatorio_adquirente.csv")
    dr = parse_drawer(D / "movimentacao_gaveta.json")
    antes = run_closing(P, cs, ss, dr, strict=False)
    depois = run_closing(P, cs, ss, dr, strict=False, confirmations=[("K02#0", "BANK:E2E-A02:0")])
    assert "AMBIGUOUS_MATCH" in antes.reconciliation.codes() and "AMBIGUOUS_MATCH" not in depois.reconciliation.codes()
    assert depois.invariants.all_ok
    assert depois.split.total_comissoes == antes.split.total_comissoes   # comissão nunca depende do pareamento


def test_ui_confirmation_flow():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "ui" / "app.py"), default_timeout=30).run()
    at.button[1].click().run()                                            # cenário com divergências
    assert not at.exception and any("AMBIGUOUS_MATCH" in w.value for w in at.warning)
    k02 = at.selectbox(key="amb_K02#0")
    k02.select_index(1).run()                                             # 1ª opção real do grupo
    confirmar = next(b for b in at.button if b.label == "Confirmar vínculos")
    confirmar.click().run()
    assert not at.exception
    assert not any("AMBIGUOUS_MATCH" in w.value for w in at.warning)
    assert any("Vínculos confirmados" in e.label for e in at.expander)
    desfazer = next(b for b in at.button if b.label == "Desfazer")
    desfazer.click().run()
    assert any("AMBIGUOUS_MATCH" in w.value for w in at.warning)          # desfazer volta à ambiguidade
