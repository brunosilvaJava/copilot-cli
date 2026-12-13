"""Interface Streamlit (1 tela). Rodar: streamlit run ui/app.py  (a partir de caixa-copilot-mvp/)."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import streamlit as st  # noqa: E402

from caixa_mvp.config import PROFILES_DIR, llm_settings, load_profile  # noqa: E402
from caixa_mvp.engine.auditor import brl, openai_compatible  # noqa: E402
from caixa_mvp.engine.splitter import SplitError  # noqa: E402
from caixa_mvp.extractors.deterministic import ParseError  # noqa: E402
from caixa_mvp.privacy.sanitizer import legend  # noqa: E402
from caixa_mvp.engine.reconciler import index_refs  # noqa: E402
from caixa_mvp.pipeline import DEMOS, load_demo, load_inputs, professionals, run_closing  # noqa: E402
from caixa_mvp.statements import statement_csv, statement_markdown  # noqa: E402

st.set_page_config(page_title="Copiloto de Fechamento de Caixa", layout="wide")
st.title("Copiloto de Fechamento de Caixa")
st.caption("Processamento 100% local. Cálculos determinísticos em centavos; o LLM (se ligado) só reescreve avisos sanitizados.")

profile_name = st.sidebar.selectbox("Perfil", sorted(p.stem for p in PROFILES_DIR.glob("*.json")))
profile = load_profile(profile_name)
cfg = llm_settings()
st.sidebar.write(f"Modo LLM: **{cfg['LLM_MODE']}**")
use_llm = st.sidebar.checkbox("Reescrever avisos com LLM", value=False, disabled=cfg["LLM_MODE"] == "disabled")

st.subheader("1. Dados do fechamento")
cols = st.columns(len(DEMOS) + 1)
for col, (label, key) in zip(cols, DEMOS.items()):
    if col.button(label, use_container_width=True):
        st.session_state["inputs"] = load_demo(key)
        st.session_state["origem"] = label
        st.session_state["confirmations"] = []
with cols[-1].expander("Upload de arquivos reais", expanded=False):
    up = {k: st.file_uploader(lbl, key=k) for k, lbl in [
        ("sis", "Relatório operacional (CSV/Excel)"), ("ofx", "Extrato bancário (OFX ou CSV)"),
        ("adq", "Relatório da adquirente (CSV/Excel)"), ("gav", "Movimentação da gaveta (JSON)")]}
    if st.button("Processar upload", disabled=up["sis"] is None):
        tmp = Path(tempfile.mkdtemp(prefix="caixa_"))
        paths = {}
        for k, f in up.items():
            if f is not None:
                p = tmp / f"{k}_{Path(f.name).name}"
                p.write_bytes(f.getvalue())
                paths[k] = p
        try:
            st.session_state["inputs"] = load_inputs(paths["sis"], paths.get("ofx"), paths.get("adq"), paths.get("gav"))
            st.session_state["origem"] = "Upload"
            st.session_state["confirmations"] = []
        except (ParseError, ValueError) as e:
            st.error(f"Não consegui ler os arquivos: {e}")

if "inputs" not in st.session_state:
    st.info("Escolha um cenário de demonstração ou envie os arquivos do dia.")
    st.stop()

comandas, settlements, drawer = st.session_state["inputs"]
st.caption(f"Origem: {st.session_state['origem']} — {len(comandas)} comandas, {len(settlements)} liquidações")

st.subheader("2. Vales e adiantamentos")
vales = {}
vcols = st.columns(max(1, len(professionals(comandas))))
for c, p in zip(vcols, professionals(comandas)):
    vales[p] = int(round(c.number_input(f"{p} (R$)", min_value=0.0, step=1.0, key=f"vale_{p}") * 100))

llm = None
if use_llm:
    llm = openai_compatible(cfg["LLM_MODE"], cfg["BASE_URL"], cfg["API_KEY"], cfg["MODEL"])
    if llm is None:
        st.warning("LLM não configurado; usando explicações determinísticas.")

try:
    rep = run_closing(profile, comandas, settlements, drawer, vales, llm, strict=False,
                      confirmations=st.session_state.get("confirmations", []))
except SplitError as e:
    st.error(f"Dados inconsistentes, fechamento abortado: {e}")
    st.stop()

st.subheader("3. Invariantes de conservação")
inv = rep.invariants
c1, c2, c3 = st.columns(3)
for col, ok, name in [(c1, inv.inv1_ok, "1 · Operacional"), (c2, inv.inv2_ok, "2 · Financeira"),
                      (c3, inv.inv3_ok, "3 · Rateio")]:
    col.metric(name, "🟢 OK" if ok else "🔴 FALHOU")
if not inv.all_ok:
    st.error("Erro de integridade contábil: não use este fechamento.\n\n" + "\n".join(f"- {f}" for f in inv.failures))

st.subheader("4. Fila de divergências")
if not rep.explanations:
    st.success("Nenhuma divergência.")
for e in rep.explanations:
    (st.error if e.severidade == "Alta" else st.warning)(f"**{e.codigo}** ({e.severidade}) — {e.texto}"
                                                         + ("  _(reescrito por LLM)_" if e.origem == "llm" else ""))
ambs = [d for d in rep.reconciliation.divergences if d.code == "AMBIGUOUS_MATCH"]
if ambs:
    ops_idx, fins_idx = index_refs(comandas, settlements)

    def fin_label(r: str) -> str:
        f = fins_idx[r]
        quando = f"{f.occurred_at:%H:%M}" if f.has_time else f"dia {f.occurred_at:%d/%m}"
        memo = f" · {f.raw_memo[:40]}" if f.raw_memo else ""
        return f"{quando} · {brl(f.gross_cents)} · id …{f.settlement_id[-6:]}{memo}"

    st.markdown("**Resolver ambiguidades** (o histórico do banco aparece só nesta tela, nunca vai ao LLM)")
    NONE = "(não vincular)"
    for gi, d in enumerate(ambs, start=1):
        with st.expander(f"Grupo {gi}: {len(d.op_refs)} venda(s) × {len(d.fin_refs)} recebimento(s) de {brl(d.amount_cents)}",
                         expanded=True):
            choice = {}
            for oref in d.op_refs:
                c, p = ops_idx[oref]
                choice[oref] = st.selectbox(f"Venda {c.comanda_id} · {c.opened_at:%H:%M} · {brl(p.amount_cents)}",
                                            [NONE, *d.fin_refs], format_func=lambda r: r if r == NONE else fin_label(r),
                                            key=f"amb_{oref}")
            if st.button("Confirmar vínculos", key=f"amb_ok_{gi}"):
                chosen = [(o, f) for o, f in choice.items() if f != NONE]
                fins_chosen = [f for _, f in chosen]
                if not chosen:
                    st.warning("Escolha ao menos um vínculo.")
                elif len(set(fins_chosen)) != len(fins_chosen):
                    st.error("O mesmo recebimento foi escolhido para mais de uma venda.")
                else:
                    st.session_state["confirmations"] = list(st.session_state.get("confirmations", [])) + chosen
                    st.rerun()

conf = rep.reconciliation.confirmed
for oref, fref, motivo in rep.reconciliation.rejected:
    st.warning(f"Vínculo {oref} ↔ {fref} ignorado: {motivo}.")
if conf:
    ops_idx, fins_idx = index_refs(comandas, settlements)
    with st.expander(f"Vínculos confirmados pelo gestor ({len(conf)})"):
        for i, (oref, fref) in enumerate(conf):
            c, p = ops_idx[oref]
            f = fins_idx[fref]
            a, b = st.columns([5, 1])
            a.write(f"{c.comanda_id} ({brl(p.amount_cents)}) ↔ {f.settlement_id} ({f.occurred_at:%H:%M})")
            if b.button("Desfazer", key=f"undo_{i}"):
                lst = list(st.session_state.get("confirmations", []))
                lst.remove((oref, fref))
                st.session_state["confirmations"] = lst
                st.rerun()
        st.download_button("Baixar registro dos vínculos (CSV)",
                           "venda;recebimento\n" + "\n".join(f"{o};{f}" for o, f in conf) + "\n",
                           "vinculos_confirmados.csv")

if rep.explanations:
    with st.expander("Legenda dos códigos (somente local, nunca enviada ao LLM)"):
        st.table([{"Código": k, "Referência real": v.replace("#0", "")}
                  for k, v in legend(rep.reconciliation.divergences).items()])
if rep.drawer:
    d = rep.drawer
    st.write(f"Gaveta: esperado **{brl(d.saldo_esperado_cents)}**, contado **{brl(d.contagem_fisica_cents)}** → {d.sign}"
             + (f" (inclui despesas de {brl(d.despesas_cents)})" if d.despesas_cents else ""))
    if d.diferenca_vs_sistema_cents:
        st.info(f"O saldo do AppBarber ({brl(d.sistema_saldo_cents)}) difere do esperado pelo motor em "
                f"{brl(d.diferenca_vs_sistema_cents)}. Veja se há movimentação lançada só de um lado.")

st.subheader("5. Repasses por profissional")
s = rep.split
t1, t2, t3, t4 = st.columns(4)
t1.metric("Comissionável", brl(s.total_comissionavel_bruto))
t2.metric("Comissões", brl(s.total_comissoes))
t3.metric("Taxas MDR", brl(s.total_mdr_alocado))
t4.metric("Parte da casa", brl(s.total_liquido_casa))
for stm in s.statements:
    with st.expander(f"{stm.professional_id} — repasse {brl(stm.repasse_liquido_cents)}"):
        md = statement_markdown(s, stm)
        st.markdown(md)
        a, b = st.columns(2)
        a.download_button("Baixar Markdown", md, f"extrato_{stm.professional_id}.md", key=f"md_{stm.professional_id}")
        b.download_button("Baixar CSV", statement_csv(s, stm), f"extrato_{stm.professional_id}.csv",
                          key=f"csv_{stm.professional_id}")
