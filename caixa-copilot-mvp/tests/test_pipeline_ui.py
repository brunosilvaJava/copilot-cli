import csv
import io

import pytest

from caixa_mvp.config import load_profile
from caixa_mvp.engine.invariants import AccountingInvariantError
from caixa_mvp.pipeline import DEMOS, load_demo, professionals, run_closing
from caixa_mvp.statements import statement_csv, statement_markdown

P = load_profile("barbearia")


@pytest.mark.parametrize("key", DEMOS.values())
def test_demos_run_end_to_end_with_green_invariants(key):
    cs, ss, dr = load_demo(key)
    rep = run_closing(P, cs, ss, dr, {"PROF_01": 500})
    assert rep.invariants.all_ok and rep.split.ajuste_arredondamento == 0
    assert professionals(cs) == ["PROF_01", "PROF_02"]


def test_clean_demo_has_no_divergence_and_drawer_ok():
    rep = run_closing(P, *load_demo("barbearia_sabado"))
    assert rep.reconciliation.codes() == [] and rep.drawer.sign == "OK"


def test_planted_demo_surfaces_eight_explanations():
    rep = run_closing(P, *load_demo("barbearia_sabado_divergencias"))
    assert len(rep.explanations) == 8 and rep.drawer.sign == "FALTA"


def test_strict_aborts_on_broken_invariant(monkeypatch):
    import caixa_mvp.pipeline as pl
    real = pl.split_commissions
    def broken(*a, **k):
        r = real(*a, **k)
        return r.__class__(**{**r.__dict__, "total_comissoes": r.total_comissoes + 1})
    monkeypatch.setattr(pl, "split_commissions", broken)
    with pytest.raises(AccountingInvariantError):
        run_closing(P, *load_demo("barbearia_sabado"))
    assert not run_closing(P, *load_demo("barbearia_sabado"), strict=False).invariants.inv3_ok


def test_statements_sum_to_split_totals():
    rep = run_closing(P, *load_demo("barbearia_sabado"), vales_cents={"PROF_02": 1000})
    tot = 0
    for st in rep.split.statements:
        rows = list(csv.reader(io.StringIO(statement_csv(rep.split, st)), delimiter=";"))
        comm = sum(int(r[6].replace(",", "")) for r in rows[1:] if r and len(r) == 7)
        assert comm == st.commission_cents
        tot += comm
        assert "Repasse líquido" in statement_markdown(rep.split, st)
    assert tot == rep.split.total_comissoes


def test_streamlit_app_renders_demo_without_exception():
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    app = Path(__file__).resolve().parents[1] / "ui" / "app.py"
    at = AppTest.from_file(str(app), default_timeout=30).run()
    assert not at.exception and at.info  # convite inicial
    at.button[1].click().run()  # cenário com divergências
    assert not at.exception
    assert [m.value for m in at.metric[:3]] == ["🟢 OK"] * 3
    assert len(at.error) == 3 and len(at.warning) == 5  # 3 severidade Alta, 5 Média
    assert any("AMBIGUOUS_MATCH" in w.value for w in at.warning)


def test_legend_matches_payload_codes_and_stays_local():
    from caixa_mvp.privacy.sanitizer import legend, sanitize_divergences
    rep = run_closing(P, *load_demo("barbearia_sabado_divergencias"))
    divs = rep.reconciliation.divergences
    lg = legend(divs)
    used = {c for p in sanitize_divergences(divs) for c in p["itens"] + p["lancamentos"]}
    assert used == set(lg) and lg["ITEM_001"] == "K04#0"
