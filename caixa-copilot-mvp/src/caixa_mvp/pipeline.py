"""Orquestração determinística ponta a ponta: parse -> split -> reconcile -> invariantes -> explicações."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .config import load_profile
from .engine.auditor import Explanation, LLMFn, explain
from .engine.cash_drawer import DrawerResult, evaluate_drawer
from .engine.invariants import InvariantReport, run_invariants
from .engine.reconciler import ReconciliationResult, reconcile
from .engine.splitter import SplitResult, split_commissions
from .extractors.deterministic import (parse_acquirer_report, parse_bank_statement, parse_drawer,
                                       parse_operational_report)
from .models import Comanda, DrawerDay, Profile, Settlement

DEMO_DIR = Path(__file__).resolve().parents[2] / "demo_data"
DEMOS = {"Sábado típico (sem divergências relevantes)": "barbearia_sabado",
         "Sábado com divergências plantadas": "barbearia_sabado_divergencias"}


@dataclass(frozen=True)
class ClosingReport:
    profile: Profile
    comandas: tuple[Comanda, ...]
    split: SplitResult
    reconciliation: ReconciliationResult
    drawer: DrawerResult | None
    invariants: InvariantReport
    explanations: tuple[Explanation, ...]


def run_closing(profile: Profile, comandas: list[Comanda], settlements: list[Settlement],
                drawer: DrawerDay | None = None, vales_cents: dict[str, int] | None = None,
                llm: LLMFn | None = None, strict: bool = True,
                confirmations: list[tuple[str, str]] | tuple = ()) -> ClosingReport:
    """strict=True aborta com AccountingInvariantError; strict=False devolve o semáforo para a UI."""
    split = split_commissions(comandas, profile, vales_cents)
    rec = reconcile(comandas, settlements, profile, drawer, confirmations)
    inv = run_invariants(comandas, rec.op_states, rec.fin_lines, split, raise_on_fail=strict)
    return ClosingReport(profile, tuple(comandas), split, rec,
                         evaluate_drawer(drawer, comandas) if drawer else None, inv,
                         tuple(explain(rec.divergences, llm)))


def load_inputs(sistema: Path, ofx: Path | None, adquirente: Path | None, gaveta: Path | None):
    settlements: list[Settlement] = []
    if ofx:
        settlements += parse_bank_statement(ofx)
    if adquirente:
        settlements += parse_acquirer_report(adquirente)
    return (parse_operational_report(sistema), settlements, parse_drawer(gaveta) if gaveta else None)


def load_demo(key: str):
    d = DEMO_DIR / key
    return load_inputs(d / "relatorio_sistema.csv", d / "extrato_pix.ofx",
                       d / "relatorio_adquirente.csv", d / "movimentacao_gaveta.json")


def professionals(comandas: list[Comanda]) -> list[str]:
    return sorted({i.professional_id for c in comandas for i in c.items})
