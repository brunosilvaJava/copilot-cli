import json
from datetime import datetime

import pytest

from caixa_mvp.engine.cash_drawer import evaluate_drawer
from caixa_mvp.extractors.deterministic import ParseError, parse_cash_report, parse_drawer, parse_system_report
from caixa_mvp.models import (CashMovement, CashMovementKind, Category, Comanda, DrawerDay, LineItem, Payment,
                              PaymentMethod)
from caixa_mvp.simulacao import DESPESA_CENTS, MAIN, build_all, gate2

T = datetime(2026, 12, 12, 10, 0)


def venda_dinheiro(v):
    return Comanda(comanda_id="C", opened_at=T,
                   items=(LineItem(item_id="C-1", professional_id="P", category=Category.SERVICO, gross_cents=v),),
                   payments=(Payment(method=PaymentMethod.DINHEIRO, amount_cents=v),))


def day(contagem, *movs):
    return DrawerDay(troco_inicial_cents=10000, contagem_fisica_cents=contagem,
                     movements=tuple(CashMovement(kind=k, amount_cents=v) for k, v in movs))


def test_expense_reduces_expected_balance():
    r = evaluate_drawer(day(11500, (CashMovementKind.DESPESA, 3500)), [venda_dinheiro(5000)])
    assert (r.despesas_cents, r.saldo_esperado_cents, r.diferenca_cents) == (3500, 11500, 0)
    assert r.mismatch_code is None


def test_unrecorded_expense_shows_up_as_shortage_equal_to_it():
    # a despesa saiu da gaveta mas ninguém anotou: faltam exatamente R$ 35,00
    r = evaluate_drawer(day(11500), [venda_dinheiro(5000)])
    assert r.diferenca_cents == -3500 and r.sign == "FALTA" and r.mismatch_code == "EXPECTED_CASH_MISMATCH"


def test_expense_is_not_the_same_as_sangria_in_totals():
    r = evaluate_drawer(day(10000, (CashMovementKind.DESPESA, 1000), (CashMovementKind.SANGRIA, 2000)),
                        [venda_dinheiro(3000)])
    assert r.saldo_esperado_cents == 10000 and r.despesas_cents == 1000


def test_json_accepts_despesa_and_aliases(tmp_path):
    f = tmp_path / "g.json"
    f.write_text(json.dumps({"troco_inicial": "100,00", "contagem_fisica": "90,00", "movimentos": [
        {"tipo": "despesa", "valor": "20,00"}, {"tipo": "Suprimento", "valor": "10,00"},
        {"tipo": "Retirada", "valor": "5,00"}]}), encoding="utf-8")
    kinds = [m.kind for m in parse_drawer(f).movements]
    assert kinds == [CashMovementKind.DESPESA, CashMovementKind.REFORCO, CashMovementKind.SANGRIA]


def test_unknown_movement_type_is_an_explicit_error(tmp_path):
    f = tmp_path / "g.json"
    f.write_text(json.dumps({"troco_inicial": "1,00", "contagem_fisica": "1,00",
                             "movimentos": [{"tipo": "BRINDE", "valor": "1,00"}]}), encoding="utf-8")
    with pytest.raises(ParseError, match="BRINDE"):
        parse_drawer(f)


@pytest.fixture(scope="module")
def d(tmp_path_factory):
    b = tmp_path_factory.mktemp("sim")
    build_all(b)
    return b / MAIN


def test_cash_report_parsed_and_matches_engine_balance(d):
    day_ = parse_drawer(d / "movimentacao_gaveta.json")
    rep = parse_cash_report(d / "em_aberto" / "appbarber_relatorio_caixa.csv", day_.contagem_fisica_cents)
    kinds = sorted(m.kind.value for m in rep.movements)
    assert kinds == ["DESPESA", "REFORCO", "SANGRIA"]
    assert next(m for m in rep.movements if m.kind is CashMovementKind.DESPESA).amount_cents == DESPESA_CENTS
    r = evaluate_drawer(rep, parse_system_report(d / "relatorio_sistema.csv"))
    assert r.diferenca_vs_sistema_cents == 0          # motor e AppBarber concordam no saldo esperado
    assert r.diferenca_cents == -2000                  # a falta plantada de R$ 20,00 continua aparecendo


def test_json_gaveta_for_planted_day_includes_the_expense(d):
    day_ = parse_drawer(d / "movimentacao_gaveta.json")
    assert any(m.kind is CashMovementKind.DESPESA for m in day_.movements)


def test_full_closing_still_reports_only_the_planted_cash_shortage(d):
    g = gate2(d)
    assert g["invariantes"] and "EXPECTED_CASH_MISMATCH" in g["codigos"]


def test_system_balance_difference_flags_expense_missing_on_one_side(d):
    day_ = parse_drawer(d / "movimentacao_gaveta.json")
    sem_despesa = day_.model_copy(update={"movements": tuple(
        m for m in day_.movements if m.kind is not CashMovementKind.DESPESA),
        "saldo_final_sistema_cents": evaluate_drawer(day_, parse_system_report(d / "relatorio_sistema.csv"))
        .saldo_esperado_cents})
    r = evaluate_drawer(sem_despesa, parse_system_report(d / "relatorio_sistema.csv"))
    assert r.diferenca_vs_sistema_cents == DESPESA_CENTS  # motor espera mais caixa porque a despesa não foi lançada
