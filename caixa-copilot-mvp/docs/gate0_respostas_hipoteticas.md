# Gate 0 — Respostas hipotéticas (para ensaiar e testar o motor)

> **Tudo aqui é hipótese.** Nenhuma resposta veio de uma barbearia real. Serve para (1) ensaiar a conversa,
> (2) saber o que muda no código em cada caso e (3) ter perfis de exemplo para testes.
> Substitua pelas respostas reais na ficha `gate0_roteiro.md` assim que houver a conversa.

Três arquétipos plausíveis, do mais favorável ao No-Go:

| | A — Dor real em Pix/cartão | B — Regras mais complexas | C — AppBarber já resolve |
| :-- | :-- | :-- | :-- |
| Decisão | **Go** | **Go com ressalva** | **No-Go** |
| Maquininha | Avulsa | Integrada (tem NSU) | Integrada |
| Taxa vs. comissão | Descontada antes | Casa absorve | Descontada antes |
| Perfil de exemplo | `profiles/exemplos/cenario_a_taxa_descontada.json` | `profiles/exemplos/cenario_b_casa_absorve.json` | — |

---

## Cenário A — "Fecho no olho e no caderno" (Go)

Barbearia com 3 barbeiros, sábado ~35 atendimentos, dono fecha sozinho.

**A. Como fecha hoje**
- A1: o dono, domingo à noite, ~1h30. Sábado inteiro no caderno + app.
- A2: usa "Relatório de comissões" e "Vendas do dia" no AppBarber.
- A3: tentou o Muse para ler o app e conferir; "ajuda a somar, mas não sabe o que caiu no banco".
- A4: abre o extrato do Pix e marca com caneta no impresso.
- A5: olha só o total da maquininha ("bate mais ou menos").
- A6: sim; uma diferença de R$ 180 levou 3 semanas para aparecer (Pix lançado em dinheiro).

**B. Lacuna do AppBarber**
- B1: calcula comissão, mas "não bate" quando há pagamento misto.
- B2: desconta a taxa **depois** da comissão (a casa paga), mas o dono quer descontar antes.
- B3: separa serviço/produto; gorjeta vai solta.
- B4: **não** mostra se Pix/cartão caiu.
- B5: já houve cliente pagando no Pix pessoal do barbeiro e forma de pagamento errada.

**Topologia:** maquininha **avulsa** (sem NSU no AppBarber). Adquirente exporta CSV com NSU, bruto e líquido. Banco exporta OFX com hora.

**Arquivos:** os 5 entregues em até 2 dias (gaveta só em foto do caderno).

**Contrato** (`profiles/exemplos/cenario_a_taxa_descontada.json`)

| Pergunta | Resposta | Campo |
| :-- | :-- | :-- |
| Taxa antes da comissão? | Sim, desconta | `deduct_card_fee_before_split = true` |
| Taxa sobre gorjeta? | Não, gorjeta limpa | `deduct_card_fee_on_tips = false` |
| Débito / crédito à vista / parcelado | 1,89% / 3,49% / 4,59% | 189 / 349 / 459 bps |
| Pix tem custo? | Não | 0 |
| Janela do Pix | "cai em até 1 min", mas ele anota depois: 45 min | `match_window_minutes = 45` |
| PROF_01 / PROF_02 / demais | 50% / 45% / 40% serviço; 10% produto; 100% gorjeta | `commission_bps` |

**Efeito no código**
- Parser: relatório do AppBarber provavelmente **por comanda** (não por item); pode exigir adaptar `parse_system_report`.
- Maquininha avulsa → o caminho principal é a **camada 2** (agregado por modalidade/dia). Os cortes de mesmo valor aparecem como `AMBIGUOUS_MATCH`; o dono resolve na fila.
- Janela maior (45 min) aumenta a chance de ambiguidade: medir a taxa de `AMBIGUOUS_MATCH` no sábado real.
- Gaveta em foto: o dono digita os valores em `movimentacao_gaveta.json`; considerar um formulário na UI.

**Decisão: Go.** Dor clara (3 semanas para achar R$ 180), regras simples, arquivos digitais.

