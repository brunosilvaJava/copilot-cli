# Decisões de conciliação (branch `claude/decisoes-conciliacao`)

Contexto: o plano revisado (Claude Doc "Plano MVP Fechamento de Caixa (revisado)") e o código divergiam em dois pontos.
Estas decisões são minhas, tomadas a pedido, e podem ser revertidas. O dono do produto tem a palavra final.

## 1. `AMBIGUOUS_MATCH` — **mantido**

- O catálogo do plano revisado lista só cinco códigos e não cita este. O texto fala em "cinco códigos do plano original", mas a v2.0 tinha oito; a omissão parece resumo, não decisão.
- Sem a trava, cortes de mesmo valor (ex.: vários de R$ 45,00 em Pix) seriam pareados no chute, e um falso pareamento esconde divergência real. O próprio plano revisado lista "falso alarme" como risco; o falso *pareamento* é pior.
- Custo baixo: o motor só marca o grupo e deixa o dono confirmar.
- Também mantidos (código já testado, sem custo de remover): `DUPLICATE_SETTLEMENT`, `CANCELLED_SALE`, `EXPECTED_CASH_MISMATCH`. Sugestão: voltar esses quatro códigos ao catálogo do plano.

## 2. Tolerância da taxa — **5 centavos por liquidação, campo próprio**

- O plano revisado diz "mais de 5 centavos". Antes, o código reutilizava `amount_tolerance_cents` (1 centavo) para a taxa, o que geraria alarme por arredondamento da adquirente.
- Agora o perfil tem `fee_tolerance_cents` (padrão 5), separado de `amount_tolerance_cents` (pareamento de valor bruto, continua 1).
- Em conciliação por agregado (vários itens), a tolerância é 5 × número de liquidações do bloco.

## Continua em aberto (depende do arquivo real)

- ~~Relatório de caixa com "despesas": o motor não modela despesa.~~ **Feito** (branch `claude/despesa-no-caixa`): `DESPESA` é um tipo de movimentação que reduz o saldo esperado da gaveta. Despesa que saiu do caixa e não foi anotada aparece como falta de igual valor. `parse_cash_report` lê o relatório de caixa do AppBarber e o saldo final dele serve só de conferência (`diferenca_vs_sistema_cents`), sem criar código de divergência novo. A contagem física continua informada por quem fecha o caixa.
- ~~Extrato bancário em CSV: sem parser.~~ **Feito** (`parse_bank_csv`, branch `claude/parser-extrato-csv`): aceita cabeçalhos variados, linhas de abertura, sinal por `D/C`, sufixo `C`/`D` ou valor negativo. Sem hora na data, o pareamento usa só o dia e vendas de mesmo valor viram `AMBIGUOUS_MATCH`.
- ~~Relatório de atendimentos do AppBarber: sem parser.~~ **Feito** (`parse_appointments_wide`, branch `claude/parser-atendimentos`; `parse_operational_report` detecta o formato). O layout é um palpite: confirmar com o arquivo real.
- Relatório de comissões do AppBarber: sem parser (serve só para comparar com o contrato, como achado de auditoria).
- `PAYMENT_METHOD_SWAP`: o plano revisado exige um atendimento de valor X no AppBarber; o código já exige uma venda não conciliada de valor X, o que equivale.

## Confirmação manual de `AMBIGUOUS_MATCH` (branch `claude/confirmacao-manual`)

- O gestor escolhe, para cada venda de um grupo ambíguo, qual recebimento é o dela. O motor aplica os vínculos **antes** da camada 3: confirmar um par muitas vezes deixa o resto 1×1, que fecha sozinho.
- Vínculo inválido é ignorado e a tela avisa o motivo (referência inexistente, venda já conciliada, liquidação já usada, forma de pagamento incompatível, valores diferentes). O gestor pode escolher pares cruzados.
- O vínculo manual continua passando pela checagem de taxa (`FEE_DISCREPANCY`) e pelas 3 invariantes.
- A comissão não depende do pareamento: confirmar ou não nunca muda o repasse.
- Os vínculos ficam só na sessão da tela (somem ao carregar novos dados), podem ser desfeitos e têm CSV de registro. **Não são gravados em disco**: se a tela for recarregada, é preciso confirmar de novo.
- O histórico do banco (que pode ter nome de cliente) aparece só nessa tela local e nunca entra no payload do LLM.
