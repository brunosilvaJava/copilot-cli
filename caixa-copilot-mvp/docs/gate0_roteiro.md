# Gate 0 — Roteiro de conversa (20 min) e ficha de coleta

Objetivo: decidir **Go/No-Go** antes de investir mais código e obter os arquivos reais de **1 sábado já fechado**.
Duração total do Gate 0: 2–4 h (20 min de conversa + preparo + análise dos arquivos).

## 0. Antes da conversa (15 min)

- [ ] Imprimir/abrir esta ficha e a seção 3 do plano.
- [ ] Ter à mão o app rodando com o cenário "Sábado com divergências plantadas" (`streamlit run ui/app.py`) para mostrar em 2 minutos.
- [ ] Levar o termo de confidencialidade (seção 7). Definir como os arquivos chegam: pen drive, e-mail do próprio dono ou pasta compartilhada que ele controle.
- [ ] Escolher o sábado: **o mais recente já fechado**, de preferência um que tenha dado trabalho ou diferença.

## 1. Roteiro (20 min)

| Min | Bloco | O que fazer |
| :-- | :-- | :-- |
| 0–2 | Abertura | Explicar o objetivo: "conferir o fechamento do sábado (sistema × banco × maquininha) e calcular o repasse de cada barbeiro, sem mexer no que você já usa". Dizer que **não é obrigatório continuar** depois. |
| 2–6 | Como fecha hoje | Perguntas A1–A6. Ouvir; anotar o passo a passo e o tempo gasto. |
| 6–11 | Dores e lacuna do AppBarber | Perguntas B1–B5. Ver na tela, se possível, o relatório que ele exporta. |
| 11–16 | Regras de comissão e caixa | Preencher a tabela da seção 4 junto com ele. É o bloco mais importante. |
| 16–18 | Mostrar o MVP | 2 minutos no cenário sintético: semáforo, fila de divergências, extrato do barbeiro. Perguntar: "isso responderia suas dúvidas?" |
| 18–20 | Compromissos | Combinar entrega dos arquivos, data da devolutiva e termo (seção 7). |

### A — Como fecha hoje
- A1. Quem fecha o caixa, em que dia e hora, e quanto tempo leva?
- A2. Quais telas/relatórios usa no AppBarber? (nome exato de cada um)
- A3. Usa o Muse (ou outra ferramenta) para conferir? O que ele entrega que ajuda e o que não ajuda?
- A4. Como confere Pix: abre o extrato do banco e marca um a um?
- A5. Como confere cartão: relatório do app da maquininha ou só olha o total?
- A6. Já teve diferença de caixa que levou dias para achar? Quanto foi, mais ou menos?

### B — Lacuna do AppBarber
- B1. O AppBarber calcula a comissão por barbeiro? Bate com o que você paga? Se não bate, por quê?
- B2. Ele desconta a taxa da maquininha antes ou depois de calcular a comissão?
- B3. Ele separa serviço, produto e gorjeta? E pagamento misto (parte Pix, parte cartão)?
- B4. Ele mostra se o Pix/cartão lançado realmente caiu no banco/maquininha?
- B5. Já aconteceu de cliente pagar no Pix pessoal do barbeiro, ou de lançarem a forma de pagamento errada?

> **Sinal de No-Go:** o AppBarber já fecha comissão e caixa de forma confiável **e** o dono não vê valor em auditar banco/maquininha. Se isso ocorrer, encerre com cordialidade e pivote o cliente.

## 2. Ficha de coleta — arquivos do sábado

Data do sábado: ____/____/______

