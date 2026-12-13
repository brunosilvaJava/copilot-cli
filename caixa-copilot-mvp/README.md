# caixa-copilot-mvp

Copiloto de fechamento de caixa e conciliação (plano v2.0: `../plano_mvp_fechamento_caixa_v2.md`).

```bash
pip install -e ".[ui,dev]"
pytest                      # 410+ testes, inclui fuzz das 3 invariantes
streamlit run ui/app.py     # demos em 1 clique ou upload de arquivos reais
```

Núcleo determinístico em centavos (`int`) e bps. LLM opcional (`LLM_MODE=disabled|ollama|groq`) só reescreve avisos
sobre payload sanitizado (Zero-PII).

Status: Sprints 1–4 de código concluídas com dados sintéticos. Pendentes (dependem do dono da barbearia):
Gate 0, Gate 1/2 com arquivos reais e contrato de comissões, 1º fechamento em Shadow Mode.
