# Guia do projeto — para estudar e defender em entrevista

Explicação curta de cada parte do projeto: o que faz, por que faz e os
conceitos por trás. Leia na ordem.

## 1. A ideia geral (o "pitch" de 30 segundos)

"Peguei os dados públicos de um e-commerce brasileiro de verdade, com quase
100 mil pedidos, carreguei tudo num banco de dados que eu modelei, respondi
perguntas de negócio com SQL e montei um dashboard com os resultados.
O principal achado: pedido que atrasa tem nota média 2,27, contra 4,29 do
pedido que chega no prazo — ou seja, logística é o maior fator de satisfação."

## 2. Os dados (dataset Olist)

- São 9 arquivos CSV de um marketplace real (2016–2018): pedidos, itens,
  pagamentos, avaliações, clientes, produtos, vendedores, geolocalização e
  uma tabela de tradução de categorias.
- Usei 7 deles. A geolocalização (1 milhão de linhas de CEP) ficou de fora
  porque nenhuma pergunta da análise precisava dela — saber **cortar escopo**
  é parte do trabalho.
- Conceito: **dataset público e anonimizado** — nenhum dado pessoal real.

## 3. `sql/schema.sql` — a modelagem

- Define as 7 tabelas com tipos, **chave primária** (identifica cada linha)
  e **chave estrangeira** (liga as tabelas: item → pedido, pedido → cliente).
- Separação em **dimensões** (clientes, produtos, vendedores — "quem/o quê")
  e **fatos** (pedidos, itens, pagamentos, avaliações — "o que aconteceu").
  É o embrião de um modelo dimensional, o mesmo raciocínio de um Data Warehouse.
- **Índices** nas colunas mais usadas em filtros e junções, para as consultas
  rodarem rápido.
- Detalhe: datas ficam em texto ISO (`AAAA-MM-DD`), formato que o SQLite
  entende nas funções de data.

## 4. `src/etl.py` — a carga (ETL)

- **E**xtract: lê os CSVs com Pandas.
- **T**ransform: renomeia as colunas para português, cruza produtos com a
  tabela de tradução de categorias (um `merge`, que é o JOIN do Pandas) e
  seleciona só as colunas úteis.
- **L**oad: executa o `schema.sql` e grava cada DataFrame na sua tabela com
  `to_sql`, na ordem certa (dimensões antes dos fatos, por causa das chaves).
- O banco gerado é o arquivo `data/olist.db` (SQLite: banco inteiro num
  arquivo só, sem servidor — ideal para projeto local).

## 5. `sql/consultas.sql` — as 11 perguntas e respostas

| # | Pergunta | Conceitos SQL |
|---|---|---|
| Q1 | Receita e pedidos por mês | `strftime` para agrupar por mês, `SUM`, `COUNT DISTINCT` |
| Q2 | Ticket médio mensal | divisão de agregados (receita ÷ pedidos) |
| Q3 | Top 10 categorias por receita | `JOIN` com produtos, `LEFT JOIN` p/ não perder itens sem categoria, `LIMIT` |
| Q4 | Receita por estado | `JOIN` em cadeia (pedido → cliente → itens) |
| Q5 | Formas de pagamento | agregação por tipo, `AVG` de valor e parcelas |
| Q6 | Nota: no prazo x atrasado | `CASE WHEN` criando uma classificação, comparação de datas |
| Q7 | Dias médios de entrega por estado | `julianday` para subtrair datas, `HAVING` p/ filtrar grupos |
| Q8 | Clientes recorrentes | **subconsulta** e agrupar por `customer_unique_id` (a pessoa, não o cadastro do pedido) |
| Q9 | Top 10 vendedores | `JOIN` com vendedores, ordenação por receita |
| Q10 | Pedidos por status | percentual com subconsulta escalar no `SELECT` |
| Q11 | Peso do frete por categoria | `SUM(frete)/SUM(preco)` como percentual, `HAVING` p/ exigir volume mínimo (100 pedidos) e não distorcer o ranking |

Pergunta clássica de entrevista: **"por que `customer_unique_id` e não
`customer_id`?"** — porque cada pedido gera um `customer_id` novo; quem
identifica a **pessoa** é o `customer_unique_id`. Sem isso, a recorrência
pareceria zero.

Outra: **"por que a receita considera só pedidos `delivered`?"** — porque
pedido cancelado/não entregue não é venda realizada; somar tudo inflaria
o resultado. Definir a métrica antes de calcular é decisão de negócio.

## 6. `src/analise.py` — automação e dashboard

- Lê o próprio arquivo `consultas.sql` (separa os blocos `-- Qn:` com
  expressão regular), executa cada consulta no banco e guarda os resultados.
- Salva tudo em `output/resumo_resultados.md` — auditoria rápida dos números.
- Gera 7 gráficos com **Plotly** (receita mensal, ticket médio, categorias,
  estados, pagamentos, nota x atraso, tempo de entrega por estado) e monta o
  `dashboard.html` com KPIs no topo. O HTML é **autocontido**: a biblioteca
  do Plotly vai embutida no arquivo, então abre em qualquer navegador,
  sem servidor e sem internet.

## 7. Os 3 achados para citar em entrevista

1. **Logística = satisfação:** nota 4,29 (no prazo) x 2,27 (atrasado).
2. **Concentração geográfica:** SP = 38,3% da receita e entrega em 8,8 dias;
   Amazonas espera 26,4 dias em média.
3. **Retenção fraca:** só 3,12% dos clientes voltam a comprar — o negócio
   vive de aquisição, não de recompra.

## 8. Se perguntarem "o que faria diferente / próximos passos"

- Cruzar preço com frete para falar de **margem**, não só receita.
- Análise de **coorte** para entender a recompra ao longo dos meses.
- Migrar para **PostgreSQL** e agendar a atualização automática do dashboard.