---

## Cenário B — "Cada barbeiro é de um jeito" (Go com ressalva)

Barbearia com 4 profissionais; 1 aluga a cadeira.

**A. Como fecha hoje**
- A1: a gerente, segunda de manhã, ~45 min, com planilha.
- A2: relatório "Fechamento por profissional" do AppBarber.
- A3: não usa Muse; confere por planilha própria.
- A4: confere Pix só quando "o barbeiro reclama".
- A5: relatório da adquirente chega por e-mail em PDF (**problema**: só tem PDF? verificar se há CSV no portal).
- A6: diferenças pequenas e frequentes (R$ 10–30).

**B. Lacuna do AppBarber**
- B1: calcula certo para 3 dos 4 barbeiros.
- B2: a casa absorve a taxa; o AppBarber desconta do barbeiro (errado para a casa).
- B3: não trata pagamento misto direito.
- B4: não mostra liquidação.
- B5: Pix na chave pessoal acontece "todo mês".

**Topologia:** maquininha **integrada** (AppBarber grava NSU) → camada 1 resolve a maioria; camada 3 só para Pix.

**Arquivos:** AppBarber CSV e OFX ok; adquirente **só em PDF** → ver ressalva.

**Contrato** (`profiles/exemplos/cenario_b_casa_absorve.json`)

| Pergunta | Resposta | Campo |
| :-- | :-- | :-- |
| Taxa antes da comissão? | Não, a casa absorve | `deduct_card_fee_before_split = false` |
| Gorjeta | 100%, casa absorve a taxa | `deduct_card_fee_on_tips = false` |
| Débito / crédito / parcelado | 1,49% / 3,29% / 4,29% | 149 / 329 / 429 |
| Barbeiros | 60% / 55% / 50% serviço; produto 10% / 8% / 8% | `commission_bps` |
| Cadeira alugada (1 profissional) | valor fixo mensal, sem comissão | **fora da v1** |

**Ressalvas (o que impede o Go direto)**
1. Adquirente só em PDF → perguntar se o portal exporta CSV/Excel; se não, o OCR (fora da v1) vira requisito e muda o prazo.
2. Cadeira alugada não cabe em percentual; excluir esse profissional do cálculo ou aceitar que o motor só audite caixa/Pix para ele.
3. Com taxa absorvida pela casa, a parte da casa em gorjeta no cartão fica **negativa** (efeito esperado, precisa ser explicado ao dono).

**Decisão: Go com ressalva.** Prazo: confirmar formato da adquirente em até 3 dias antes de iniciar a Sprint 1 com dados reais.

---

## Cenário C — "O AppBarber já faz isso" (No-Go)

**Respostas que levam ao No-Go**
- A1: ~20 min; "o AppBarber fecha tudo".
- B1: comissão do AppBarber bate sempre com o que paga.
- B2–B3: taxa e pagamento misto tratados do jeito da casa.
- B4: não confere banco, mas "nunca tive problema".
- B5: nunca aconteceu.
- Não vê valor em auditar Pix/maquininha; não quer enviar arquivos.

**Decisão: No-Go** pelo critério do plano (AppBarber confiável + sem interesse em auditoria + recusa de arquivos). Registrar, agradecer e pivotar o primeiro cliente (ex.: salão, esteticista ou loja de varejo simples com `varejo_simples.json`).

---

## Como usar os cenários

1. **Ensaio:** peça para alguém (ou eu) fazer o dono do cenário A/B/C e treine o roteiro de 20 minutos.
2. **Testes do motor:** os perfis A e B rodam o pipeline nos dados sintéticos (ver `tests/test_perfis_hipoteticos.py`).
   Compare: no B a casa absorve a taxa (menos comissão paga em cartão, parte da casa menor); no A a taxa reduz a comissão do barbeiro.
3. **Priorização:** os pontos que mais podem quebrar o MVP real, em ordem:
   (a) adquirente só em PDF; (b) relatório do AppBarber por comanda e sem NSU; (c) OFX sem hora; (d) regras de comissão fora de percentual fixo.
