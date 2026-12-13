import json
from datetime import datetime
from pathlib import Path

import pytest

from caixa_mvp.config import load_profile
from caixa_mvp.engine.auditor import brl, explain, openai_compatible
from caixa_mvp.engine.reconciler import Divergence, reconcile
from caixa_mvp.extractors.deterministic import (parse_acquirer_report, parse_drawer, parse_ofx,
                                                parse_system_report)
from caixa_mvp.privacy.sanitizer import SanitizationError, assert_no_pii, sanitize_divergences

D = Path(__file__).resolve().parents[1] / "demo_data" / "barbearia_sabado_divergencias"
NAMES = ["CARLOS", "PEREIRA", "ANA LIMA", "PEDRO", "ROCHA", "FULANO", "111.222.333-44", "E2E-A0", "900001", "K02"]


@pytest.fixture(scope="module")
def divs():
    ss = parse_ofx(D / "extrato_pix.ofx") + parse_acquirer_report(D / "relatorio_adquirente.csv")
    assert any(s.raw_memo and "CARLOS" in s.raw_memo for s in ss)  # o PII está mesmo nos dados de entrada
    return reconcile(parse_system_report(D / "relatorio_sistema.csv"), ss, load_profile("barbearia"),
                     parse_drawer(D / "movimentacao_gaveta.json")).divergences


def test_payload_has_zero_pii(divs):
    text = json.dumps(sanitize_divergences(divs, NAMES), ensure_ascii=False)
    for n in NAMES:
        assert n.lower() not in text.lower()
    assert "ITEM_001" in text and "LANC_001" in text


def test_payload_is_whitelist_only(divs):
    keys = {"codigo", "severidade", "itens", "lancamentos", "metodos", "valor_cents", "hora_aprox", "numeros"}
    for p in sanitize_divergences(divs):
        assert set(p) == keys and (p["hora_aprox"] is None or len(p["hora_aprox"]) == 3)


@pytest.mark.parametrize("bad", ["CPF 111.222.333-44", "a@b.com", "(11) 91234-5678", "chave 123456789012",
                                 "3f2b8c1e-1111-4222-8333-444455556666"])
def test_detector_catches_pii(bad):
    with pytest.raises(SanitizationError):
        assert_no_pii(bad)


def test_forbidden_term_blocks():
    with pytest.raises(SanitizationError):
        assert_no_pii("fala do Carlos", ["carlos"])


def test_poisoned_divergence_is_blocked():
    d = Divergence("MISSING_SETTLEMENT", ("C1#0",), (), 100, datetime(2026, 12, 13, 10), ("PIX",),
                   (("cpf", 11122233344),))
    with pytest.raises(SanitizationError):
        sanitize_divergences([d])


def test_llm_payload_never_contains_pii(divs):
    seen = []
    explain(divs, lambda s, u: seen.append(s + u) or "", NAMES)
    assert seen and all(n.lower() not in " ".join(seen).lower() for n in NAMES)


def test_templates_cover_all_codes_without_llm(divs):
    ex = explain(divs)
    assert len(ex) == 8 and all(e.origem == "template" and e.texto for e in ex)


def test_llm_text_used_only_if_numbers_are_known(divs):
    good = explain(divs[:1], lambda s, u: "Venda de R$ 80,00 sem liquidação.")
    assert good[0].origem == "llm"
    bad = explain(divs[:1], lambda s, u: "Faltam R$ 99,99.")
    assert bad[0].origem == "template"


def test_llm_failure_falls_back(divs):
    def boom(s, u):
        raise TimeoutError
    assert all(e.origem == "template" for e in explain(divs, boom))


def test_disabled_and_misconfigured_modes_have_no_client():
    assert openai_compatible("disabled") is None
    assert openai_compatible("groq", api_key="", model="") is None


def test_brl():
    assert brl(123456) == "R$ 1.234,56" and brl(5) == "R$ 0,05" and brl(-500) == "-R$ 5,00"
