---
title: "Plano Revisado de MVP — Copiloto de Fechamento de Caixa e Conciliação"
date: 2026-12-13
version: "2.0"
status: "pronto-para-gate-0"
project: "caixa-copilot-mvp"
target_segment: "barbearias-e-servicos-comissionados"
architecture_style: "deterministic-core-config-driven"
privacy_mode: "zero-pii-local"
tags:
  - fechamento-de-caixa
  - conciliacao-financeira
  - mvp
  - barbearia
  - open-weight-llm
  - lgpd
  - engenharia-de-software
---

# Plano Revisado de MVP — Copiloto de Fechamento de Caixa e Conciliação (v2.0)

## 1. Resumo Executivo e Mudanças da Versão 2.0

Este plano define a construção de um MVP genérico, orientado a perfis de configuração (`config-driven`), para auditoria de fechamento de caixa, conciliação multi-fonte e cálculo determinístico de comissões. O primeiro segmento-alvo de validação são **barbearias multi-profissional** (operação típica em AppBarber + conferência manual ou via agentes genéricos no navegador como o Muse), preservando o núcleo agnóstico para outros pequenos comércios via arquivos JSON de perfil.

**Ajustes críticos incorporados nesta versão (v2.0):**

1. **Gate 0 enxuto e bloqueante antes de codificar:** coleta de 1 sábado real, checagem da capacidade nativa do AppBarber e identificação de maquininha integrada (`NSU`) vs. avulsa.
2. **Remoção do OCR de filipetas térmicas na v1:** a primeira versão aceita exclusivamente exportações digitais (CSV, Excel e OFX), eliminando o maior vetor de erro e atraso técnico.
3. **Modelo completo de caixa em espécie:** inclusão de troco inicial, reforços, sangrias e estornos em dinheiro para tornar o saldo de gaveta determinável.
4. **Política determinística de pareamento sem inferência silenciosa:** introdução de `AMBIGUOUS_MATCH` para valores repetidos e conciliação em camadas respeitando maquininhas avulsas.
5. **Três equações formais de conservação:** validação automatizada em `pytest` separando lado operacional, lado financeiro e rateio de comissões (com pagamento misto e arredondamento explícito).
6. **Privacidade Zero-PII local:** motor 100% local e sanitização obrigatória antes de qualquer chamada a LLM externo (ou uso de Ollama local), evitando travar o piloto em negociações de DPA.
7. **Separação entre Sprint 4 e Piloto de 4 Semanas:** a Sprint 4 entrega a interface e 1 fechamento real em *Shadow Mode*; a validação comercial contínua ocorre em um ciclo dedicado de 4 fechamentos semanais consecutivos.

---

## 2. Escopo Fechado e Anti-Escopo (v1)

O objetivo da v1 é provar valor financeiro auditável em até **40 horas de desenvolvimento (4 sprints parciais de 8–10h)**, evitando investir cedo em coleta automatizada ou mensageria.