| # | Arquivo | Formato desejado | Recebido | O que confirmar ao receber |
| :-- | :-- | :-- | :-- | :-- |
| 1 | AppBarber: **Relatório de Comissões** por profissional (serviços, produtos, gorjetas, comissão/repasse calculado pelo sistema) | CSV ou Excel, original | [ ] | Período = o sábado; nome do menu de origem; se a comissão já desconta taxa |
| 2 | AppBarber: **Relatório de Caixa / Movimentações** (saldo inicial, entradas, suprimentos/reforços, sangrias e despesas, saldo final) | CSV ou Excel, original | [ ] | Se "despesas" existe como linha separada (o motor ainda não modela despesas) |
| 3 | AppBarber: **Detalhamento de atendimentos / comandas** (profissional, itens, valores, forma de pagamento, cancelamentos e estornos) | CSV ou Excel, original | [ ] | Forma de pagamento usa PIX, DINHEIRO, DEBITO, CREDITO_AVISTA ou parcelado? Tem NSU? |
| 4 | Extrato bancário do dia (Pix) | OFX (preferido) ou CSV | [ ] | Banco: ________. Se vier só CSV, o parser ainda não existe |
| 5 | Relatório da maquininha / adquirente do dia (bruto, taxa, líquido, modalidade, NSU quando houver) | CSV, Excel ou resumo do dia | [ ] | Adquirente: ________. Integrada (tem NSU) ou avulsa? |
| 6 | Fechamento do Muse ou anotação manual do dia | Print, PDF ou planilha | [ ] | Usado só como comparativo lado a lado. **Não é gabarito** (o gabarito é o contrato) |

Como a documentação pública do AppBarber não lista nomes fixos de menus, peça ao dono que baixe os arquivos no painel web e envie as exportações originais, sem editar as planilhas.

**Se algum item só existe em papel (filipeta) ou em foto:** registrar aqui. OCR está fora da v1; vale perguntar se a adquirente permite exportar o relatório digital.

### Verificações técnicas dos arquivos (fazer na análise, depois da conversa)
- [ ] Cabeçalhos e delimitador do CSV (`;` ou `,`), encoding, decimal com vírgula?
- [ ] O relatório do AppBarber tem uma linha por item ou por comanda? Tem pagamento misto em linhas separadas?
- [ ] Existe coluna de **NSU / autorização** no AppBarber? → (ver seção 3)
- [ ] O OFX traz FITID e horário (DTPOSTED com hora)? Sem hora, a janela de 30 min não funciona.
- [ ] A soma de cada arquivo bate com o total que o dono informa para o dia?

## 3. Topologia da maquininha

Marcar uma:
- [ ] **Integrada**: o AppBarber registra NSU/autorização de cada cartão → pareamento forte (camada 1).
- [ ] **Avulsa**: o AppBarber só registra a forma de pagamento → conciliação por agregado de modalidade/dia (camada 2) e por valor+janela (camada 3).
- [ ] **Mista / não sei**: pedir um exemplo de comanda de cartão e olhar se aparece um número de autorização.

Anotar também: adquirente(s) usada(s), se há **antecipação** de recebíveis e se o crédito parcelado cai de uma vez ou parcela a parcela (muda como o `net_cents` aparece no relatório).

## 4. Contrato de comissões (preencher com o dono)

Cada resposta vira um campo do perfil `profiles/barbearia.json`.

| Pergunta | Resposta | Campo do perfil |
| :-- | :-- | :-- |
| Taxa da maquininha: é descontada **antes** de calcular a comissão do barbeiro, ou a casa absorve? | | `deduct_card_fee_before_split` |
| Gorjeta no cartão: a taxa sai da gorjeta ou a casa absorve? | | `deduct_card_fee_on_tips` |
| Taxa de **débito** (%) | | `payment_fees_bps.DEBITO` (% × 100) |
| Taxa de **crédito à vista** (%) | | `payment_fees_bps.CREDITO_AVISTA` |
| Taxa de **crédito parcelado** (%) | | `payment_fees_bps.CREDITO_PARCELADO` |
| Pix tem custo? (tarifa do banco) | | `payment_fees_bps.PIX` |
| Tolerância aceita nas diferenças (centavos) | | `amount_tolerance_cents` |
| Em quantos minutos, no máximo, um Pix cai depois do atendimento? | | `match_window_minutes` |

Percentuais por profissional (uma linha por barbeiro; usar o código do relatório, não só o nome):

