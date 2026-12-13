# Arquivos fictícios para as decisões em aberto

> **FICTÍCIO.** Gerados por código (`caixa_mvp.simulacao.write_open_items`) a partir do sábado simulado de 12/12/2026.
> Os formatos são **palpites**: o AppBarber e os bancos reais podem ser diferentes. Não há parser para estes arquivos ainda.

| Arquivo | Decisão em aberto | O que ele ensaia |
| :-- | :-- | :-- |
| `appbarber_relatorio_caixa.csv` | Despesas no caixa | Linha `DESPESA` (R$ 35,00). O motor não modela despesa: a gaveta fecharia com diferença. |
| `extrato_banco_com_hora.csv` | Extrato em CSV | Créditos e débitos (`D/C`), data **com hora**, acentos em cp1252. Débitos não são vendas. |
| `extrato_banco_sem_hora.csv` | Extrato em CSV | Só a data. A janela de 30 min não funciona: Pix de mesmo valor viram ambíguos. |
| `appbarber_relatorio_comissoes.csv` | Relatório de comissões | Comissão do "sistema" calculada **sobre o bruto**, diferente do contrato (taxa antes). A diferença é achado de auditoria. |
| `appbarber_atendimentos.csv` / `.xlsx` | Relatório de atendimentos | Formato "largo": pagamento só na primeira linha da comanda, até 2 formas por linha, situação em português. |