| Dimensão | Dentro da v1 (MVP Demonstrável) | Fora da v1 (Anti-Escopo Deliberado) |
| :--- | :--- | :--- |
| **Fontes de Entrada** | Upload manual de arquivos digitais: relatório operacional (CSV/Excel do PDV/AppBarber), extrato bancário (OFX/CSV) e relatório digital da adquirente (CSV/Excel). | OCR de fotos de filipetas térmicas, extensão Chrome MV3 (`wxt`), RPA/scraping de navegador, Open Finance (Pluggy) e bot de WhatsApp. |
| **Caixa em Espécie** | Registro estruturado de fundo de troco inicial, reforços, sangrias, estornos em espécie e contagem física final da gaveta. | Integração física com gaveta registradora ou visão computacional de cédulas. |
| **Motor de Regras** | Perfis declarativos (`profiles/barbearia.json` e `profiles/varejo_simples.json`) com taxas MDR em `bps`, comissões por item (serviço, produto, gorjeta), pagamento misto e vales. | CRUD completo de clientes, agenda, estoque, emissão fiscal (NFC-e/NFS-e) ou fiado parcelado complexo. |
| **Integridade Matemática** | Cálculos 100% determinísticos em centavos inteiros (`int`) e *basis points* (`bps`), validados por 3 equações de conservação. | Ledger distribuído externo (`Blnk`/`Formance`) e arquitetura multi-tenant SaaS. |
| **Camada de IA** | Uso restrito ao **auditor de explicações** sobre divergências já calculadas, rodando com **Ollama local** ou **Groq (cota gratuita)** sobre payloads sanitizados (Zero-PII), com fallback 100% determinístico. | Delegar qualquer soma, pareamento ou cálculo percentual ao LLM; envio de nomes, CPFs ou `MEMO` bancário para APIs externas. |
| **Interface e Saída** | Aplicação local em **Streamlit** com 2 cenários sintéticos de 1 clique, modo upload real, painel de invariantes, fila de exceções e extratos individuais por profissional (Markdown/CSV). | App mobile nativo, frontend React/Next.js ou disparo automático de mensagens. |

---

## 3. Gate 0 — Descoberta Pré-Código (Bloqueador Obrigatório)

Nenhuma linha de código do motor deve ser escrita antes de fechar o Gate 0 (duração estimada: **2 a 4 horas**, incluindo conversa de 20 minutos com o proprietário da barbearia).

### Checklist de Aprovação do Gate 0

- [ ] **Amostra real obtida:** o proprietário fornece os arquivos digitais originais de **1 sábado já fechado** (exportação do AppBarber + extrato Pix do dia + relatório da adquirente + resumo do fechamento feito no Muse ou manualmente).
- [ ] **Verificação de lacuna do AppBarber:** confirmado que o AppBarber **não** resolve sozinho a conferência cruzada (AppBarber × Banco × Maquininha) ou falha nas regras específicas de comissão/desconto de taxa adotadas pela casa.
- [ ] **Topologia de maquininha identificada:** verificado se a barbearia opera com maquininha integrada (exporta `NSU`/`authorization_id` no AppBarber) ou **maquininha avulsa** (sem `NSU` no relatório operacional).
- [ ] **Regras contratuais documentadas:** formalizados percentuais por barbeiro (serviço vs. produto vs. gorjeta), ordem de desconto da taxa MDR (antes ou depois da comissão), regra para pagamento misto, vales e rotina de fundo de troco/sangria.
- [ ] **Compromisso de comparação:** o proprietário aceita rodar uma sessão de devolutiva ao final da Sprint 4 para comparar o relatório do MVP contra o fechamento do Muse (antes de discutir substituição operacional).

> **Critério de Reprovação (No-Go imediato):** se o AppBarber já entregar fechamento confiável por barbeiro e o dono não tiver interesse em auditar divergências bancárias/maquininha — ou se recusar a fornecer ao menos 1 dia de arquivos digitais reais —, pivotar o primeiro cliente antes de iniciar a Sprint 1.

---

## 4. Modelo de Domínio e Especificação Matemática

### 4.1. Representação Monetária

- Todos os valores monetários trafegam e são armazenados como **inteiros em centavos (`int`)**.
- Todas as alíquotas (taxas MDR e percentuais de comissão) são expressas em **basis points (`bps`)**, onde `10000 bps = 100,00%` e `149 bps = 1,49%`.
- É estritamente proibido utilizar `float` em cálculos financeiros.

### 4.2. Modelo Completo de Caixa em Espécie

O dinheiro físico deixa de ser comparado apenas com a soma de vendas em espécie. O saldo esperado da gaveta segue a equação fechada:

```text
saldo_esperado_gaveta = troco_inicial + entradas_especie + reforcos - sangrias - estornos_especie
diferenca_gaveta      = contagem_fisica_gaveta - saldo_esperado_gaveta
```

