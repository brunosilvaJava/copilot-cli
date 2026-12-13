"""Saldo esperado da gaveta (seção 4.2 do plano), agora com despesas pagas em dinheiro."""
from __future__ import annotations

from dataclasses import dataclass

from ..models import (CashMovementKind, Comanda, ComandaStatus, DrawerDay, PaymentMethod)


@dataclass(frozen=True)
class DrawerResult:
    entradas_especie_cents: int
    saldo_esperado_cents: int
    contagem_fisica_cents: int
    diferenca_cents: int  # >0 sobra, <0 falta
    despesas_cents: int = 0
    sistema_saldo_cents: int | None = None  # saldo final informado pelo AppBarber, se houver

    @property
    def mismatch_code(self) -> str | None:
        return "EXPECTED_CASH_MISMATCH" if self.diferenca_cents != 0 else None

    @property
    def sign(self) -> str:
        return "SOBRA" if self.diferenca_cents > 0 else "FALTA" if self.diferenca_cents < 0 else "OK"

    @property
    def diferenca_vs_sistema_cents(self) -> int | None:
        """saldo esperado pelo motor - saldo do AppBarber. Só informativo (ex.: despesa não lançada lá)."""
        return None if self.sistema_saldo_cents is None else self.saldo_esperado_cents - self.sistema_saldo_cents


def cash_sales(comandas: list[Comanda] | tuple[Comanda, ...]) -> int:
    return sum(p.amount_cents for c in comandas if c.status is ComandaStatus.PAID
               for p in c.payments if p.method is PaymentMethod.DINHEIRO)


def evaluate_drawer(day: DrawerDay, comandas: list[Comanda] | tuple[Comanda, ...]) -> DrawerResult:
    def total(kind: CashMovementKind) -> int:
        return sum(m.amount_cents for m in day.movements if m.kind is kind)

    entradas, despesas = cash_sales(comandas), total(CashMovementKind.DESPESA)
    esperado = (day.troco_inicial_cents + entradas + total(CashMovementKind.REFORCO)
                - total(CashMovementKind.SANGRIA) - total(CashMovementKind.ESTORNO_ESPECIE) - despesas)
    return DrawerResult(entradas, esperado, day.contagem_fisica_cents,
                        day.contagem_fisica_cents - esperado, despesas, day.saldo_final_sistema_cents)
