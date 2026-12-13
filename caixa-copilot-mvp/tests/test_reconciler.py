import random
from datetime import datetime, timedelta
from pathlib import Path

from caixa_mvp.config import load_profile
from caixa_mvp.engine.invariants import check_financial, check_operational
from caixa_mvp.engine.reconciler import SEVERITY, reconcile
from caixa_mvp.extractors.deterministic import (parse_acquirer_report, parse_drawer, parse_ofx,
                                                parse_system_report)
from caixa_mvp.models import (Category, Comanda, ComandaStatus, LineItem, Payment, PaymentMethod,
                              Settlement, SettlementSource)

D = Path(__file__).resolve().parents[1] / "demo_data"
P = load_profile("barbearia")
T0 = datetime(2026, 12, 13, 10, 0)


def planted():
    d = D / "barbearia_sabado_divergencias"
    return reconcile(parse_system_report(d / "relatorio_sistema.csv"),
                     parse_ofx(d / "extrato_pix.ofx") + parse_acquirer_report(d / "relatorio_adquirente.csv"),
                     P, parse_drawer(d / "movimentacao_gaveta.json")), parse_system_report(d / "relatorio_sistema.csv")


def test_all_eight_codes_planted_and_classified():
    r, _ = planted()
    assert sorted(r.codes()) == sorted(SEVERITY)  # exatamente 1 de cada, nada a mais
    by = {d.code: d for d in r.divergences}
    assert by["MISSING_SETTLEMENT"].op_refs == ("K04#0",)
    assert by["UNMATCHED_SETTLEMENT"].amount_cents == 3300
    assert by["AMBIGUOUS_MATCH"].op_refs == ("K02#0", "K03#0") and len(by["AMBIGUOUS_MATCH"].fin_refs) == 2
    assert by["PAYMENT_METHOD_SWAP"].methods == ("DEBITO", "CREDITO_AVISTA")
    assert dict(by["FEE_DISCREPANCY"].numbers) == {"fee_esperada_cents": 74, "fee_real_cents": 200, "diferenca_cents": 126}  # 5000*149bps=74,5 -> half-even 74
    assert by["DUPLICATE_SETTLEMENT"].fin_refs == ("ACQUIRER:900003:1",)
    assert by["CANCELLED_SALE"].op_refs == ("K08#0",)
    assert dict(by["EXPECTED_CASH_MISMATCH"].numbers)["diferenca_cents"] == -500


def test_planted_states_satisfy_invariants_1_and_2():
    r, cs = planted()
    assert check_operational(cs, r.op_states) == [] and check_financial(r.fin_lines) == []
    assert r.op_states["K01"].value == "CONCILIADA" and r.op_states["K04"].value == "PENDENTE_OU_DIVERGENTE"
    assert r.op_states["K08"].value == "CANCELADA"


def com(cid, at, method, amount, nsu=None, status=ComandaStatus.PAID):
    return Comanda(comanda_id=cid, opened_at=at, status=status,
                   items=(LineItem(item_id=cid + "-1", professional_id="PROF_01", category=Category.SERVICO,
                                   gross_cents=amount),),
                   payments=(Payment(method=method, amount_cents=amount, nsu=nsu),))


def st(sid, at, gross, net=None, method=PaymentMethod.PIX, src=SettlementSource.BANK):
    return Settlement(source=src, settlement_id=sid, occurred_at=at, method=method, gross_cents=gross,
                      net_cents=gross if net is None else net)


def test_same_value_pix_never_guessed():
    cs = [com("A", T0, PaymentMethod.PIX, 4500), com("B", T0 + timedelta(minutes=5), PaymentMethod.PIX, 4500)]
    ss = [st("1", T0 + timedelta(minutes=1), 4500), st("2", T0 + timedelta(minutes=6), 4500)]
    r = reconcile(cs, ss, P)
    assert r.codes() == ["AMBIGUOUS_MATCH"] and r.matched_pairs == 0
    assert all(s.value == "PENDENTE_OU_DIVERGENTE" for s in r.op_states.values())


def test_far_apart_same_value_is_matched_not_ambiguous():
    cs = [com("A", T0, PaymentMethod.PIX, 4500), com("B", T0 + timedelta(hours=2), PaymentMethod.PIX, 4500)]
    ss = [st("1", T0 + timedelta(minutes=1), 4500), st("2", T0 + timedelta(hours=2, minutes=1), 4500)]
    r = reconcile(cs, ss, P)
    assert r.codes() == [] and r.matched_pairs == 2