Qualquer `diferenca_gaveta != 0` gera automaticamente o código `EXPECTED_CASH_MISMATCH` com sinal explícito (falta ou sobra).

### 4.3. Fórmula Formal de Comissões (Por Item e Pagamento Misto)

O cálculo é executado no nível de item da comanda (`line_item`), permitindo múltiplos serviços, produtos e profissionais na mesma comanda.

**Alocação de taxa MDR em pagamento misto.** Quando uma comanda de valor bruto $T$ é paga por múltiplos meios ($P_1, P_2, \dots, P_k$), calcula-se a taxa MDR total efetiva da comanda ($M_{\text{comanda}}$) somando a taxa de cada parcela de pagamento. A taxa alocada ao item $i$ de valor bruto $V_i$ é proporcional à sua participação no total da comanda:

$$M_i = \text{round\_half\_even}\left(\frac{V_i \times M_{\text{comanda}}}{T}\right)$$

Eventual diferença de $\pm 1$ centavo entre $\sum M_i$ e $M_{\text{comanda}}$ é ajustada deterministicamente no item de maior valor da comanda (desempate por `item_id`).

**Base de comissão do item $i$:**

- Para `GORJETA`: taxa conforme perfil (padrão `10000 bps` = 100% ao profissional, com desconto ou não de MDR conforme a flag `deduct_card_fee_on_tips`).
- Se `deduct_card_fee_before_split == true`: $B_i = V_i - M_i$.
- Se `deduct_card_fee_before_split == false`: $B_i = V_i$ (a casa absorve integralmente $M_i$).

**Comissão bruta e arredondamento único.** A comissão do item é calculada em centavos com `ROUND_HALF_EVEN`:

$$C_i = \text{round\_half\_even}\left(\frac{B_i \times r_{p,\text{cat}}}{10000}\right)$$

onde $r_{p,\text{cat}}$ é a taxa em bps do profissional $p$ para a categoria (`SERVICO`, `PRODUTO`, `GORJETA`).

**Parte da casa.** É definida por diferença exata, nunca por percentual complementar separado:

- Se `deduct_card_fee_before_split == true`: $H_i = B_i - C_i$.
- Se `deduct_card_fee_before_split == false`: $H_i = V_i - C_i - M_i$.

**Repasse líquido do profissional $p$:**

$$\text{repasse\_liquido}_p = \left(\sum_{i \in p} C_i\right) - \text{vales\_adiantamentos}_p$$

Itens de comandas com status `CANCELLED` têm comissão zerada (0) e não entram na base comissionável.

### 4.4. As Três Equações de Conservação (Invariantes em pytest)

Em vez de uma única equação frágil, o módulo `engine/invariants.py` valida obrigatoriamente três invariantes independentes ao fim de cada fechamento. Se qualquer invariante falhar, o pipeline aborta com erro de integridade (`AccountingInvariantError`):

```text
# Invariante 1 — Conservação Operacional (Lado PDV / AppBarber)
total_operacional_bruto == total_conciliado_bruto + total_cancelado_estornado + total_pendente_ou_divergente

# Invariante 2 — Conservação Financeira (Lado Banco + Adquirente + Gaveta)
total_liquidado_liquido + total_taxas_mdr_reais == total_conciliado_bruto + total_sobras_nao_lancadas

# Invariante 3 — Conservação de Rateio (Distribuição sobre Base Validada)
total_comissionavel_bruto == total_liquido_casa + soma_comissoes_brutas + total_taxas_mdr_alocadas + ajuste_arredondamento
```

> **Nota sobre a Invariante 3:** como $M_i$ já é ajustado para fechar exatamente em $M_{\text{comanda}}$ e $H_i$ é definido por diferença exata, `ajuste_arredondamento` deve ser **sempre 0**. Ele existe como termo de verificação, não como folga: qualquer valor diferente de zero indica erro de rateio e aborta o fechamento.

