import pytest

from caixa_mvp.engine.reconciler import reconcile
from caixa_mvp.extractors.deterministic import (ParseError, parse_acquirer_report, parse_bank_csv,
                                                parse_bank_statement, parse_drawer, parse_ofx,
                                                parse_system_report)
from caixa_mvp.simulacao import MAIN, build_all, load_contrato


@pytest.fixture(scope="module")
def d(tmp_path_factory):
    b = tmp_path_factory.mktemp("sim")
    build_all(b)
    return b / MAIN


def test_csv_with_time_matches_ofx(d):
    csv_rows = parse_bank_csv(d / "em_aberto" / "extrato_banco_com_hora.csv")
    ofx = parse_ofx(d / "extrato_pix.ofx")
    credits = sorted((s.settlement_id, s.occurred_at, s.gross_cents) for s in csv_rows if s.gross_cents > 0)
    assert credits == sorted((s.settlement_id, s.occurred_at, s.gross_cents) for s in ofx)
    assert all(s.has_time for s in csv_rows)
    debits = [s for s in csv_rows if s.gross_cents < 0]
    assert sorted(s.gross_cents for s in debits) == [-8000, -250]
    assert all(s.raw_memo for s in csv_rows)


def test_csv_without_time_flags_has_time_false(d):
    rows = parse_bank_csv(d / "em_aberto" / "extrato_banco_sem_hora.csv")
    assert rows and not any(s.has_time for s in rows)
    assert all(s.occurred_at.hour == 0 for s in rows)


def _closing(d, bank):
    cs = parse_system_report(d / "relatorio_sistema.csv")
    ss = bank + parse_acquirer_report(d / "relatorio_adquirente.csv")
    return reconcile(cs, ss, load_contrato(), parse_drawer(d / "movimentacao_gaveta.json"))


def test_reconciliation_with_csv_equals_ofx(d):
    a = _closing(d, parse_ofx(d / "extrato_pix.ofx"))
    b = _closing(d, parse_bank_csv(d / "em_aberto" / "extrato_banco_com_hora.csv"))
    assert a.codes() == b.codes() and a.matched_pairs == b.matched_pairs


def test_without_time_degrades_to_same_day_and_never_guesses(d):
    """Sem hora, Pix de mesmo valor no dia não podem ser separados: o motor não chuta."""
    with_time = _closing(d, parse_bank_csv(d / "em_aberto" / "extrato_banco_com_hora.csv"))
    no_time = _closing(d, parse_bank_csv(d / "em_aberto" / "extrato_banco_sem_hora.csv"))
    assert "AMBIGUOUS_MATCH" not in with_time.codes()
    assert "AMBIGUOUS_MATCH" in no_time.codes()
    assert no_time.matched_pairs < with_time.matched_pairs


def test_dispatch_by_extension(d):
    assert parse_bank_statement(d / "extrato_pix.ofx")[0].raw_memo.startswith("PIX RECEBIDO")
    assert parse_bank_statement(d / "em_aberto" / "extrato_banco_com_hora.csv")[0].has_time


def write(tmp_path, text, enc="utf-8"):
    f = tmp_path / "x.csv"
    f.write_bytes(text.encode(enc))
    return f


def test_preamble_lines_signed_values_and_suffixes(tmp_path):
    f = write(tmp_path, "Banco Fictício;Agência 0001;Conta 123\nPeríodo: 12/12/2026\n\n"
                        "Data;Descrição;Valor\n12/12/2026;PIX RECEBIDO FULANO;\"R$ 1.234,56\"\n"
                        "12/12/2026;TARIFA;-2,50\n12/12/2026;PIX ENVIADO;80,00 D\n12/12/2026;PIX RECEBIDO;45,00 C\n"
                        "12/12/2026;SALDO DO DIA;\n", "cp1252")
    rows = parse_bank_csv(f)
    assert [s.gross_cents for s in rows] == [123456, -250, -8000, 4500]  # linha de saldo sem valor é ignorada
    assert rows[0].settlement_id.startswith("CSV-") and not rows[0].has_time


def test_separate_time_column_and_comma_delimiter(tmp_path):
    f = write(tmp_path, 'Data,Hora,Histórico,Valor,D/C\n12/12/2026,09:03,"PIX, RECEBIDO","45,00",C\n', "cp1252")
    (s,) = parse_bank_csv(f)
    assert s.has_time and (s.occurred_at.hour, s.occurred_at.minute) == (9, 3) and s.gross_cents == 4500


def test_errors_are_explicit(tmp_path):
    with pytest.raises(ParseError, match="cabeçalho"):
        parse_bank_csv(write(tmp_path, "a;b\n1;2\n"))
    with pytest.raises(ParseError, match="linha 1"):
        parse_bank_csv(write(tmp_path, "Data;Histórico;Valor\nontem;PIX;45,00\n"))
