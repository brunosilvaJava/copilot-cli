"""Extrato individual por profissional (Markdown/CSV). Só dados do fechamento; sem PII de clientes."""
from __future__ import annotations

import csv
import io

from .engine.auditor import brl
from .engine.splitter import ProfessionalStatement, SplitResult


def _num(cents: int) -> str:  # 1234,56 (sem milhar) para CSV
    sign = "-" if cents < 0 else ""
    r, c = divmod(abs(cents), 100)
    return f"{sign}{r},{c:02d}"


def _lines(split: SplitResult, prof: str):
    return [i for i in split.items if i.professional_id == prof]


def statement_csv(split: SplitResult, st: ProfessionalStatement) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    w.writerow(["comanda", "item", "categoria", "valor", "taxa_mdr", "base", "comissao"])
    for i in _lines(split, st.professional_id):
        w.writerow([i.comanda_id, i.item_id, i.category.value, _num(i.gross_cents), _num(i.mdr_cents),
                    _num(i.base_cents), _num(i.commission_cents)])
    w.writerow([])
    w.writerow(["TOTAL_COMISSOES", _num(st.commission_cents)])
    w.writerow(["VALES", _num(-st.vales_cents)])
    w.writerow(["REPASSE_LIQUIDO", _num(st.repasse_liquido_cents)])
    return buf.getvalue()


def statement_markdown(split: SplitResult, st: ProfessionalStatement, date_label: str = "") -> str:
    out = [f"# Extrato — {st.professional_id}" + (f" — {date_label}" if date_label else ""), "",
           "| Comanda | Item | Categoria | Valor | Taxa MDR | Base | Comissão |",
           "| :-- | :-- | :-- | --: | --: | --: | --: |"]
    for i in _lines(split, st.professional_id):
        out.append(f"| {i.comanda_id} | {i.item_id} | {i.category.value} | {brl(i.gross_cents)} | "
                   f"{brl(i.mdr_cents)} | {brl(i.base_cents)} | {brl(i.commission_cents)} |")
    out += ["", f"- **Comissões:** {brl(st.commission_cents)}",
            f"- **Vales/adiantamentos:** {brl(-st.vales_cents)}",
            f"- **Repasse líquido:** {brl(st.repasse_liquido_cents)}"]
    if st.repasse_liquido_cents < 0:
        out.append("- ⚠️ Vales superam as comissões do dia: saldo negativo a compensar.")
    return "\n".join(out) + "\n"
