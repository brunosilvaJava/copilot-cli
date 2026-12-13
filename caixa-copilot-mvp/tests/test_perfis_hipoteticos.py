from caixa_mvp.config import PROFILES_DIR, load_profile
from caixa_mvp.pipeline import load_demo, run_closing

A = load_profile(PROFILES_DIR / "exemplos" / "cenario_a_taxa_descontada.json")
B = load_profile(PROFILES_DIR / "exemplos" / "cenario_b_casa_absorve.json")


def test_profiles_run_with_green_invariants():
    for p in (A, B):
        for demo in ("barbearia_sabado", "barbearia_sabado_divergencias"):
            rep = run_closing(p, *load_demo(demo))
            assert rep.invariants.all_ok and rep.split.ajuste_arredondamento == 0


def test_fee_policy_changes_who_pays_the_fee():
    cs, ss, dr = load_demo("barbearia_sabado")
    ra, rb = run_closing(A, cs, ss, dr), run_closing(B, cs, ss, dr)
    assert ra.split.total_comissionavel_bruto == rb.split.total_comissionavel_bruto
    # no cenário A a taxa reduz a base de comissão; no B ela é absorvida pela casa
    assert all(i.base_cents == i.gross_cents - i.mdr_cents for i in ra.split.items if i.category.value != "GORJETA")
    assert all(i.base_cents == i.gross_cents for i in rb.split.items)


def test_professional_specific_rates_applied():
    cs, ss, dr = load_demo("barbearia_sabado")
    r = run_closing(A, cs, ss, dr)
    pix = next(i for i in r.split.items if i.item_id == "C001-1")  # PROF_01, Pix 45,00, taxa 0
    assert pix.commission_cents == 2250  # 50%
    pix2 = next(i for i in r.split.items if i.item_id == "C002-1")  # PROF_02, 45%
    assert pix2.commission_cents == 2025
