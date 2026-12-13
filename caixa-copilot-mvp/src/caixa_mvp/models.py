"""Schemas do domínio. Dinheiro = int centavos; alíquotas = int bps. Nunca float."""
from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator

BPS_TOTAL = 10_000


class Category(str, Enum):
    SERVICO = "SERVICO"
    PRODUTO = "PRODUTO"
    GORJETA = "GORJETA"


class PaymentMethod(str, Enum):
    DINHEIRO = "DINHEIRO"
    PIX = "PIX"
    DEBITO = "DEBITO"
    CREDITO_AVISTA = "CREDITO_AVISTA"
    CREDITO_PARCELADO = "CREDITO_PARCELADO"


class ComandaStatus(str, Enum):
    PAID = "PAID"
    CANCELLED = "CANCELLED"


class CashMovementKind(str, Enum):
    REFORCO = "REFORCO"
    SANGRIA = "SANGRIA"
    ESTORNO_ESPECIE = "ESTORNO_ESPECIE"
    DESPESA = "DESPESA"  # pagamento feito com dinheiro da gaveta (café, material, troco para entregador...)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LineItem(_Strict):
    item_id: str
    professional_id: str
    category: Category
    gross_cents: int = Field(ge=0)


class Payment(_Strict):
    method: PaymentMethod
    amount_cents: int = Field(ge=0)
    nsu: str | None = None


class Comanda(_Strict):
    comanda_id: str
    opened_at: datetime
    status: ComandaStatus = ComandaStatus.PAID
    items: tuple[LineItem, ...]
    payments: tuple[Payment, ...]

    @property
    def total_cents(self) -> int:
        return sum(i.gross_cents for i in self.items)


class SettlementSource(str, Enum):
    BANK = "BANK"
    ACQUIRER = "ACQUIRER"


class Settlement(_Strict):
    """Liquidação financeira (extrato bancário ou relatório da adquirente)."""
    source: SettlementSource
    settlement_id: str  # FITID/E2EID ou NSU
    occurred_at: datetime
    method: PaymentMethod | None = None
    gross_cents: int
    net_cents: int
    raw_memo: str | None = Field(default=None, repr=False)  # PII potencial: nunca sai do processo
    has_time: bool = True  # False quando a fonte traz só a data (ex.: extrato CSV): a janela vira "mesmo dia"


class CashMovement(_Strict):
    kind: CashMovementKind
    amount_cents: int = Field(gt=0)
    at: datetime | None = None
    note: str | None = None


class DrawerDay(_Strict):
    troco_inicial_cents: int = Field(ge=0)
    movements: tuple[CashMovement, ...] = ()
    contagem_fisica_cents: int = Field(ge=0)
    saldo_final_sistema_cents: int | None = None  # saldo que o AppBarber mostra no fechamento (só conferência)


class CommissionRates(_Strict):
    SERVICO: int
    PRODUTO: int
    GORJETA: int

    @field_validator("SERVICO", "PRODUTO", "GORJETA")
    @classmethod
    def _bps_range(cls, v: int) -> int:
        if not 0 <= v <= BPS_TOTAL:
            raise ValueError("bps fora de 0..10000")
        return v


class Profile(_Strict):
    name: str
    deduct_card_fee_before_split: bool
    deduct_card_fee_on_tips: bool = False
    rounding: str = "ROUND_HALF_EVEN"
    payment_fees_bps: dict[PaymentMethod, int]
    commission_bps: dict[str, CommissionRates]  # "default" + overrides por profissional
    amount_tolerance_cents: int = 1   # pareamento de valor (bruto)
    fee_tolerance_cents: int = 5      # FEE_DISCREPANCY: desvio máximo da taxa por liquidação
    match_window_minutes: int = 30

    @field_validator("rounding")
    @classmethod
    def _only_half_even(cls, v: str) -> str:
        if v != "ROUND_HALF_EVEN":
            raise ValueError("somente ROUND_HALF_EVEN é suportado")
        return v

    @field_validator("commission_bps")
    @classmethod
    def _needs_default(cls, v: dict[str, CommissionRates]) -> dict[str, CommissionRates]:
        if "default" not in v:
            raise ValueError("commission_bps precisa da chave 'default'")
        return v

    def rates_for(self, professional_id: str) -> CommissionRates:
        return self.commission_bps.get(professional_id, self.commission_bps["default"])
