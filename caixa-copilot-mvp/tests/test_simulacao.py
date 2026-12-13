import pytest

from caixa_mvp.simulacao import MAIN, PILOT_DATES, PLANTED, build_all, gate1, gate2


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    b = tmp_path_factory.mktemp("sim")
    build_all(b)
    return b


def test_gate1_every_file_parses(base):
    res = gate1(base / MAIN)
    assert all(r["ok"] for r in res), res


def test_gate2_invariants_and_independent_recalc(base):
    g = gate2(base / MAIN)
    assert g["invariantes"], g["falhas"]
    assert g["oraculo_igual"]


def test_all_planted_divergences_detected(base):
    assert PLANTED <= set(gate2(base / MAIN)["codigos"])


def test_muse_difference_is_reported_as_finding(base):
    assert gate2(base / MAIN)["muse_diff"] == {"PROF_03": 1200}


@pytest.mark.parametrize("d", PILOT_DATES)
def test_pilot_weeks_keep_invariants_and_recalc(base, d):
    g = gate2(base / d)
    assert g["invariantes"], g["falhas"]
    assert g["oraculo_igual"]
