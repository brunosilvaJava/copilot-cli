"""SIMULAÇÃO FICTÍCIA. Gera dados de fechamento por código (seed = dia do mês) e confere os Gates 1 a 4.
Nenhum dado aqui vem de uma barbearia real. Serve para ensaiar o Gate 0 e o piloto."""
from __future__ import annotations

import csv
import json
import random
from collections import Counter
from datetime import datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

from .config import load_profile
from .engine.splitter import div_half_even, split_commissions
from .extractors.deterministic import (parse_acquirer_report, parse_drawer, parse_money_cents, parse_ofx,
                                       parse_system_report)
from .models import Category, ComandaStatus, PaymentMethod, Profile
from .pipeline import run_closing

ROOT = Path(__file__).resolve().parents[2]
CONTRATO = ROOT / "profiles" / "exemplos" / "simulacao_contrato.json"
BASE_DIR = ROOT / "demo_data" / "simulacao_ficticia"
PROS = ["PROF_01", "PROF_02", "PROF_03"]
MAIN = "2026-12-12"  # sábado com divergências plantadas
PILOT_DATES = ["2026-12-05", "2026-12-12", "2026-12-19", "2026-12-26"]  # 4 sábados seguidos
PLANTED = {"MISSING_SETTLEMENT", "FEE_DISCREPANCY", "DUPLICATE_SETTLEMENT", "CANCELLED_SALE",
           "EXPECTED_CASH_MISMATCH"}
DESPESA_CENTS = 3500  # despesa fictícia paga com dinheiro da gaveta no sábado plantado
MUSE_DELTA = {"PROF_03": 1200}  # pagamento histórico simulado a mais: achado de auditoria, não bug
CARD = {"DEBITO", "CREDITO_AVISTA", "CREDITO_PARCELADO"}
DT = "%d/%m/%Y %H:%M"


def load_contrato() -> Profile:
    return load_profile(CONTRATO)


def _money(c: int) -> str:
    return f"{c // 100},{c % 100:02d}"


def _fmt(c: int) -> str:
    s = "-" if c < 0 else ""
    r, cc = divmod(abs(c), 100)
    return f"{s}R$ {r:,}".replace(",", ".") + f",{cc:02d}"


def generate_day(day: datetime, planted: bool, prof: Profile) -> dict:
    rng = random.Random(day.day)
    nsu = 500_000 + day.day * 1000
    sis, acq, ofx, cash = [], [], [], 0
    for n in range(1, 31):
        cid = f"S{n:03d}"
        at = day.replace(hour=9, minute=0) + timedelta(minutes=rng.randint(0, 8 * 60 - 1))
        pro = rng.choice(PROS)
        items = [("SERVICO", rng.choice([4000, 4500, 6000, 8000]))]
        if rng.random() < 0.3:
            items.append(("PRODUTO", rng.choice([1500, 2500, 3550])))
        if rng.random() < 0.25:
            items.append(("GORJETA", rng.choice([500, 1000])))
        total = sum(v for _, v in items)
        roll = rng.random()
        if roll < 0.40:
            pays = [("PIX", total)]
        elif roll < 0.60:
            pays = [("DEBITO", total)]
        elif roll < 0.80:
            pays = [("CREDITO_AVISTA", total)]
        elif roll < 0.90:
            pays = [("DINHEIRO", total)]
        else:
            a = total // 2
            pays = [("PIX", a), ("CREDITO_AVISTA", total - a)]
        status = "PAID"
        if planted:
            if cid in ("S005", "S012", "S025"):
                pays = [("DINHEIRO", total)]  # garante vendas em dinheiro para exercitar a gaveta
            if cid == "S010":
                pays = [("DEBITO", total)]  # taxa da adquirente acima da tabela
            if cid == "S015":
                pays = [("CREDITO_AVISTA", total)]  # adquirente registra a mesma venda duas vezes
            if cid == "S020":
                pays, status = [("DEBITO", total)], "CANCELLED"  # estornada, mas adquirente ativa
            if cid == "S030":
                pays = [("PIX", total)]  # Pix na chave pessoal: sem entrada no banco
        for k, (cat, v) in enumerate(items, 1):
            sis.append(["ITEM", cid, at.strftime(DT), status, f"{cid}-{k}", pro, cat, _money(v), "", ""])
        for method, v in pays:
            n_nsu = ""
            if method in CARD:
                nsu += 1
                n_nsu = str(nsu)
                fee = div_half_even(v * prof.payment_fees_bps[PaymentMethod(method)], 10_000)
                extra = 300 if planted and cid == "S010" else 0
                acq.append([n_nsu, (at + timedelta(minutes=1)).strftime(DT), method, _money(v),
                            _money(v - fee - extra)])
                if planted and cid == "S015":
                    acq.append(list(acq[-1]))
            elif method == "PIX":
                if not (planted and cid == "S030"):
                    ofx.append((at + timedelta(minutes=rng.randint(0, 3)), v, f"E2E{cid}",
                                f"PIX RECEBIDO CLIENTE FICTICIO {n}"))
            else:
                cash += v
            sis.append(["PAGAMENTO", cid, at.strftime(DT), status, "", "", "", _money(v), method, n_nsu])
    troco, reforco, sangria = 10_000, 5_000, 6_000
    despesa = DESPESA_CENTS if planted else 0
    esperado = troco + cash + reforco - sangria - despesa
    contagem = esperado - (2_000 if planted else 0)
    movs = [{"tipo": "REFORCO", "valor": _money(reforco), "hora": day.replace(hour=9).strftime(DT)},
            {"tipo": "SANGRIA", "valor": _money(sangria), "hora": day.replace(hour=12, minute=30).strftime(DT)}]
    if despesa:
        movs.append({"tipo": "DESPESA", "valor": _money(despesa), "hora": day.replace(hour=15, minute=10).strftime(DT),
                     "obs": "Compra de café e copos (fictícia)"})
    gaveta = {"troco_inicial": _money(troco), "movimentos": movs, "contagem_fisica": _money(contagem)}
    return {"sistema": sis, "adquirente": acq, "ofx": ofx, "gaveta": gaveta}