Além das três equações, cada linha de entrada (tanto operacional quanto financeira) deve estar vinculada a exatamente um estado final (conciliada ou atribuída a um código de divergência), impedindo perda silenciosa de registros.

---

## 5. Política Determinística de Pareamento e Catálogo de Divergências

### 5.1. Pareamento em Três Camadas (Adaptado para Maquininha Avulsa)

O `reconciler.py` mantém controle estrito de consumo de registros (uma transação liquidada nunca pode ser pareada duas vezes) e executa em ordem decrescente de confiança:

1. **Camada 1 — Identificador Forte (quando disponível):** pareamento 1:1 por `NSU`, `authorization_id` ou `end_to_end_id` (Pix), validando valor dentro da tolerância em centavos.
2. **Camada 2 — Agregado por Modalidade/Bandeira (padrão para maquininha avulsa):** quando o relatório operacional não contém `NSU`, o motor compara primeiro os totais diários por modalidade (`DEBITO`, `CREDITO_AVISTA`, `CREDITO_PARCELADO`). Se o agregado bater dentro da tolerância de MDR, o bloco é conciliado sem falsos alarmes; se divergir, o motor desce para inspeção por item.
3. **Camada 3 — Item por Valor + Janela Temporal (com trava anti-ambiguidade):** para Pix e itens de blocos divergentes, busca candidatos dentro de `amount_tolerance_cents` e `match_window_minutes`.
   - **Regra rígida:** se houver 2 ou mais candidatos compatíveis (cenário frequente em barbearias com múltiplos cortes de R$ 45,00 no mesmo período), o motor não escolhe arbitrariamente — marca ambos como `AMBIGUOUS_MATCH` para decisão humana.

### 5.2. Catálogo de Divergências da v1

| Código | Severidade | Regra Determinística de Disparo | Ação Esperada do Gestor |
| :--- | :--- | :--- | :--- |
| `MISSING_SETTLEMENT` | Alta | Lançamento consta como Pix ou cartão no sistema operacional, sem liquidação compatível no banco/adquirente (inclui Pix enviado por engano à chave pessoal do barbeiro). | Verificar comprovante do cliente ou confirmar repasse indevido ao profissional. |
| `UNMATCHED_SETTLEMENT` | Média | Valor entrou no banco (Pix) ou adquirente sem comanda correspondente no sistema operacional. | Checar atendimento não lançado no AppBarber ou pagamento avulso/fiado. |
| `AMBIGUOUS_MATCH` | Média | Múltiplos lançamentos ou liquidações compartilham o mesmo valor e janela temporal sem NSU/ID único. | Confirmar manualmente o vínculo na fila de revisão antes de encerrar o caixa. |
| `PAYMENT_METHOD_SWAP` | Média | Falta exatamente valor X na modalidade A e sobra exatamente X na modalidade B, com candidato único não ambíguo no relatório. | Corrigir a forma de pagamento na comanda (apenas sugestão; nunca auto-corrigido). |
| `FEE_DISCREPANCY` | Média | Diferença entre bruto e líquido da adquirente desvia da taxa configurada em `payment_fees_bps` acima da tolerância. | Auditar taxa aplicada na maquininha (parcelamento ou antecipação fora da tabela). |
| `DUPLICATE_SETTLEMENT` | Alta | Duas ou mais liquidações idênticas no extrato/adquirente para um único lançamento operacional (ou mesmo NSU/E2EID repetido). | Verificar cobrança em duplicidade ao cliente e necessidade de estorno. |
| `CANCELLED_SALE` | Média | Comanda marcada como cancelada/estornada no operacional, mas com liquidação ativa correspondente no financeiro (ou vice-versa). | Confirmar se o estorno foi efetivamente processado na maquininha/banco. |
| `EXPECTED_CASH_MISMATCH` | Alta | `contagem_fisica_gaveta != saldo_esperado_gaveta` após contabilizar troco inicial, reforços, sangrias e estornos. | Conferir sangrias não anotadas, erro de troco ou diferença física de caixa. |

