# Resultados da simulação (dados FICTÍCIOS)

> Todos os dados e as 'respostas do dono' são gerados por código (seed = dia do mês). Nada aqui representa barbearia real. Serve para ensaiar o Gate 0 e os Gates 1 a 4.

## Gate 1 — leitura dos arquivos (sábado 12/12)

| Arquivo | Resultado | Detalhe |
| :-- | :-- | :-- |
| relatorio_sistema.csv | OK | 30 registros lidos |
| extrato_pix.ofx | OK | 12 registros lidos |
| relatorio_adquirente.csv | OK | 21 registros lidos |
| movimentacao_gaveta.json | OK | 1 registros lidos |

## Gate 2 — recálculo vs contrato (sábado 12/12)

- Invariantes 1/2/3: **OK**
- Motor = recálculo independente, centavo a centavo: **sim**

| Profissional | Comissão pelo contrato | Pago pelo Muse (simulado) | Muse − contrato | Leitura |
| :-- | --: | --: | --: | :-- |
| PROF_01 | R$ 261,20 | R$ 261,20 | R$ 0,00 | bate |
| PROF_02 | R$ 465,91 | R$ 465,91 | R$ 0,00 | bate |
| PROF_03 | R$ 115,64 | R$ 127,64 | R$ 12,00 | achado de auditoria: pagamento histórico diferente do contrato |

## Divergências do sábado 12/12

| Código | Quantidade | Plantada? |
| :-- | --: | :-- |
| CANCELLED_SALE | 1 | sim |
| DUPLICATE_SETTLEMENT | 1 | sim |
| EXPECTED_CASH_MISMATCH | 1 | sim |
| FEE_DISCREPANCY | 1 | sim |
| MISSING_SETTLEMENT | 1 | sim |

Plantadas não detectadas: **nenhuma**

## Piloto — 4 sábados seguidos

| Data | Comandas | Invariantes | Motor = recálculo | Comissões | Divergências |
| :-- | --: | :-- | :-- | --: | :-- |
| 2026-12-05 | 30 | OK | sim | R$ 763,80 | AMBIGUOUS_MATCH×2 |
| 2026-12-12 | 30 | OK | sim | R$ 842,75 | CANCELLED_SALE×1, DUPLICATE_SETTLEMENT×1, EXPECTED_CASH_MISMATCH×1, FEE_DISCREPANCY×1, MISSING_SETTLEMENT×1 |
| 2026-12-19 | 30 | OK | sim | R$ 838,56 | - |
| 2026-12-26 | 30 | OK | sim | R$ 776,08 | - |

## Critérios do Gate de Comercialização

- 4 fechamentos com as 3 invariantes e recálculo corretos: **4/4**
- Tempo de fechamento: **não medido** (simulação não mede tempo real)
- Precisão validada pelo dono: **pendente** (depende de revisão real com o dono)
- Preço e renovação: **pendente** (decisão do dono, fora da simulação)
