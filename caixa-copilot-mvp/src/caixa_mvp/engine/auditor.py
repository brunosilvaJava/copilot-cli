"""Explicações em PT-BR. O LLM (opcional) só reescreve texto sobre payload sanitizado:
nunca calcula e nunca pode introduzir números novos."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Callable

from ..privacy.sanitizer import assert_no_pii, sanitize_divergences
from .reconciler import Divergence


def brl(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    c = abs(cents)
    reais, cent = divmod(c, 100)
    return f"{sign}R$ {reais:,}".replace(",", ".") + f",{cent:02d}"


def _template(p: dict) -> str:
    v, n = brl(p["valor_cents"]), p["numeros"]
    h = f" por volta das {p['hora_aprox']}" if p["hora_aprox"] else ""
    it, lc = ", ".join(p["itens"]) or "-", ", ".join(p["lancamentos"]) or "-"
    m = "/".join(p["metodos"])
    t = {
        "MISSING_SETTLEMENT": f"{it}: venda de {v} em {m}{h} sem liquidação compatível no banco/adquirente. Verifique o comprovante do cliente ou se o valor caiu em chave pessoal.",
        "UNMATCHED_SETTLEMENT": f"{lc}: entrada de {v} em {m}{h} sem comanda correspondente. Veja se há atendimento não lançado ou pagamento avulso.",
        "AMBIGUOUS_MATCH": f"{it} e {lc}: há vendas e liquidações de {v}{h} que não dá para separar sem ID único. Confirme o vínculo manualmente antes de fechar o caixa.",
        "PAYMENT_METHOD_SWAP": f"{it} foi lançado como {p['metodos'][0]}, mas {lc} entrou como {p['metodos'][-1]} ({v}{h}). Sugestão: corrigir a forma de pagamento na comanda.",
        "FEE_DISCREPANCY": f"{it}/{lc}: taxa real de {brl(n.get('fee_real_cents', 0))} contra {brl(n.get('fee_esperada_cents', 0))} esperada (diferença {brl(n.get('diferenca_cents', 0))}). Audite a taxa aplicada na maquininha.",
        "DUPLICATE_SETTLEMENT": f"{lc}: liquidação repetida de {v}. Verifique cobrança em duplicidade ao cliente e se é preciso estornar.",
        "CANCELLED_SALE": f"{it} está cancelada, mas {lc} ({v}) segue ativa. Confirme se o estorno foi processado na maquininha/banco.",
        "EXPECTED_CASH_MISMATCH": f"Gaveta: esperado {brl(n.get('saldo_esperado_cents', 0))}, contado {brl(n.get('contagem_fisica_cents', 0))} ({'sobra' if n.get('diferenca_cents', 0) > 0 else 'falta'} de {v}). Confira sangrias não anotadas e troco.",
    }
    return t[p["codigo"]]


@dataclass(frozen=True)
class Explanation:
    codigo: str
    severidade: str
    texto: str
    origem: str  # "template" | "llm"


def _digits(s: str) -> set[str]:
    return set(re.findall(r"\d+", s))


def _allowed_numbers(p: dict, base: str) -> set[str]:
    nums = _digits(base) | _digits(json.dumps(p))
    for k in [p["valor_cents"], *p["numeros"].values()]:
        nums |= _digits(brl(abs(int(k))))
    return nums


LLMFn = Callable[[str, str], str]  # (system, user) -> texto


def openai_compatible(mode: str, base_url: str = "", api_key: str = "", model: str = "") -> LLMFn | None:
    """Cliente lazy para Ollama local ou Groq. Retorna None se 'disabled' ou mal configurado."""
    if mode == "ollama":
        base_url, api_key, model = base_url or "http://localhost:11434/v1", api_key or "ollama", model or "qwen2.5:7b"
    elif mode == "groq":
        base_url = base_url or "https://api.groq.com/openai/v1"
        if not (api_key and model):
            return None
    else:
        return None

    def call(system: str, user: str) -> str:
        from openai import OpenAI
        r = OpenAI(base_url=base_url, api_key=api_key, timeout=30).chat.completions.create(
            model=model, temperature=0,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        return (r.choices[0].message.content or "").strip()

    return call


SYSTEM = ("Você reescreve avisos de conferência de caixa de uma barbearia em português do Brasil, "
          "em no máximo 2 frases, tom direto. Use SOMENTE os códigos e números do texto base. "
          "Não calcule, não some e não invente valores, nomes ou causas.")


def explain(divs: list[Divergence], llm: LLMFn | None = None, forbidden: tuple[str, ...] = ()) -> list[Explanation]:
    payloads = sanitize_divergences(divs, forbidden)
    out = []
    for p in payloads:
        base = _template(p)
        text, origin = base, "template"
        if llm is not None:
            try:
                user = f"Texto base: {base}\nDados: {json.dumps(p, ensure_ascii=False)}"
                assert_no_pii(user, forbidden)  # defesa em profundidade antes de qualquer saída de rede
                cand = llm(SYSTEM, user)
                if cand and _digits(cand) <= _allowed_numbers(p, base):
                    text, origin = cand, "llm"
            except Exception:  # rede, modelo, PII: sempre cai no determinístico
                pass
        out.append(Explanation(p["codigo"], p["severidade"], text, origin))
    return out