| Profissional (código no AppBarber) | Serviço (%) | Produto (%) | Gorjeta (%) | Observação (piso, aluguel de cadeira, tabela por faixa?) |
| :-- | :-- | :-- | :-- | :-- |
| | | | | |
| | | | | |
| | | | | |

Perguntas adicionais:
- Pagamento misto: como a taxa é dividida entre os itens? (O motor rateia proporcionalmente ao valor do item.)
- Comanda cancelada/estornada depois de paga: some da comissão? Quem absorve a taxa já cobrada?
- Vales/adiantamentos: como são anotados e descontados? Podem deixar o repasse negativo?
- Existem regras que **não** cabem em percentual fixo (bônus de meta, comissão escalonada, cadeira alugada)? → anotar; ficam **fora da v1**.
- Gaveta: quanto fica de troco inicial? Como registra reforço e sangria? Quem conta o dinheiro no fim?

## 5. Critérios de decisão (preencher ao final)

| Critério | Atende? |
| :-- | :-- |
| Dono entregou (ou se comprometeu a entregar em até 3 dias) os 5 arquivos do sábado | [ ] |
| Há uma lacuna real no AppBarber (conferência cruzada ou regra de comissão/taxa) | [ ] |
| Topologia da maquininha identificada (seção 3) | [ ] |
| Regras de comissão formalizadas (seção 4), com pelo menos os percentuais de todos os barbeiros | [ ] |
| Dono aceita sessão de devolutiva ao final da Sprint 4, comparando com o Muse | [ ] |
| Arquivos são digitais (sem depender de OCR) | [ ] |

- **Go:** todos marcados.
- **Go com ressalva:** só faltam arquivos/regras que ele prometeu enviar; ajustar prazo.
- **No-Go:** não há lacuna real, ou o dono recusa fornecer ao menos 1 dia de arquivos digitais. Pivotar o primeiro cliente.

## 6. Depois da conversa (1–3 h)

1. Rodar os parsers nos arquivos reais (`parse_system_report`, `parse_ofx`, `parse_acquirer_report`). **Gate 1:** zero erro de encoding, vírgula decimal ou perda de centavos. Onde falhar, ajustar o parser ao formato real.
2. Atualizar `profiles/barbearia.json` com os dados da seção 4 (percentuais por profissional entram em `commission_bps`, chave = código do profissional).
3. Recalcular o repasse do sábado com o motor e comparar com o que o dono pagou. **O contrato é o gabarito, não o pagamento histórico**: diferenças viram achados de auditoria, não bugs.
4. Rodar a conciliação e listar o que aparece em cada código de divergência; separar "furo real da operação" de "falso alarme do motor" com o dono na devolutiva.
5. Criar uma cópia **anonimizada** dos arquivos (sem nome de cliente, CPF, chave Pix, MEMO) para usar em testes e `demo_data/`. Os originais ficam fora do repositório.

## 7. Termo simples de confidencialidade e finalidade (modelo)

> Eu, ______________________, responsável pela barbearia ______________________, autorizo o uso dos arquivos
> de fechamento do dia ____/____/______ **exclusivamente** para testar uma ferramenta de conferência de caixa
> e cálculo de repasses. Os arquivos serão tratados apenas no computador do desenvolvedor, não serão
> enviados a terceiros e qualquer texto enviado a modelo de linguagem externo será anonimizado (sem nomes, CPFs,
> chaves Pix ou descrições). Os arquivos originais serão apagados em até 30 dias após o fim do teste, ou antes, se
> eu pedir. Não há compromisso de contratação.
>
> Data: ____/____/______  Assinatura: ______________________

Antes de enviar, pedir ao dono que **não** inclua dados de clientes além do necessário (o extrato do banco costuma trazer nomes: avisar que eles serão descartados).

## 8. Registro de resultado do Gate 0

- Data da conversa: ________  Decisão: [ ] Go  [ ] Go com ressalva  [ ] No-Go
- Maior dor relatada (nas palavras do dono): ______________________________________
- Tempo gasto hoje no fechamento: ________  Diferença típica de caixa: ________
- Faixa de preço mencionada, se surgiu: ________
- Próximos passos e datas: ______________________________________