(Nota: códigos condicionais como `OCR_TOTAL_MISMATCH` ficam desabilitados na v1 até que OCR entre em escopo pós-piloto.)

---

## 6. Arquitetura Técnica, Estrutura do Projeto e Privacidade (Zero-PII Local)

### 6.1. Estrutura de Pastas (`caixa-copilot-mvp`)

```text
caixa-copilot-mvp/
├── pyproject.toml                  # Python >= 3.11, pydantic, ofxparse2, streamlit, openai, pytest
├── .env.example                    # LLM_MODE (disabled|ollama|groq), BASE_URL, API_KEY, MODEL
├── profiles/
│   ├── barbearia.json              # Comissões serviço/produto/gorjeta, MDR em bps, regras de arredondamento
│   └── varejo_simples.json         # Conferência de turno, gaveta e lotes de cartão
├── demo_data/
│   └── barbearia_sabado/           # Dataset sintético espelhado nos arquivos reais do Gate 0
│       ├── relatorio_sistema.csv
│       ├── extrato_pix.ofx
│       ├── relatorio_adquirente.csv
│       └── movimentacao_gaveta.json
├── src/
│   └── caixa_mvp/
│       ├── config.py               # Carregamento de .env e validação de perfis JSON
│       ├── models.py               # Schemas Pydantic v2 (int centavos, bps, itens e pagamentos mistos)
│       ├── extractors/
│       │   └── deterministic.py    # Parsers puros de CSV/Excel (PT-BR) e OFX 1.x/2.x
│       ├── engine/
│       │   ├── cash_drawer.py      # Cálculo de saldo esperado de gaveta (troco, sangria, reforço)
│       │   ├── reconciler.py       # Pareamento em 3 camadas + trava AMBIGUOUS_MATCH
│       │   ├── splitter.py         # Comissões por item, pagamento misto e arredondamento formal
│       │   ├── invariants.py       # Verificação obrigatória das 3 equações de conservação
│       │   └── auditor.py          # Explicações em PT-BR (Ollama/Groq sanitizado + fallback determinístico)
│       ├── privacy/
│       │   └── sanitizer.py        # Mascaramento estrito de PII (Zero-PII antes de qualquer chamada externa)
│       └── pipeline.py             # Orquestração determinística ponta a ponta
├── tests/
│   ├── test_parsers.py
│   ├── test_invariants_fuzz.py     # >= 200 cenários aleatórios testando as 3 equações de conservação
│   ├── test_reconciler.py          # Cobertura explícita de AMBIGUOUS_MATCH e maquininha avulsa
│   └── test_sanitizer.py           # Garantia automatizada de que zero PII vaza no payload do auditor
└── ui/
    └── app.py                      # Interface Streamlit (1 tela: perfil, demo/upload, invariantes, exceções, repasses)
```

### 6.2. Privacidade e LGPD no Piloto (Postura Zero-PII Local)

Para operar em conformidade prática com a LGPD (Art. 46) sem travar o MVP em negociações corporativas de DPA:

- **Processamento 100% local:** parsers, banco temporário/arquivos e todo o motor financeiro rodam localmente na máquina do operador (disco criptografado, sessão protegida por senha e diretório com permissão restrita ao usuário).
- **Barreira Zero-PII (`privacy/sanitizer.py`):** se o modo `groq` estiver ativado para redigir explicações no `auditor.py`, o payload enviado ao LLM contém exclusivamente códigos anônimos (`PROF_01`, `ITEM_014`), horários aproximados, códigos de divergência e valores em centavos. Nomes de clientes, CPFs, chaves Pix, telefones e descrições brutas (`MEMO` do OFX) são removidos antes da serialização (validado em `test_sanitizer.py`).
- **Modo 100% offline nativo:** suporte direto a Ollama local (ex: `qwen2.5:7b` ou `qwen3`) e modo `LLM_MODE=disabled`, no qual o sistema opera integralmente com templates determinísticos de explicação sem nenhuma chamada de rede.
- **Retenção e consentimento:** coleta de termo simples de confidencialidade e finalidade junto ao proprietário, com política explícita de exclusão dos arquivos originais brutos em até 30 dias após o término do piloto.