def test_standalone_machine_aggregate_reconciles_without_false_alarm():
    # 3 débitos sem NSU; a adquirente tem 3 liquidações com horários bem diferentes (não casam por janela)
    cs = [com(f"D{i}", T0 + timedelta(hours=i), PaymentMethod.DEBITO, 4500) for i in range(3)]
    ss = [st(f"N{i}", T0 + timedelta(hours=9, minutes=i), 4500, 4433, PaymentMethod.DEBITO,
             SettlementSource.ACQUIRER) for i in range(3)]
    r = reconcile(cs, ss, P)
    assert r.codes() == [] and r.reconciled_blocks == 1


def test_aggregate_off_by_more_than_tolerance_descends_to_items():
    cs = [com("D1", T0, PaymentMethod.DEBITO, 4500), com("D2", T0 + timedelta(hours=1), PaymentMethod.DEBITO, 3000)]
    ss = [st("N1", T0, 4500, 4433, PaymentMethod.DEBITO, SettlementSource.ACQUIRER)]
    r = reconcile(cs, ss, P)
    assert r.codes() == ["MISSING_SETTLEMENT"] and r.matched_pairs == 1


def test_settlement_consumed_once_and_negative_bank_entries_ignored():
    cs = [com("A", T0, PaymentMethod.PIX, 4500), com("B", T0, PaymentMethod.PIX, 4500)]
    ss = [st("1", T0, 4500), st("2", T0, -2000)]
    r = reconcile(cs, ss, P)
    # 2 vendas iguais disputando 1 liquidação: nunca vira 2 pareamentos; o débito bancário é ignorado
    assert r.codes() == ["AMBIGUOUS_MATCH"] and r.matched_pairs == 0


def test_deterministic_order_independent_of_input_order():
    r1, cs = planted()
    d = D / "barbearia_sabado_divergencias"
    ss = parse_ofx(d / "extrato_pix.ofx") + parse_acquirer_report(d / "relatorio_adquirente.csv")
    r2 = reconcile(list(reversed(cs)), list(reversed(ss)), P, parse_drawer(d / "movimentacao_gaveta.json"))
    assert r1.codes() == r2.codes()


def test_random_scenarios_always_one_state_per_line():
    for seed in range(150):
        rng = random.Random(seed)
        cs = [com(f"C{i}", T0 + timedelta(minutes=rng.randint(0, 240)),
                  rng.choice([PaymentMethod.PIX, PaymentMethod.DEBITO, PaymentMethod.CREDITO_AVISTA,
                              PaymentMethod.DINHEIRO]), rng.choice([4500, 4500, 3000, 8000]),
                  status=rng.choice([ComandaStatus.PAID] * 5 + [ComandaStatus.CANCELLED]))
              for i in range(rng.randint(0, 10))]
        ss = [st(f"S{i}", T0 + timedelta(minutes=rng.randint(0, 240)), rng.choice([4500, 3000, 8000, 1234]),
                 method=(m := rng.choice([PaymentMethod.PIX, PaymentMethod.DEBITO, PaymentMethod.CREDITO_AVISTA])),
                 src=SettlementSource.BANK if m is PaymentMethod.PIX else SettlementSource.ACQUIRER)
              for i in range(rng.randint(0, 10))]
        r = reconcile(cs, ss, P)
        assert check_operational(cs, r.op_states) == [], seed
        assert check_financial(r.fin_lines) == [], seed


def _fee_case(extra_fee_cents):
    cs = [com("A", T0, PaymentMethod.DEBITO, 4500, nsu="N1")]
    # taxa esperada: 4500 * 149 bps = 67,05 -> 67
    ss = [st("N1", T0, 4500, 4500 - 67 - extra_fee_cents, PaymentMethod.DEBITO, SettlementSource.ACQUIRER)]
    return reconcile(cs, ss, P).codes()


def test_fee_discrepancy_tolerance_is_five_cents_per_settlement():
    assert P.fee_tolerance_cents == 5 and P.amount_tolerance_cents == 1
    assert _fee_case(0) == [] and _fee_case(5) == []      # até 5 centavos: aceito
    assert _fee_case(6) == ["FEE_DISCREPANCY"]            # acima: divergência
