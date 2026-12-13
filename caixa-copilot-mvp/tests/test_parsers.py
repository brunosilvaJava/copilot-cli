from pathlib import Path

import pytest
from openpyxl import Workbook

from caixa_mvp.config import load_profile
from caixa_mvp.engine.cash_drawer import evaluate_drawer
from caixa_mvp.extractors.deterministic import (ParseError, parse_acquirer_report, parse_drawer,
                                                parse_money_cents, parse_ofx, parse_system_report,
                                                read_table)
from caixa_mvp.models import ComandaStatus, PaymentMethod

DEMO = Path(__file__).resolve().parents[1] / "demo_data" / "barbearia_sabado"


@pytest.mark.parametrize("raw,cents", [
    ("45,00", 4500), ("R$ 1.234,56", 123456), ("45.00", 4500), ("-3,5", -350),
    ("(12,00)", -1200), ("0,05", 5), ("1.234.567", 123456700), (45, 4500), ("0,1", 10),
])
def test_money(raw, cents):
    assert parse_money_cents(raw) == cents


@pytest.mark.parametrize("raw", ["", "abc", "1,234"])
def test_money_invalid(raw):
    with pytest.raises(ParseError):
        parse_money_cents(raw)


def test_money_no_float_drift():
    with pytest.raises(ParseError):  # float com ruído binário é rejeitado, não arredondado em silêncio
        parse_money_cents(0.1 + 0.2)
    assert parse_money_cents(50.1) == 5010
    assert parse_money_cents("0,29") == 29


def test_system_report():
    cs = parse_system_report(DEMO / "relatorio_sistema.csv")
    assert [c.comanda_id for c in cs] == ["C001", "C002", "C003", "C004", "C005", "C006"]
    c3 = cs[2]
    assert c3.total_cents == 10050 and len(c3.payments) == 2
    assert sum(p.amount_cents for p in c3.payments) == c3.total_cents
    assert cs[3].total_cents == 123456
    assert cs[4].status is ComandaStatus.CANCELLED


def test_acquirer_and_ofx():
    acq = parse_acquirer_report(DEMO / "relatorio_adquirente.csv")
    assert [(s.settlement_id, s.gross_cents, s.net_cents) for s in acq] == [
        ("884401", 5000, 4826), ("884402", 123456, 121617)]
    assert acq[0].method is PaymentMethod.CREDITO_AVISTA
    bank = parse_ofx(DEMO / "extrato_pix.ofx")
    assert len(bank) == 2 and all(b.gross_cents == 4500 for b in bank)
    assert bank[0].occurred_at.hour == 9 and bank[0].occurred_at.minute == 11


def test_ofx_xml_2x(tmp_path):
    f = tmp_path / "x.ofx"
    f.write_text("<OFX><STMTTRN><DTPOSTED>20261213</DTPOSTED><TRNAMT>-1.234,56</TRNAMT>"
                 "<FITID>A1</FITID></STMTTRN></OFX>", encoding="utf-8")
    (t,) = parse_ofx(f)
    assert t.gross_cents == -123456


def test_latin1_and_comma_delimiter(tmp_path):
    f = tmp_path / "a.csv"
    f.write_bytes("nsu,data_hora,modalidade,valor_bruto,valor_liquido\n"
                  "1,13/12/2026 10:00,DEBITO,\"10,00\",\"9,85\"\n".encode("latin-1"))
    assert parse_acquirer_report(f)[0].net_cents == 985
    g = tmp_path / "b.csv"
    g.write_bytes("a;b\nção;1\n".encode("cp1252"))
    assert read_table(g)[0]["a"] == "ção"


def test_excel(tmp_path):
    wb = Workbook(); ws = wb.active
    ws.append(["nsu", "data_hora", "modalidade", "valor_bruto", "valor_liquido"])
    ws.append([7, "13/12/2026 10:00", "CREDITO_AVISTA", 50.1, "48,26"])
    f = tmp_path / "a.xlsx"; wb.save(f)
    (s,) = parse_acquirer_report(f)
    assert (s.gross_cents, s.net_cents) == (5010, 4826)


def test_missing_column_reports_line(tmp_path):
    f = tmp_path / "a.csv"
    f.write_text("nsu;data_hora\n1;13/12/2026\n", encoding="utf-8")
    with pytest.raises(ParseError, match="linha 2"):
        parse_acquirer_report(f)


def test_drawer_balances():
    day = parse_drawer(DEMO / "movimentacao_gaveta.json")
    r = evaluate_drawer(day, parse_system_report(DEMO / "relatorio_sistema.csv"))
    # 100,00 + (50,50 + 40,00; cancelada C005 fora) + 50,00 - 60,00
    assert r.entradas_especie_cents == 9050
    assert r.saldo_esperado_cents == 18050 and r.diferenca_cents == 0
    assert r.mismatch_code is None and r.sign == "OK"


def test_drawer_mismatch_sign():
    day = parse_drawer(DEMO / "movimentacao_gaveta.json").model_copy(update={"contagem_fisica_cents": 17000})
    r = evaluate_drawer(day, parse_system_report(DEMO / "relatorio_sistema.csv"))
    assert r.diferenca_cents == -1050 and r.sign == "FALTA"
    assert r.mismatch_code == "EXPECTED_CASH_MISMATCH"


@pytest.mark.parametrize("name", ["barbearia", "varejo_simples"])
def test_profiles_load(name):
    p = load_profile(name)
    assert p.rates_for("QUALQUER").GORJETA == 10000