---

## 7. Cronograma de Execução (4 Sprints + Ciclo de Piloto Separado)

A fase de construção (Sprints 1 a 4, ~32–40h) é separada explicitamente do Ciclo de Piloto Operacional (4 semanas consecutivas) para evitar contradição de prazo e métricas artificiais.

### Pré-Sprint — Gate 0 (2–4h)

- Entrevista com o dono da barbearia, inspeção dos relatórios reais de 1 sábado e fechamento do checklist da Seção 3.

### Sprint 1 — Schemas, Normalizadores, Caixa em Espécie e Arredondamento (8–10h)

- **Entregáveis:** estrutura do repositório (`pyproject.toml`, pytest), `models.py` (com suporte a itens e pagamento misto), `cash_drawer.py`, `deterministic.py` (CSV/Excel decimal brasileiro + OFX) e dataset sintético em `demo_data/` espelhado no formato real coletado no Gate 0.
- **Gate 1:** 100% dos arquivos reais (do Gate 0) e sintéticos lidos sem erro de encoding, vírgula decimal ou perda de centavos.

### Sprint 2 — Motor Financeiro de Comissões e Três Equações de Conservação (8–10h)

- **Entregáveis:** `splitter.py` (comissão por item, alocação proporcional de MDR em pagamento misto, vales e arredondamento `ROUND_HALF_EVEN`), `invariants.py` e `test_invariants_fuzz.py` com pelo menos 200 cenários aleatórios.
- **Gate 2:** recálculo independente validado contra o contrato formal da barbearia (nunca usando "o que o dono pagou" como gabarito — divergências contra o pagamento histórico são registradas como achados de auditoria), com 100% de aprovação nas 3 equações de conservação e zero desvio de centavos.

### Sprint 3 — Motor de Divergências, Trava de Ambiguidade e Auditor Zero-PII (8–10h)

- **Entregáveis:** `reconciler.py` (3 camadas de pareamento + 8 códigos de divergência da v1 + trava `AMBIGUOUS_MATCH`), `privacy/sanitizer.py` e `auditor.py` (interface unificada Ollama/Groq + fallback determinístico).
- **Gate 3:** todas as divergências plantadas no dataset sintético são classificadas corretamente, vendas repetidas de mesmo valor caem em `AMBIGUOUS_MATCH` (sem chute) e `test_sanitizer.py` confirma zero vazamento de PII nos payloads de LLM.

### Sprint 4 — Interface Streamlit e 1º Fechamento Real em Shadow Mode (8–10h)

- **Entregáveis:** `ui/app.py` (seletor de perfil, botões de demo em 1 clique, upload de arquivos reais, semáforo das 3 invariantes, fila de divergências explicadas e botão para baixar/copiar extrato individual por barbeiro) + execução assistida de 1 sábado real em Shadow Mode lado a lado com o resultado do Muse.
- **Gate 4 (Decisão de Entrada no Piloto):** o proprietário valida que as regras contratuais estão fiéis, reconhece clareza na detecção de exceções e nos extratos individuais, e concorda em iniciar o piloto operacional de 4 semanas.

### Ciclo Pós-Sprint 4 — Piloto Operacional (4 Semanas Consecutivas)

