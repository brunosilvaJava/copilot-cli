"""Barreira Zero-PII: o payload é montado por whitelist; nada de texto livre sai daqui."""
from __future__ import annotations

import json
import re
from typing import Iterable

from ..engine.reconciler import Divergence


class SanitizationError(Exception):
    pass


_PII_PATTERNS = {
    "cpf": re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"),
    "cnpj": re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b"),
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "telefone": re.compile(r"(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}-?\d{4}\b"),
    "id_longo": re.compile(r"\d{9,}"),
    "chave_aleatoria": re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I),
}


def assert_no_pii(text: str, forbidden: Iterable[str] = ()) -> None:
    for name, rx in _PII_PATTERNS.items():
        if rx.search(text):
            raise SanitizationError(f"possível PII ({name}) no payload")
    low = text.lower()
    for token in forbidden:
        if token and token.lower() in low:
            raise SanitizationError("termo proibido presente no payload")


class Anonymizer:
    """Códigos estáveis dentro de um fechamento: ITEM_001, LANC_001."""

    def __init__(self) -> None:
        self._items: dict[str, str] = {}
        self._fins: dict[str, str] = {}

    def item(self, ref: str) -> str:
        return self._items.setdefault(ref, f"ITEM_{len(self._items) + 1:03d}")

    def fin(self, ref: str) -> str:
        return self._fins.setdefault(ref, f"LANC_{len(self._fins) + 1:03d}")


def sanitize_divergences(divs: Iterable[Divergence], forbidden: Iterable[str] = ()) -> list[dict]:
    """Somente: código, severidade, refs anônimos, métodos (enum), valor em centavos, hora cheia
    aproximada e números inteiros nomeados. IDs reais, nomes, MEMO e datas exatas nunca entram."""
    an = Anonymizer()
    out = []
    for d in divs:
        out.append({
            "codigo": d.code,
            "severidade": d.severity,
            "itens": [an.item(r) for r in d.op_refs],
            "lancamentos": [an.fin(r) for r in d.fin_refs],
            "metodos": list(d.methods),
            "valor_cents": int(d.amount_cents),
            "hora_aprox": f"{d.at.hour:02d}h" if d.at else None,
            "numeros": {k: int(v) for k, v in d.numbers},
        })
    assert_no_pii(json.dumps(out, ensure_ascii=False), forbidden)
    return out


def legend(divs: Iterable[Divergence]) -> dict[str, str]:
    """Código anônimo -> referência real. Uso local (UI do gestor); NUNCA entra em payload de LLM."""
    an = Anonymizer()
    out: dict[str, str] = {}
    for d in divs:  # mesma ordem de sanitize_divergences => mesmos códigos
        out.update({an.item(r): r for r in d.op_refs})
        out.update({an.fin(r): r for r in d.fin_refs})
    return out
