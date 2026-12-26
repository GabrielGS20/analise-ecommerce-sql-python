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

## 9. Fase 1: o que você precisa saber defender

A Fase 1 preparou a base do modelo de previsão de atraso
(`features_pedido`: 96.476 pedidos entregues, 7.827 atrasados).
Quatro decisões são as que um entrevistador técnico vai sondar:

- **O que é vazamento de dados (leakage) — e como foi evitado:**
  leakage é quando o modelo usa, como variável, algo que só existe
  *depois* do resultado que ele tenta prever. Aqui, a nota do
  cliente e a duração real da entrega preveriam o atraso
  perfeitamente — porque são consequência dele. Por isso a tabela
  de features só tem o que era conhecido **antes** da entrega
  (preço, frete, peso, distância, prazo **prometido**...). A data
  de entrega real só serve para montar o alvo `atrasado`. Se
  perguntarem "por que não usou a nota?", essa é a resposta.
- **Por que a geolocalização usa mediana e não média:** o arquivo
  original tem dezenas de coordenadas por CEP (até 1.146), com
  pontos errados. A média é arrastada por esses outliers; a
  mediana não. Bônus: 8 prefixos têm coordenadas fora do Brasil no
  arquivo original — defeito conhecido da base, documentado, que
  afeta só 4 pedidos.
- **Regra de agregação de pedidos com vários vendedores:** um
  pedido pode ter itens de vendedores diferentes (1.278 casos).
  A distância da tabela é a **média** (e o máximo) das distâncias
  de cada vendedor distinto até o cliente, e o "vendedor
  principal" — usado no `mesmo_estado` — é o de maior valor em
  itens. Toda feature precisou de uma regra assim, porque o modelo
  enxerga 1 linha por pedido, não por item.
- **Por que só pedidos entregues:** sem data de entrega real não
  existe alvo (não dá para saber se atrasou). Incluir pedido
  cancelado/em trânsito obrigaria a inventar o rótulo. E o número
  fecha a conta: são 96.478 por status `delivered`, mas 8 não têm
  data de entrega e 6 cancelados têm — 96.478 − 8 + 6 = **96.476**.
  Saber explicar essa diferença de 2 mostra que você conferiu os
  dados em vez de aceitar o primeiro número.

## 10. Fase 2: o que você precisa saber defender

A EDA (`notebooks/01_eda.ipynb`) testou hipóteses sobre o atraso
antes de qualquer modelo. Os 3 achados que importam:

- **O atraso é geográfico — esse é o achado nº 1.** Estado do
  cliente: AL 23,93%, MA 19,67% contra SP 5,89% e PR 5,00%
  (mínimo de 100 pedidos por estado). Mesmo estado
  (vendedor = cliente) atrasa 6,06%; interestadual, 9,27%.
  Se perguntarem "qual o maior fator de atraso?", é a geografia
  da rota — não a categoria do produto (que varia só de 5,43% a
  9,87% e teve a hipótese "produto pesado atrasa mais" refutada).
- **Atraso derruba a nota; frete caro, não.** Nota média 4,29
  (no prazo) x 2,57 (atrasado): queda de 1,73 ponto. A nota por
  faixa de frete/preço é plana (4,20 → 4,11). Essa é a frase de
  negócio da entrevista: "o cliente tolera frete caro; o que ele
  não tolera é atraso — por isso prever atraso é prever
  insatisfação". E a nota entra na EDA só como **desfecho**:
  usá-la como feature do modelo seria leakage (seção 9).
- **Prazo prometido tem relação inversa com o atraso — e você
  sabe explicar por quê.** Prazo até 10 dias atrasa 17,30%;
  prazo > 40 dias, 2,46% (Spearman −0,047). Não é erro: o prazo
  já embute a dificuldade da rota. Prazo folgado raramente
  estoura; prazo curto é promessa agressiva. Entrevistador gosta
  de testar se você decora o sinal ou entende o mecanismo.

E os 3 tratamentos que podem ser sondados:

- **Volumes mínimos (100/estado, 500/categoria):** sem corte,
  um estado com 20 pedidos e 5 atrasos "teria 25%" sem
  significar nada. Taxa sem volume é ruído.