- **Execução:** rodar o fechamento real em 4 sábados/semanas consecutivas na barbearia, medindo a operação real sem adicionar novas features de infraestrutura.
- **Gate de Comercialização (Go/No-Go para Fase 5+):**
  - 4 fechamentos consecutivos concluídos com 100% de conservação matemática nas 3 equações.
  - Taxa de precisão validada por amostra revisada junto ao proprietário (diferenciando claramente furos reais da operação de erros do software — o objetivo não é "zero divergências na barbearia", mas sim zero erro contábil do motor).
  - Ganho operacional mensurável: redução verificada no tempo de fechamento ou detecção comprovada de desvios que passavam despercebidos no Muse.
  - Validação de preço: definição de faixa de mensalidade aceita e decisão explícita de renovação em data fixa.

---

## 8. Evolução Pós-Piloto (Somente Após Aprovação do Ciclo de 4 Semanas)

Nenhuma das frentes abaixo deve ser iniciada antes do fechamento bem-sucedido do piloto de 4 semanas:

- **Fase 5 — Coleta Sem Atrito:**
  - Extensão Chrome Manifest V3 em WXT (`wxt-dev/wxt`, padrão FurlPay zero-token-in-storage) para capturar dados localmente da sessão autenticada do AppBarber sem trafegar senhas.
  - Sidecar Docker `Maxwbh/cobranca-api` (MIT) para padronizar OFX/CNAB e eventuais integrações bancárias; avaliação de Pluggy (Open Finance).
  - OCR condicional: só introduzir Docling (MIT) / PaddleOCR (Apache-2.0) com trava obrigatória de soma de rodapé (`OCR_TOTAL_MISMATCH`) se o piloto provar que algum cliente não consegue exportar relatório digital da adquirente.
- **Fase 6 — Operação Diária no WhatsApp:**
  - Integração oficial via WhatsApp Cloud API usando `david-lev/pywa` (MIT) para registro rápido de vales e envio de extratos individuais, respeitando a franquia mensal de 1.000 mensagens de serviço e a tarifação de templates utilitários (vigente desde outubro de 2026).
- **Fase 7 — Escala SaaS Multi-Tenant:**
  - PostgreSQL com isolamento por cliente via RLS (Row-Level Security), trilha de auditoria append-only, fluxo de aprovação humana (`langgraph` + `agent-inbox`) e, se o volume justificar, livro-razão de partidas dobradas (`blnkfinance/blnk` ou `formancehq/ledger`).

---

## 9. Matriz de Riscos e Mitigações (v2.0)

| Risco | Impacto | Probabilidade | Mitigação Concreta na v2.0 |
| :--- | :--- | :--- | :--- |
| AppBarber já fechar comissão de forma satisfatória | Alto (invalida proposta) | Média | Validado antes de codificar no Gate 0; foco redirecionado para auditoria cruzada (Pix/Maquininha) ou mudança de nicho/cliente. |
| Falso pareamento em cortes de mesmo valor (ex: R$ 45,00) | Alto (erro de auditoria) | Alta | Maquininha avulsa conciliada primeiro por agregado diário; múltiplos candidatos em item caem obrigatoriamente em `AMBIGUOUS_MATCH`. |
| Divergência oculta contra pagamento histórico errado | Médio (falso negativo) | Média | Gate 2 valida o motor contra o contrato formal, usando o pagamento anterior apenas para identificar erros históricos. |
| Vazamento de dados financeiros reais (LGPD) | Alto (risco legal/confiança) | Baixa (mitigada) | Execução 100% local + `sanitizer.py` bloqueando PII em testes automatizados + suporte nativo a Ollama offline e modo `LLM_MODE=disabled`. |
| Rejeição do upload manual no longo prazo | Alto (fricção de uso) | Alta | Upload manual limitado às 4 semanas de piloto para provar ROI matemático; extensão Chrome MV3 (`wxt`) entra imediatamente na Fase 5 após aprovação comercial. |
| Descontrole de escopo antes de validar receita | Alto (atraso sem retorno) | Média | OCR, WhatsApp, RPA e ledger externo bloqueados no Anti-Escopo até a aprovação formal do ciclo de 4 semanas. |
