# Simulação do Gate 0 — ficha preenchida com dados FICTÍCIOS

> **SIMULAÇÃO.** Dono, barbearia, valores e decisões abaixo são inventados para ensaiar o processo.
> Não são informações de uma barbearia real. Os números vêm de `simulacao/RESULTADOS.md`, gerado pelo código.

**Dono fictício:** "Proprietário Simulado" · **Barbearia fictícia:** "Barbearia Exemplo" · **Sábado de referência:** 12/12/2026

## 1. Conversa de 20 minutos (simulada)

| Bloco | Resposta fictícia resumida |
| :-- | :-- |
| Como fecha | Gerente fecha sábado à noite em ~1h, com o relatório do AppBarber e um print do extrato do Pix. |
| Lacuna do AppBarber | Calcula comissão, mas não confere se o Pix caiu no banco. A taxa da maquininha é descontada depois da comissão. |
| Dor | Em um sábado, uma venda em Pix foi para a chave pessoal de um barbeiro e levou duas semanas para aparecer. |
| Muse | Usado para somar. Não cruza com o banco. |
| Decisão do critério | **Go**: dor clara, arquivos digitais, regras formalizáveis. |
| Compromisso | Entrega dos 5 arquivos em até 3 dias; sessão de devolutiva ao final do Shadow Mode. |

## 2. Arquivos do sábado (Gate 1)

Os 4 arquivos do sistema foram gerados em `demo_data/simulacao_ficticia/2026-12-12/` e lidos sem erro (30 comandas, 12 Pix, 21 registros da adquirente, 1 gaveta).
O 5º arquivo, o resumo do Muse, é `resumo_muse.csv`.

## 3. Topologia e contrato de comissões (simulados)

| Item | Resposta fictícia | Campo no perfil `profiles/exemplos/simulacao_contrato.json` |
| :-- | :-- | :-- |
| Maquininha | **Integrada**: AppBarber grava NSU | camada 1 do pareamento |
| Adquirente | CSV no portal (não PDF) | — |
| Taxa antes da comissão? | Sim | `deduct_card_fee_before_split = true` |
| Gorjeta | Não desconta taxa | `deduct_card_fee_on_tips = false` |
| Débito / crédito à vista / parcelado | 1,49% / 3,49% / 4,49% | 149 / 349 / 449 bps |
| Pix | Sem custo | 0 |
| Janela de conciliação | 30 minutos | `match_window_minutes = 30` |
| Comissão serviço / produto / gorjeta | PROF_01: 50/10/100 · PROF_02: 45/10/100 · PROF_03: 40/10/100 | `commission_bps` |
| Pagamento misto | Taxa rateada entre os itens pelo valor | motor já faz |
| Comanda cancelada | Sai da comissão | motor já faz |
| Vales | Anotados à mão; repasse pode ficar negativo | `vales_cents` na UI |
| Gaveta | Troco 100,00; reforço e sangria anotados no caderno; contagem final pelo dono | `movimentacao_gaveta.json` |

## 4. Gate 2 — recálculo vs contrato (simulado)

- Invariantes 1, 2 e 3: **OK** no sábado 12/12 e nos outros 3 sábados.
- Motor igual ao recálculo independente, centavo a centavo: **sim**.
- O pagamento que o dono fez no Muse bate com o contrato para PROF_01 e PROF_02. Para PROF_03, o Muse pagou **R$ 12,00 a mais**. Isso vira achado de auditoria, não bug do motor.

## 5. Shadow Mode e devolutiva (simulados)

- Sábado 12/12 processado lado a lado com o Muse.
- Divergências encontradas pelo motor: 5 tipos, todos plantados (`MISSING_SETTLEMENT`, `FEE_DISCREPANCY`, `DUPLICATE_SETTLEMENT`, `CANCELLED_SALE`, `EXPECTED_CASH_MISMATCH`). Nenhum plantado ficou sem detecção.
- Achado fora do plantado: no sábado 05/12, o motor marcou 2 `AMBIGUOUS_MATCH` de Pix. É um caso real da regra de ambiguidade, não erro de código. Na devolutiva, o dono resolveria cada um.
- Devolutiva: **simulada**. Não há depoimento real de dono.

## 6. Piloto de 4 semanas e Gate de Comercialização (simulado)

| Critério | Resultado na simulação |
| :-- | :-- |
| 4 fechamentos seguidos com 3 invariantes e recálculo corretos | **4/4** |
| Tempo de fechamento | **não medido**: a simulação não mede tempo real |
| Precisão validada pelo dono | **pendente**: exige revisão real |
| Faixa de mensalidade e renovação | **pendente**: decisão comercial, fora da simulação |

**Conclusão técnica:** o motor passa nos critérios de conservação e recálculo com dados fictícios.
**Conclusão de negócio:** não existe. Só um piloto real com a barbearia responde.

## Checklist de gate, com o que a simulação prova

- [x] Parsers leem os 4 arquivos sem erro (Gate 1, com dados fictícios)
- [x] Motor = recálculo independente (Gate 2, com dados fictícios)
- [x] Plantadas detectadas (Gate 3, com dados fictícios)
- [ ] Dono valida regras contratuais (depende de pessoa real)
- [ ] Shadow Mode com caso real (depende de pessoa real)
- [ ] Piloto de 4 semanas real (depende de pessoa real)
