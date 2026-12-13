"""Comissões por item com pagamento misto (seção 4.3). Só aritmética inteira."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..models import BPS_TOTAL, Category, Comanda, ComandaStatus, Profile


class SplitError(ValueError):
    pass


def div_half_even(num: int, den: int) -> int:
    """round_half_even(num/den) em inteiros, den > 0, num >= 0 ou negativo."""
    if den <= 0:
        raise ValueError("denominador deve ser > 0")
    q, r = divmod(num, den)
    twice = 2 * r
    if twice > den or (twice == den and q % 2 == 1):
        q += 1
    return q


@dataclass(frozen=True)
class ItemSplit:
    comanda_id: str
    item_id: str
    professional_id: str
    category: Category
    gross_cents: int       # V_i
    mdr_cents: int         # M_i
    base_cents: int        # B_i
    commission_cents: int  # C_i
    house_cents: int       # H_i


@dataclass(frozen=True)
class ProfessionalStatement:
    professional_id: str
    commission_cents: int
    vales_cents: int
    repasse_liquido_cents: int  # pode ser < 0 se vales > comissões: sinalizar ao gestor


@dataclass(frozen=True)
class SplitResult:
    items: tuple[ItemSplit, ...]
    statements: tuple[ProfessionalStatement, ...]
    total_comissionavel_bruto: int = 0
    total_liquido_casa: int = 0
    total_comissoes: int = 0
    total_mdr_alocado: int = 0
    total_mdr_comandas: int = 0  # soma independente das taxas por pagamento
    comandas_canceladas_ignoradas: int = 0

    @property
    def ajuste_arredondamento(self) -> int:
        return self.total_mdr_comandas - self.total_mdr_alocado


def comanda_mdr(c: Comanda, profile: Profile) -> int:
    """M_comanda = soma da taxa de cada parcela de pagamento."""
    return sum(div_half_even(p.amount_cents * profile.payment_fees_bps[p.method], BPS_TOTAL)
               for p in c.payments)


def _allocate_mdr(c: Comanda, m_total: int) -> dict[str, int]:
    total = c.total_cents
    if total == 0:
        return {i.item_id: 0 for i in c.items}
    alloc = {i.item_id: div_half_even(i.gross_cents * m_total, total) for i in c.items}
    residue = m_total - sum(alloc.values())
    if residue:  # resíduo todo no item de maior valor; desempate por item_id
        biggest = min(c.items, key=lambda i: (-i.gross_cents, i.item_id))
        alloc[biggest.item_id] += residue
    for i in c.items:
        if not 0 <= alloc[i.item_id] <= i.gross_cents:
            raise SplitError(f"{c.comanda_id}/{i.item_id}: MDR alocado fora de [0, valor do item]")
    return alloc


def split_commissions(comandas: list[Comanda] | tuple[Comanda, ...], profile: Profile,
                      vales_cents: dict[str, int] | None = None) -> SplitResult:
    vales = dict(vales_cents or {})
    items: list[ItemSplit] = []
    mdr_comandas = cancelled = 0
    for c in comandas:
        if c.status is ComandaStatus.CANCELLED:
            cancelled += 1
            continue
        paid = sum(p.amount_cents for p in c.payments)
        if paid != c.total_cents:
            raise SplitError(f"{c.comanda_id}: pagamentos ({paid}) != total dos itens ({c.total_cents})")
        m_total = comanda_mdr(c, profile)
        mdr_comandas += m_total
        alloc = _allocate_mdr(c, m_total)
        for it in c.items:
            m = alloc[it.item_id]
            deduct = (profile.deduct_card_fee_on_tips if it.category is Category.GORJETA
                      else profile.deduct_card_fee_before_split)
            base = it.gross_cents - m if deduct else it.gross_cents
            rate = getattr(profile.rates_for(it.professional_id), it.category.value)
            comm = div_half_even(base * rate, BPS_TOTAL)
            house = base - comm if deduct else it.gross_cents - comm - m
            items.append(ItemSplit(c.comanda_id, it.item_id, it.professional_id, it.category,
                                   it.gross_cents, m, base, comm, house))
    comm_by_prof: dict[str, int] = {}
    for s in items:
        comm_by_prof[s.professional_id] = comm_by_prof.get(s.professional_id, 0) + s.commission_cents
    statements = tuple(
        ProfessionalStatement(p, comm_by_prof.get(p, 0), vales.get(p, 0),
                              comm_by_prof.get(p, 0) - vales.get(p, 0))
        for p in sorted(set(comm_by_prof) | set(vales)))
    return SplitResult(
        items=tuple(items), statements=statements,
        total_comissionavel_bruto=sum(s.gross_cents for s in items),
        total_liquido_casa=sum(s.house_cents for s in items),
        total_comissoes=sum(s.commission_cents for s in items),
        total_mdr_alocado=sum(s.mdr_cents for s in items),
        total_mdr_comandas=mdr_comandas, comandas_canceladas_ignoradas=cancelled)