- **Exclusão dos > 4.500 km (só 4 pedidos):** são as
  coordenadas erradas do arquivo original (seção 9). Foram
  excluídos só da análise de distância, contados e declarados —
  dado ruim se documenta e se isola, não se apaga em silêncio.
  Os 476 sem distância (CEP sem geo) saem pela mesma razão:
  não há o que analisar.
- **Avaliação mais recente por pedido:** 547 pedidos têm mais
  de uma avaliação; a última é a que reflete a experiência
  final do cliente. Usar a média ou a primeira misturaria
  momentos diferentes da mesma compra.

Fecho da EDA para a Fase 3: nenhuma correlação individual passa
de |0,06| (a maior é distância, +0,059). Não prometa "acurácia
de 95%": prometa **ranking de risco** — separar os pedidos com
mais chance de atrasar dos demais, combinando os sinais fracos.

## 11. Fase 3: o que você precisa saber defender

O modelo prevê atraso no momento da compra, treinado sobre a
`features_pedido` (`src/treinar_modelo.py`, notebook
`notebooks/02_modelo_atraso.ipynb`). Os pontos que um
entrevistador técnico vai sondar:

- **Por que divisão temporal, e não aleatória?** Porque o uso
  real é treinar no passado e prever o futuro. Embaralhar
  mistura 2018 no treino para "prever" 2017 — vazamento de
  futuro que infla a métrica. Treino ≤ 2017 (43.698 pedidos,
  6,60% de atraso); teste = 2018 (52.778; 9,37%). A taxa subiu
  entre os anos: divisão aleatória esconderia essa mudança de
  regime, a temporal expõe.
- **Por que acurácia não serve aqui?** Com ~8% de positivos,
  prever "nunca atrasa" acerta 90,6% no teste — e tem recall
  zero. A baseline está na tabela justamente para expor isso.
  Acurácia alta em base desbalanceada é armadilha, não mérito.
- **O que é PR-AUC (e por que ele escolheu o modelo)?** É a
  área sob a curva precisão × recall varrendo todos os
  limiares. A baseline dela é a prevalência (0,094 no teste):
  qualquer modelo abaixo disso é pior que o chute. O vencedor,
  HistGradientBoosting, fez 0,172 — quase o dobro da baseline.
  ROC-AUC dele: 0,670 (0,5 = aleatório, 1,0 = perfeito).
- **O que o ranking de risco significa pro negócio?** Ordenando
  o teste pela probabilidade prevista, os 10% de maior risco
  concentram 22,7% de todos os atrasos reais (lift 2,27× sobre
  o aleatório); os 20% concentram 36,3%. Uso prático: priorizar
  acompanhamento/expedição desse topo — não bloquear pedido
  individual, porque a precisão no limiar 0,5 é baixa (~0,17).
  O modelo é uma fila de prioridade, não um oráculo.
- **As variáveis que mandam — e a história delas:**
  `prazo_prometido_dias` em 1º (é a relação inversa da Fase 2:
  prazo curto é promessa agressiva, prazo folgado já embute a
  dificuldade da rota), `estado_cliente` em 2º (atraso é
  geográfico: AL 23,93% × SP 5,89%), depois `mes_compra`
  (sazonalidade/crescimento — cite com cautela), distância
  média e peso total.
- **Tratamentos que podem ser sondados:** distância > 4.500 km
  virou ausente (coordenada errada da Fase 1; impossível no
  Brasil) em vez de apagar o pedido; distância ausente tem flag
  própria + mediana do treino; imputação/encoding/escala
  ajustados **só no treino**, dentro do Pipeline — ajustar no
  conjunto todo seria outro vazamento, mais sutil.
- **O detalhe do Random Forest:** recall zero no limiar 0,5
  (as probabilidades dele nunca chegam a 0,5), mas ranking
  razoável (18,4% no top 10%). Mostra que limiar padrão é
  arbitrário e que probabilidade mal calibrada não invalida
  ranking — e que você sabe a diferença.
- **Limitações, sem medo de falar:** ROC-AUC 0,67 é modesto
  porque os sinais individuais são fracos (Fase 2: |correlação|
  ≤ 0,06) e o dataset não tem estoque, transportadora nem
  clima. Quem prometer 95% nesse problema vazou dado. O
  artefato é o Pipeline completo salvo em
  `models/modelo_atraso.joblib` — é ele que a Fase 5 carrega.