def write_day(dirp: Path, data: dict) -> None:
    dirp.mkdir(parents=True, exist_ok=True)
    with (dirp / "relatorio_sistema.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        w.writerow(["tipo", "comanda_id", "data_hora", "status", "item_id", "profissional", "categoria",
                    "valor", "forma_pagamento", "nsu"])
        w.writerows(data["sistema"])
    with (dirp / "relatorio_adquirente.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        w.writerow(["nsu", "data_hora", "modalidade", "valor_bruto", "valor_liquido"])
        w.writerows(data["adquirente"])
    lines = ["OFXHEADER:100", "DATA:OFXSGML", "VERSION:102", "CHARSET:1252", "", "<OFX>", "<BANKTRANLIST>"]
    for dt, v, fit, memo in data["ofx"]:
        lines += ["<STMTTRN>", "<TRNTYPE>CREDIT", f"<DTPOSTED>{dt:%Y%m%d%H%M%S}[-3:BRT]",
                  f"<TRNAMT>{v // 100}.{v % 100:02d}", f"<FITID>{fit}", f"<MEMO>{memo}", "</STMTTRN>"]
    lines += ["</BANKTRANLIST>", "</OFX>", ""]
    (dirp / "extrato_pix.ofx").write_text("\n".join(lines), encoding="utf-8")
    (dirp / "movimentacao_gaveta.json").write_text(json.dumps(data["gaveta"], ensure_ascii=False, indent=2) + "\n",
                                                   encoding="utf-8")


def write_muse(dirp: Path, prof: Profile) -> None:
    """Resumo que o dono teria pago (simulado): comissão do contrato + diferença plantada."""
    cs = parse_system_report(dirp / "relatorio_sistema.csv")
    split = split_commissions(cs, prof)
    with (dirp / "resumo_muse.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        w.writerow(["profissional", "comissao_pago"])
        for st in split.statements:
            w.writerows([[st.professional_id, _money(st.commission_cents + MUSE_DELTA.get(st.professional_id, 0))]])


def build_all(base: Path) -> None:
    prof = load_contrato()
    for d in PILOT_DATES:
        day = datetime.strptime(d, "%Y-%m-%d")
        dirp = base / d
        data = generate_day(day, planted=(d == MAIN), prof=prof)
        write_day(dirp, data)
        if d == MAIN:
            write_muse(dirp, prof)
            write_open_items(dirp / "em_aberto", dirp, data, prof)


def load_dir(dirp: Path):
    cs = parse_system_report(dirp / "relatorio_sistema.csv")
    ss = parse_ofx(dirp / "extrato_pix.ofx") + parse_acquirer_report(dirp / "relatorio_adquirente.csv")
    return cs, ss, parse_drawer(dirp / "movimentacao_gaveta.json")


def gate1(dirp: Path) -> list[dict]:
    checks = []
    for nome, fn in [("relatorio_sistema.csv", parse_system_report), ("extrato_pix.ofx", parse_ofx),
                     ("relatorio_adquirente.csv", parse_acquirer_report),
                     ("movimentacao_gaveta.json", parse_drawer)]:
        try:
            res = fn(dirp / nome)
            n = len(res) if isinstance(res, list) else 1
            checks.append({"arquivo": nome, "ok": True, "detalhe": f"{n} registros lidos"})
        except Exception as e:  # o Gate 1 quer ver qualquer falha de leitura
            checks.append({"arquivo": nome, "ok": False, "detalhe": f"{type(e).__name__}: {e}"})
    return checks


def _q(x: Decimal) -> int:
    return int(x.quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


def oracle(comandas, prof: Profile) -> dict[str, int]:
    """Recálculo independente em Decimal: confere a aritmética do motor (não a regra de negócio)."""
    out = {p: 0 for p in PROS}
    for c in comandas:
        if c.status is ComandaStatus.CANCELLED:
            continue
        m_com = sum(_q(Decimal(p.amount_cents) * prof.payment_fees_bps[p.method] / 10000) for p in c.payments)
        tot = c.total_cents
        m = {i.item_id: _q(Decimal(i.gross_cents) * m_com / tot) for i in c.items}
        big = min(c.items, key=lambda i: (-i.gross_cents, i.item_id))
        m[big.item_id] += m_com - sum(m.values())
        for i in c.items:
            ded = prof.deduct_card_fee_on_tips if i.category is Category.GORJETA else prof.deduct_card_fee_before_split
            b = i.gross_cents - m[i.item_id] if ded else i.gross_cents
            rate = getattr(prof.rates_for(i.professional_id), i.category.value)
            out[i.professional_id] += _q(Decimal(b) * rate / 10000)
    return out


def read_muse(dirp: Path) -> dict[str, int]:
    p = dirp / "resumo_muse.csv"
    if not p.exists():
        return {}
    with p.open(encoding="utf-8") as f:
        return {r["profissional"]: parse_money_cents(r["comissao_pago"]) for r in csv.DictReader(f, delimiter=";")}


def gate2(dirp: Path, prof: Profile | None = None) -> dict:
    prof = prof or load_contrato()
    cs, ss, dr = load_dir(dirp)
    rep = run_closing(prof, cs, ss, dr, strict=False)
    eng = {st.professional_id: st.commission_cents for st in rep.split.statements}
    orc = oracle(cs, prof)
    muse = read_muse(dirp)
    return {
        "invariantes": rep.invariants.all_ok,
        "oraculo_igual": all(eng.get(p, 0) == orc.get(p, 0) for p in PROS),
        "eng": eng, "orc": orc, "muse": muse,
        "muse_diff": {p: muse[p] - eng.get(p, 0) for p in muse if muse[p] != eng.get(p, 0)},
        "codigos": dict(Counter(rep.reconciliation.codes())),
        "comandas": len(cs),
        "comissoes": rep.split.total_comissoes,
        "falhas": list(rep.invariants.failures),
    }


def render(base: Path) -> str:
    prof = load_contrato()
    g1, g2 = gate1(base / MAIN), gate2(base / MAIN, prof)
    L = ["# Resultados da simulação (dados FICTÍCIOS)", "",
         "> Todos os dados e as 'respostas do dono' são gerados por código (seed = dia do mês). "
         "Nada aqui representa barbearia real. Serve para ensaiar o Gate 0 e os Gates 1 a 4.", "",
         "## Gate 1 — leitura dos arquivos (sábado 12/12)", "",
         "| Arquivo | Resultado | Detalhe |", "| :-- | :-- | :-- |"]
    L += [f"| {r['arquivo']} | {'OK' if r['ok'] else 'ERRO'} | {r['detalhe']} |" for r in g1]
    L += ["", "## Gate 2 — recálculo vs contrato (sábado 12/12)", "",
          f"- Invariantes 1/2/3: **{'OK' if g2['invariantes'] else 'FALHOU'}**",
          f"- Motor = recálculo independente, centavo a centavo: **{'sim' if g2['oraculo_igual'] else 'não'}**",
          "", "| Profissional | Comissão pelo contrato | Pago pelo Muse (simulado) | Muse − contrato | Leitura |",
          "| :-- | --: | --: | --: | :-- |"]
    for p in PROS:
        c, m = g2["eng"].get(p, 0), g2["muse"].get(p, 0)
        d = m - c
        L.append(f"| {p} | {_fmt(c)} | {_fmt(m)} | {_fmt(d)} | "
                 f"{'achado de auditoria: pagamento histórico diferente do contrato' if d else 'bate'} |")
    L += ["", "## Divergências do sábado 12/12", "", "| Código | Quantidade | Plantada? |", "| :-- | --: | :-- |"]
    for code, qtd in sorted(g2["codigos"].items()):
        L.append(f"| {code} | {qtd} | {'sim' if code in PLANTED else 'não (o motor encontrou além do plantado)'} |")
    faltando = sorted(PLANTED - set(g2["codigos"]))
    L += ["", f"Plantadas não detectadas: **{', '.join(faltando) or 'nenhuma'}**"]
    L += ["", "## Piloto — 4 sábados seguidos", "",
          "| Data | Comandas | Invariantes | Motor = recálculo | Comissões | Divergências |",
          "| :-- | --: | :-- | :-- | --: | :-- |"]
    pilot = []
    for d in PILOT_DATES:
        g = gate2(base / d, prof)
        pilot.append(g)
        L.append(f"| {d} | {g['comandas']} | {'OK' if g['invariantes'] else 'FALHOU'} | "
                 f"{'sim' if g['oraculo_igual'] else 'não'} | {_fmt(g['comissoes'])} | "
                 f"{', '.join(f'{k}×{v}' for k, v in sorted(g['codigos'].items())) or '-'} |")
    ok_weeks = sum(1 for g in pilot if g["invariantes"] and g["oraculo_igual"])
    L += ["", "## Critérios do Gate de Comercialização", "",
          f"- 4 fechamentos com as 3 invariantes e recálculo corretos: **{ok_weeks}/4**",
          "- Tempo de fechamento: **não medido** (simulação não mede tempo real)",
          "- Precisão validada pelo dono: **pendente** (depende de revisão real com o dono)",
          "- Preço e renovação: **pendente** (decisão do dono, fora da simulação)"]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
# Arquivos FICTÍCIOS para as decisões em aberto. Os formatos são palpites: o AppBarber real pode ser diferente.
# ---------------------------------------------------------------------------


def _w(path: Path, header: list[str], rows: list[list], encoding: str = "utf-8") -> None:
    with path.open("w", encoding=encoding, newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def write_open_items(out: Path, dirp: Path, data: dict, prof: Profile) -> None:
    out.mkdir(parents=True, exist_ok=True)
    cs = parse_system_report(dirp / "relatorio_sistema.csv")
    paid = [c for c in cs if c.status is ComandaStatus.PAID]

    # 1) Relatório de comissões do "sistema": calcula sobre o bruto (não desconta a taxa antes), ao contrário do contrato.
    sys_prof = prof.model_copy(update={"deduct_card_fee_before_split": False})
    split = split_commissions(cs, sys_prof)
    rows = []
    for st in split.statements:
        by = {cat: sum(i.gross_cents for i in split.items
                       if i.professional_id == st.professional_id and i.category is cat) for cat in Category}
        rows.append([st.professional_id, _money(by[Category.SERVICO]), _money(by[Category.PRODUTO]),
                     _money(by[Category.GORJETA]), _money(sum(by.values())), _money(st.commission_cents)])
    _w(out / "appbarber_relatorio_comissoes.csv",
       ["profissional", "servicos", "produtos", "gorjetas", "total_producao", "comissao_calculada"], rows)

    # 2) Relatório de caixa com DESPESA (o motor ainda não modela despesa).
    cash = sum(p.amount_cents for c in paid for p in c.payments if p.method is PaymentMethod.DINHEIRO)
    saldo_final = 10_000 + cash + 5_000 - 6_000 - DESPESA_CENTS
    _w(out / "appbarber_relatorio_caixa.csv", ["tipo", "hora", "descricao", "valor"], [
        ["SALDO_INICIAL", "09:00", "Fundo de troco", _money(10_000)],
        ["SUPRIMENTO", "09:00", "Reforço de troco", _money(5_000)],
        ["ENTRADA", "18:00", "Vendas em dinheiro", _money(cash)],
        ["SANGRIA", "12:30", "Retirada para o dono", _money(6_000)],
        ["DESPESA", "15:10", "Compra de café e copos (fictícia)", _money(DESPESA_CENTS)],
        ["SALDO_FINAL_SISTEMA", "18:30", "Saldo esperado pelo sistema", _money(saldo_final)]])

    # 3) Atendimentos em formato "largo": pagamento só na primeira linha da comanda, status em português.
    header = ["comanda", "data_hora", "profissional", "item", "categoria", "valor_item", "forma_pagamento_1",
              "valor_pago_1", "forma_pagamento_2", "valor_pago_2", "nsu", "situacao"]
    wide = []
    for c in cs:
        for k, it in enumerate(c.items):
            p1 = c.payments[0] if k == 0 else None
            p2 = c.payments[1] if k == 0 and len(c.payments) > 1 else None
            nsu = next((p.nsu for p in c.payments if p.nsu), "") if k == 0 else ""
            wide.append([c.comanda_id, c.opened_at.strftime(DT), it.professional_id, it.item_id, it.category.value,
                         _money(it.gross_cents), p1.method.value if p1 else "", _money(p1.amount_cents) if p1 else "",
                         p2.method.value if p2 else "", _money(p2.amount_cents) if p2 else "", nsu,
                         "CANCELADO" if c.status is ComandaStatus.CANCELLED else "FINALIZADO"])
    _w(out / "appbarber_atendimentos.csv", header, wide)
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(header)
    for r in wide:
        ws.append(r)
    wb.save(out / "appbarber_atendimentos.xlsx")

    # 4) Extrato bancário em CSV, com hora e sem hora (muitos bancos exportam só a data).
    cp = "cp1252"
    com_hora = [[dt.strftime(DT), memo, fit, _money(v), "C"] for dt, v, fit, memo in data["ofx"]]
    com_hora.append(["12/12/2026 12:00", "TARIFA PACOTE SERVICOS", "TAR001", _money(250), "D"])
    com_hora.append(["12/12/2026 12:40", "PIX ENVIADO FORNECEDOR FICTICIO", "E2EOUT01", _money(8_000), "D"])
    _w(out / "extrato_banco_com_hora.csv", ["Data/Hora", "Histórico", "Documento", "Valor", "D/C"], com_hora, cp)
    sem_hora = [[r[0][:10]] + r[1:] for r in com_hora]
    _w(out / "extrato_banco_sem_hora.csv", ["Data", "Histórico", "Documento", "Valor", "D/C"], sem_hora, cp)

    (out / "LEIA-ME.md").write_text(LEIA_ME, encoding="utf-8")


LEIA_ME = """# Arquivos fictícios para as decisões em aberto

> **FICTÍCIO.** Gerados por código (`caixa_mvp.simulacao.write_open_items`) a partir do sábado simulado de 12/12/2026.
> Os formatos são **palpites**: o AppBarber e os bancos reais podem ser diferentes. Não há parser para estes arquivos ainda.

| Arquivo | Decisão em aberto | O que ele ensaia |
| :-- | :-- | :-- |
| `appbarber_relatorio_caixa.csv` | Despesas no caixa | Linha `DESPESA` (R$ 35,00). O motor não modela despesa: a gaveta fecharia com diferença. |
| `extrato_banco_com_hora.csv` | Extrato em CSV | Créditos e débitos (`D/C`), data **com hora**, acentos em cp1252. Débitos não são vendas. |
| `extrato_banco_sem_hora.csv` | Extrato em CSV | Só a data. A janela de 30 min não funciona: Pix de mesmo valor viram ambíguos. |
| `appbarber_relatorio_comissoes.csv` | Relatório de comissões | Comissão do "sistema" calculada **sobre o bruto**, diferente do contrato (taxa antes). A diferença é achado de auditoria. |
| `appbarber_atendimentos.csv` / `.xlsx` | Relatório de atendimentos | Formato "largo": pagamento só na primeira linha da comanda, até 2 formas por linha, situação em português. |
"""
