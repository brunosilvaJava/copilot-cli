import pytest

from caixa_mvp.engine.reconciler import reconcile
from caixa_mvp.extractors.deterministic import (ParseError, parse_acquirer_report, parse_appointments_wide,
                                                parse_bank_statement, parse_drawer, parse_operational_report,
                                                parse_system_report)
from caixa_mvp.models import ComandaStatus, PaymentMethod
from caixa_mvp.pipeline import run_closing
from caixa_mvp.simulacao import MAIN, build_all, load_contrato


@pytest.fixture(scope="module")
def d(tmp_path_factory):
    b = tmp_path_factory.mktemp("sim")
    build_all(b)
    return b / MAIN


def test_wide_csv_and_xlsx_equal_long_format(d):
    longo = parse_system_report(d / "relatorio_sistema.csv")
    assert parse_appointments_wide(d / "em_aberto" / "appbarber_atendimentos.csv") == longo
    assert parse_appointments_wide(d / "em_aberto" / "appbarber_atendimentos.xlsx") == longo


def test_auto_detection(d):
    longo = parse_operational_report(d / "relatorio_sistema.csv")
    assert parse_operational_report(d / "em_aberto" / "appbarber_atendimentos.csv") == longo


def test_full_closing_is_identical_with_either_format(d):
    prof = load_contrato()
    bank = parse_bank_statement(d / "extrato_pix.ofx") + parse_acquirer_report(d / "relatorio_adquirente.csv")
    dr = parse_drawer(d / "movimentacao_gaveta.json")
    a = run_closing(prof, parse_system_report(d / "relatorio_sistema.csv"), bank, dr, strict=False)
    b = run_closing(prof, parse_appointments_wide(d / "em_aberto" / "appbarber_atendimentos.csv"), bank, dr,
                    strict=False)
    assert a.split.total_comissoes == b.split.total_comissoes and a.invariants.all_ok and b.invariants.all_ok
    assert a.reconciliation.codes() == b.reconciliation.codes()


def w(tmp_path, text, enc="utf-8"):
    f = tmp_path / "a.csv"
    f.write_bytes(text.encode(enc))
    return f


HEAD = ("Comanda;Data/Hora;Profissional;Item;Categoria;Valor Item;Forma Pagamento 1;Valor Pago 1;"
        "Forma Pagamento 2;Valor Pago 2;Forma Pagamento 3;Valor Pago 3;NSU;Situação\n")


def test_accents_synonyms_blank_fill_down_and_three_payments(tmp_path):
    f = w(tmp_path, HEAD +
          "A1;13/12/2026 10:00;PROF_01;Corte;Serviço;45,00;Crédito à vista;20,00;Pix;15,00;Dinheiro;10,00;7001;Finalizado\n"
          ";;PROF_01;Barba;Serviço;30,00;;;;;;;;Finalizado\n"
          "A2;13/12/2026 11:00;PROF_02;Pomada;PRODUTO;35,50;Débito;35,50;;;;;7002;Cancelado\n", "cp1252")
    a1, a2 = parse_appointments_wide(f)
    assert [i.gross_cents for i in a1.items] == [4500, 3000] and a1.total_cents == 7500
    assert [(p.method, p.amount_cents, p.nsu) for p in a1.payments] == [
        (PaymentMethod.CREDITO_AVISTA, 2000, "7001"), (PaymentMethod.PIX, 1500, None),
        (PaymentMethod.DINHEIRO, 1000, None)]
    assert a2.status is ComandaStatus.CANCELLED and a2.payments[0].method is PaymentMethod.DEBITO
    assert [i.item_id for i in a1.items] == ["A1-1", "A1-2"]


def test_errors_point_to_the_line(tmp_path):
    with pytest.raises(ParseError, match="linha 2.*desconhecida"):
        parse_appointments_wide(w(tmp_path, HEAD + "A1;13/12/2026 10:00;P;x;Serviço;45,00;Boleto;45,00;;;;;;;Finalizado\n"))
    with pytest.raises(ParseError, match="linha 2"):
        parse_appointments_wide(w(tmp_path, HEAD + ";;P;x;Serviço;45,00;Pix;45,00;;;;;;;Finalizado\n"))
    with pytest.raises(ParseError, match="linha 2"):
        parse_appointments_wide(w(tmp_path, HEAD + "A1;13/12/2026 10:00;P;x;Brinde;45,00;Pix;45,00;;;;;;;Finalizado\n"))


def test_payment_mismatch_is_left_to_the_splitter(tmp_path):
    from caixa_mvp.engine.splitter import SplitError, split_commissions
    f = w(tmp_path, HEAD + "A1;13/12/2026 10:00;PROF_01;x;Serviço;45,00;Pix;40,00;;;;;;;Finalizado\n")
    (c,) = parse_appointments_wide(f)
    with pytest.raises(SplitError):
        split_commissions([c], load_contrato())
