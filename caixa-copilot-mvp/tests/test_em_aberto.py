"""Os arquivos fictícios das decisões em aberto devem ser coerentes com o sábado simulado."""
import csv
from pathlib import Path

import pytest

from caixa_mvp.extractors.deterministic import parse_money_cents, parse_ofx, parse_system_report, read_table
from caixa_mvp.models import ComandaStatus, PaymentMethod
from caixa_mvp.simulacao import DESPESA_CENTS, MAIN, build_all


@pytest.fixture(scope="module")
def d(tmp_path_factory):
    b = tmp_path_factory.mktemp("sim")
    build_all(b)
    return b / MAIN, b / MAIN / "em_aberto"


def _rows(path, enc="utf-8"):
    with path.open(encoding=enc, newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def test_caixa_has_expense_and_balance_adds_up(d):
    base, o = d
    r = {x["tipo"]: parse_money_cents(x["valor"]) for x in _rows(o / "appbarber_relatorio_caixa.csv")}
    assert r["DESPESA"] == DESPESA_CENTS
    assert r["SALDO_FINAL_SISTEMA"] == (r["SALDO_INICIAL"] + r["SUPRIMENTO"] + r["ENTRADA"]
                                        - r["SANGRIA"] - r["DESPESA"])


def test_bank_csv_credits_equal_ofx_and_debits_are_not_sales(d):
    base, o = d
    ofx = sum(s.gross_cents for s in parse_ofx(base / "extrato_pix.ofx"))
    for nome in ("extrato_banco_com_hora.csv", "extrato_banco_sem_hora.csv"):
        rows = _rows(o / nome, "cp1252")
        assert sum(parse_money_cents(r["Valor"]) for r in rows if r["D/C"] == "C") == ofx
        assert sum(1 for r in rows if r["D/C"] == "D") == 2
    assert "Hora" not in "".join(_rows(o / "extrato_banco_sem_hora.csv", "cp1252")[0].keys())
    assert ":" in _rows(o / "extrato_banco_com_hora.csv", "cp1252")[0]["Data/Hora"]


def test_atendimentos_total_matches_system_and_xlsx_equals_csv(d):
    base, o = d
    sistema = parse_system_report(base / "relatorio_sistema.csv")
    total = sum(c.total_cents for c in sistema)
    rows = _rows(o / "appbarber_atendimentos.csv")
    assert sum(parse_money_cents(r["valor_item"]) for r in rows) == total
    paid = sum(parse_money_cents(r["valor_pago_1"] or "0,00") + parse_money_cents(r["valor_pago_2"] or "0,00")
               for r in rows)
    assert paid == total
    assert {r["situacao"] for r in rows} == {"FINALIZADO", "CANCELADO"}
    xl = read_table(o / "appbarber_atendimentos.xlsx")
    assert [str(x["comanda"]) for x in xl] == [r["comanda"] for r in rows]


def test_commission_report_differs_from_contract_only_through_card_fee(d):
    base, o = d
    rows = {r["profissional"]: r for r in _rows(o / "appbarber_relatorio_comissoes.csv")}
    from caixa_mvp.simulacao import gate2
    contrato = gate2(base)["eng"]
    for p, r in rows.items():
        comissao_sistema = parse_money_cents(r["comissao_calculada"])
        assert comissao_sistema >= contrato[p]  # sobre o bruto nunca paga menos do que descontando a taxa antes
    assert any(parse_money_cents(r["comissao_calculada"]) > contrato[p] for p, r in rows.items())
