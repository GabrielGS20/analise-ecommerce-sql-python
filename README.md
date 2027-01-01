# Análise de E-commerce Brasileiro com SQL + Python

[![CI](https://github.com/GabrielGS20/analise-ecommerce-sql-python/actions/workflows/ci.yml/badge.svg)](https://github.com/GabrielGS20/analise-ecommerce-sql-python/actions/workflows/ci.yml)

Projeto de portfólio de análise de dados ponta a ponta: carga de dados reais de
e-commerce brasileiro para um banco **SQLite**, **11 consultas analíticas em SQL**
e um **dashboard interativo em HTML** gerado com Python (Pandas + Plotly).

## Objetivo

Responder, com dados, perguntas clássicas de um negócio de e-commerce:

- Como a receita evolui ao longo do tempo? Qual o ticket médio?
- Quais categorias e estados mais geram receita?
- Como os clientes pagam?
- **Atraso de entrega afeta a satisfação do cliente?**
- Os clientes voltam a comprar?

## Dataset

**Brazilian E-Commerce Public Dataset by Olist** (Kaggle) — dados reais de
~100 mil pedidos feitos no marketplace da Olist entre 2016 e 2018, com clientes,
itens, pagamentos, avaliações, produtos e vendedores.

Fonte: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce

| Tabela no banco | Linhas |
|---|---|
| pedidos | 99.441 |
| itens_pedido | 112.650 |
| pagamentos | 103.886 |
| clientes | 99.441 |
| avaliacoes | 99.224 |
| produtos | 32.951 |
| vendedores | 3.095 |

> A tabela de geolocalização do dataset original (1.000.163 linhas de CEP/coordenadas)
> não entra no escopo desta análise.

## Tecnologias

- **SQL (SQLite)** — modelagem do banco, chaves primárias/estrangeiras, índices e consultas analíticas com `JOIN`, `GROUP BY`, `CASE`, subconsultas, `strftime` e `julianday`
- **Python 3** — ETL e análise
- **Pandas** — leitura/limpeza dos CSVs e carga no banco
- **Plotly** — gráficos e dashboard HTML autocontido
- **sqlite3** (biblioteca padrão do Python) — acesso ao banco, sem servidor

## Estrutura do projeto

```
projeto-dados-sql-python/
├── README.md
├── requirements.txt
├── requirements-nlp.txt    # Fase 8: ambiente separado de NLP (venv próprio)
├── dashboard.html          # dashboard gerado (abrir no navegador)
├── data/                   # CSVs brutos e o banco olist.db (gerado)
│   └── processed/          # features_pedido.csv (Fase 1), vendedores_segmentados.csv (Fase 4) e agregados leves do app (Fase 5)
├── sql/
│   ├── schema.sql          # criação das tabelas, chaves e índices
│   ├── consultas.sql       # 11 consultas analíticas comentadas
│   └── consultas_avancadas.sql  # Fase 1: CTEs e window functions (QA1-QA3)
├── src/
│   ├── db.py               # Fase 1: camada de acesso a dados (conexão)
│   ├── etl.py              # CSVs -> SQLite (+ geo_prefixo, via geo.py)
│   ├── analise.py          # executa as consultas e gera o dashboard
│   ├── geo.py              # Fase 1: geolocalização por prefixo de CEP
│   ├── features.py         # Fase 1: gera a tabela features_pedido
│   ├── treinar_modelo.py   # Fase 3: treina/avalia o modelo de atraso
│   ├── gerar_agregados_app.py  # Fase 5: gera os agregados leves que o app lê
│   ├── texto.py            # Fase 8: utilidades de texto (limpeza, normalização, máscara de PII)
│   ├── exportar_rotulos.py # Fase 8: consolida os rótulos manuais (só ids + tema, sem texto)
│   └── classificar_avaliacoes.py  # Fase 8: duelo de classificadores de temas + agregados da aba Voz do cliente
├── models/                 # Fase 3: modelo_atraso.joblib + metricas_modelo.json
├── notebooks/              # Fases 2-4: EDA, modelo, previsão e segmentação (ver README da pasta)
├── app/                    # Fase 5: dashboard Streamlit + simulador (ver README da pasta)
└── output/
    ├── resumo_resultados.md      # resultado de todas as consultas em tabelas
    ├── eda_achados.md            # Fase 2: achados da EDA
    ├── modelo_resultados.md      # Fase 3: métricas do modelo de atraso
    ├── previsao_resultados.md    # Fase 4: backtest e previsão de demanda
    ├── segmentacao_resultados.md # Fase 4: clusters de vendedores
    └── voz_cliente_resultados.md # Fase 8: duelo de NLP, distribuição de temas e limitações
```

## Como rodar

Pré-requisitos: Python 3.10+ e os CSVs do dataset na pasta `data/`
(download no Kaggle, link acima — os arquivos `olist_*.csv` e
`product_category_name_translation.csv`).

```bash
# 1. Instalar as dependências
pip install -r requirements.txt

# 2. Criar o banco e carregar os dados
python src/etl.py

# 3. Executar as consultas e gerar o dashboard
python src/analise.py

# 4. Abrir o dashboard
#    arquivo dashboard.html, na raiz do projeto (duplo clique ou navegador)
```

## Principais resultados

Números obtidos executando o pipeline sobre o dataset completo:

- **Receita de R$ 13,22 milhões** em **96.478 pedidos entregues**, com
  **ticket médio de R$ 137,04**.
- **Atraso de entrega derruba a nota do cliente:** pedidos entregues no prazo têm
  nota média **4,29**; os atrasados, **2,27** (89.944 x 6.409 avaliações).
- **São Paulo concentra 38,3% da receita** (R$ 5,07 milhões, 40.501 pedidos) e tem
  o **menor tempo médio de entrega: 8,8 dias** — contra **26,4 dias no Amazonas**.
- **Cartão de crédito responde por 78,3% do valor pago** (R$ 12,54 milhões);
  o boleto é a segunda forma, com R$ 2,87 milhões.
- **Recorrência baixíssima:** só **3,12%** das pessoas (2.997 de 96.096) fizeram
  mais de um pedido — oportunidade clara de retenção/fidelização.
- Categorias líderes em receita: **beleza e saúde (R$ 1,23 milhão)**,
  relógios e presentes (R$ 1,17 milhão) e cama, mesa e banho (R$ 1,02 milhão).
- Pico histórico em **novembro de 2017 (Black Friday)**: 7.289 pedidos entregues
  e R$ 987,8 mil de receita no mês.
- **O frete pesa mais nas categorias volumosas:** em eletrônicos ele equivale a
  **29,5% da receita** e nas categorias de móveis fica entre **23,7% e 26,3%**
  (consulta Q11, categorias com pelo menos 100 pedidos).

## Fase 1 — evolução para ciência de dados

Primeira fase da evolução do projeto de "análise descritiva" para
um projeto completo de ciência de dados (plano em fases: fundação →
EDA → modelo de previsão de atraso → dashboard interativo). Nada do
que já existia foi quebrado: o pipeline `etl.py` → `analise.py`
continua gerando o mesmo dashboard, com os mesmos KPIs.

**Arquitetura nova**
- `src/db.py` — camada de acesso a dados: centraliza caminho e
  conexão do SQLite. Se um dia o banco migrar para DuckDB ou
  PostgreSQL, a troca fica localizada ali.
- Pastas `notebooks/` (EDA e modelo, Fases 2-3) e `app/`
  (dashboard Streamlit, Fase 5) criadas, cada uma com seu README.

**Geolocalização (`src/geo.py` + tabela `geo_prefixo`)**
- O CSV de geolocalização (1.000.164 linhas) foi agregado por
  prefixo de CEP usando a **mediana** de latitude/longitude —
  a mediana é robusta aos pontos errados/duplicados do arquivo
  original (média de 52,6 coordenadas por prefixo, máximo 1.146).
  Resultado: 19.015 prefixos.
- Distância vendedor → cliente pela fórmula de **haversine**,
  só com a biblioteca padrão (`math`).
- Cobertura: 98,95% dos prefixos de clientes têm correspondência;
  **476 pedidos (0,49%) ficam sem distância** — CEP fora da base
  de geolocalização. Limitação conhecida: 8 prefixos (0,04%) têm
  coordenadas fora do Brasil no arquivo original, gerando 4
  pedidos com distância irreal (>4.500 km), a tratar na Fase 3.
- Correção no ETL: o prefixo de CEP agora é gravado como texto de
  5 dígitos com zero à esquerda (`09790`). Antes ele era lido como
  número e perdia o zero, o que quebrava a junção com a geo para
  todos os CEPs iniciados em 0.

**Consultas avançadas (`sql/consultas_avancadas.sql`)**
- **QA1** — ranking de vendedores por taxa de atraso (`RANK()`
  sobre a taxa sem arredondar), com mínimo de 50 pedidos
  entregues para não distorcer; atraso pela régua de data
  (Correção C4).
- **QA2** — receita mensal com média móvel de 3 meses e variação
  mensal (`AVG`/`LAG` com janela `OVER`) sobre a série contínua:
  mês sem entregas entra com receita 0 (CTE recursiva) e a
  variação usa `NULLIF` contra divisão por zero (Correção C4).
- **QA3** — prazo de entrega por estado do cliente com média,
  p50 e p90 (percentil nearest-rank via `ROW_NUMBER`/`COUNT
  OVER`, porque o SQLite não tem função de percentil pronta).

**Tabela `features_pedido` (`src/features.py`) — a peça central**
- 1 linha por pedido **entregue** (com data de entrega real):
  **96.476 linhas × 22 colunas**, alvo `atrasado` com **6.535
  positivos (6,77%)** — já na régua por data da Correção C1
  (a contagem original era por timestamp; ver a seção da C1).
  Exportada também para `data/processed/features_pedido.csv`.
  - *Nota:* o dashboard conta 96.478 pedidos por `status =
    'delivered'`; a diferença de 2 é explicada por 8 pedidos
    'delivered' sem data de entrega (alvo indefinido) e 6 pedidos
    'canceled' com data de entrega: 96.478 − 8 + 6 = 96.476.
- **Regra anti-vazamento (leakage):** só entram features
  conhecidas **antes** da entrega — valor, frete, frete/preço,
  itens, vendedores, peso, volume, preço médio, prazo prometido,
  tempo até a aprovação, distância, mesmo estado, estado do
  cliente, categoria principal, mês/dia da semana da compra,
  pagamento principal e parcelas. A data de entrega real é usada
  **apenas** para construir o alvo. Nota/avaliação e duração real
  da entrega são **proibidas** como features.
- **Agregações (pedido → 1 linha):** distância média e máxima
  entre os vendedores **distintos** do pedido; vendedor principal
  = maior soma de preço de itens; categoria principal = maior
  soma de preço; pagamento principal = registro de pagamento de
  maior valor.
- **Nulos tratados:** tempo de aprovação imputado pela mediana
  (14 pedidos sem data de aprovação); peso/dimensões faltantes
  (2 produtos) imputados pela mediana dos produtos; 1 pedido sem
  pagamento vira `sem_pagamento`/0 parcelas. Só a distância fica
  nula (476 pedidos), porque nulo ali é informação — CEP sem
  geolocalização — e a decisão de imputação é da Fase 3.

**Como gerar (depois do ETL):**

```bash
python src/geo.py        # (re)cria a tabela geo_prefixo
python src/features.py   # (re)cria features_pedido + CSV
```

## Fase 2 — EDA (análise exploratória)

Notebook `notebooks/01_eda.ipynb`, executado do zero, no formato
hipótese → resultado → conclusão: o que explica o atraso de
entrega na base `features_pedido` (96.476 pedidos, 6.535
atrasados)? Resumo em texto: `output/eda_achados.md`. (Taxas
recalculadas sobre a régua por data da Correção C1.)

**Os 3 principais achados:**
- **O atraso é geográfico:** AL atrasa 21,41% e MA 17,43%
  (estado do cliente, mín. 100 pedidos), contra SP 4,49% e PR
  4,04% — quase 5x de diferença. Pedidos no mesmo estado
  (vendedor = cliente) atrasam 4,50%, contra 8,05% interestaduais.
- **O atraso derruba a nota; o frete, não:** nota média 4,29
  (no prazo) x 2,27 (atrasado), com a avaliação mais recente de
  cada pedido. A nota por faixa de frete/preço é plana
  (4,20 → 4,11). Prever atraso é prever insatisfação.
- **Nenhuma feature sozinha explica o atraso:** as maiores
  correlações com o alvo são distancia_km_media (+0,069),
  mesmo_estado (−0,068) e prazo_prometido_dias (−0,023 — relação
  inversa: prazo até 10 dias atrasa 10,46%, prazo > 40 dias só
  2,26%, porque o prazo já embute a dificuldade da rota). Sinais
  fracos e complementares → é o cenário da Fase 3: modelo
  multivariado avaliado por ranking de risco.

## Fase 3 — Modelo de previsão de atraso

Modelo de classificação sobre a `features_pedido` para prever o
atraso **no momento da compra**, em `src/treinar_modelo.py`
(reproduzível, seed 42) e narrado no notebook
`notebooks/02_modelo_atraso.ipynb`. Relatório completo:
`output/modelo_resultados.md`.

- **Divisão temporal estrita em três conjuntos** (Correção
  C2): treino até set/2017 (26.419 pedidos, 954 atrasos =
  3,61%); **validação** out–dez/2017 (17.279 pedidos, 1.502
  atrasos = 8,69%); **teste** 2018 (52.778 pedidos, 4.079
  atrasos = 7,73%). Sem embaralhar — e tudo que é ajustado
  (imputação, one-hot, escala) é ajustado só no treino, dentro
  de `Pipeline` do sklearn.
- **Seleção na validação, teste tocado uma única vez:** os
  candidatos são treinados só no treino e comparados na
  validação; o teste de 2018 é avaliado uma única vez, no fim,
  só com o vencedor (sem retreino em treino+validação). As
  faixas de risco e a importância por permutação também são
  calculadas na validação. (No desenho original, a seleção e
  as faixas eram feitas no próprio teste — a revisão cruzada
  de código apontou a contaminação, e a C2 corrigiu.)
- **Tratamentos:** distância > 4.500 km (erro de coordenada da
  Fase 1) vira ausente; distância ausente ganha flag própria e
  imputação pela mediana do treino. `tempo_aprovacao_horas`
  chega com nulos da tabela (Correção C1) e é imputado dentro
  do Pipeline.
- **Modelos comparados na validação:** baseline "sempre no
  prazo", Regressão Logística, Random Forest e
  HistGradientBoosting.

| Modelo (validação) | Acurácia | ROC-AUC | PR-AUC | Recall@0,5 | Captura top 10% | Captura top 20% |
|---|---|---|---|---|---|---|
| baseline (sempre no prazo) | 0,913 | 0,500 | 0,087 | 0,000 | 10,0% | 20,0% |
| Regressão Logística | 0,810 | 0,618 | 0,126 | 0,246 | 17,4% | 32,7% |
| Random Forest | 0,913 | 0,579 | 0,115 | 0,000 | 16,2% | 28,4% |
| **HistGradientBoosting** | 0,778 | 0,616 | **0,128** | 0,298 | **17,6%** | 31,4% |

| Modelo (teste 2018, avaliação única) | Acurácia | ROC-AUC | PR-AUC | Recall@0,5 | Captura top 10% | Captura top 20% |
|---|---|---|---|---|---|---|
| baseline (sempre no prazo) | 0,923 | 0,500 | 0,077 | 0,000 | 10,0% | 20,0% |
| **HistGradientBoosting** | 0,635 | **0,628** | **0,122** | 0,523 | **18,7%** | **31,8%** |

**Leitura honesta:** a baseline inútil tem a maior acurácia das
tabelas (0,913/0,923, com recall zero) — com poucos positivos,
acurácia não mede nada aqui. O vencedor (HistGradientBoosting,
por PR-AUC na validação — a Logística ficou logo atrás, 0,126)
tem desempenho **modesto como oráculo** individual, mas
funciona como **ranking de risco**: no teste, os 10% de
pedidos de maior risco previsto concentram 18,7% dos atrasos
reais (lift de 1,87× sobre o aleatório) — é assim que ele
seria usado: priorizar acompanhamento dos pedidos do topo,
não bloquear compras. Os números são menores que os do
desenho original (PR-AUC 0,172 no teste) por três motivos
somados: a régua de atraso corrigida (C1) tem menos positivos
e mais difíceis, o treino encolheu (26,4 mil × 43,7 mil
pedidos) e o teste deixou de participar da seleção. As
variáveis que mais importam (permutation importance na
validação): `distancia_km_media`, `estado_cliente`,
`prazo_prometido_dias`, `frete_total` e `distancia_km_max`.
As **faixas de risco** do simulador são ancoradas na
validação: escore ≤ 0,20 (baixo) → 5,1% de atraso real;
0,20–0,50 (moderado) → 8,0%; > 0,50 (alto) → 13,9%. O
artefato final é o Pipeline completo em
`models/modelo_atraso.joblib` (é ele que o dashboard da
Fase 5 vai carregar), com a versão do sklearn registrada em
`models/metricas_modelo.json`.

## Fase 4 — Previsão de demanda e segmentação de vendedores

Segunda frente analítica, em dois notebooks executados do zero:
`notebooks/03_previsao_demanda.ipynb` e
`notebooks/04_segmentacao_vendedores.ipynb`. Relatórios em
texto: `output/previsao_resultados.md` e
`output/segmentacao_resultados.md`.

**Previsão de demanda semanal.** Série de pedidos por semana
de compra — semanal, e não mensal (~25 pontos), porque a
mensal não sustentaria backtest. Recorte com critério explícito
(seg 02/jan/2017 a seg 13/ago/2018, **85 semanas, 97.891
pedidos**): 2016 é esparso (329 pedidos no ano) e o registro de
compras **colapsa a partir de 23/ago/2018** (set–out/2018 têm
só 20 pedidos residuais, nenhum entregue) — as pontas são
artefato de coleta, não demanda. Backtest temporal de origem
única (treino: 73 semanas; teste: as 12 últimas):

| Método | MAE | RMSE | MAPE |
|---|---|---|---|
| **Média móvel 4s (recursiva)** | **286,32** | **345,31** | **20,14%** |
| Holt-Winters (tendência) | 369,80 | 440,07 | 22,15% |
| Holt-Winters (tendência amortecida) | 429,18 | 514,80 | 25,38% |
| Ingênua (último valor) | 573,92 | 659,38 | 34,49% |

A média móvel simples **venceu os modelos de tendência neste
backtest** (o teste começa com um mergulho que a extrapolação
de tendência não acompanha) — registrado com o motivo, sem
virar lei. A **sazonalidade anual (52s) foi tentada e
descartada**: o statsmodels exige ≥ 2 ciclos completos (104
semanas de treino; temos 73). Previsão final do vencedor para
as 8 semanas seguintes: média de **1.922 pedidos/semana**
(soma de 15.375) — **demonstração de método** sobre dados de
2018, não previsão de negócio atual.

**Segmentação de vendedores (K-Means).** De clientes, não:
a recorrência é de **3,12%** (2.997 de 96.096 compraram 2+
vezes), o que inviabiliza RFM/churn. Base por vendedor sobre
pedidos entregues, com **corte de ≥ 30 pedidos → 627
vendedores elegíveis** (84,6% dos pedidos e 77,1% da receita
entregue). K-Means com log1p + StandardScaler, seed 42;
**k = 5 pela maior silhueta** do intervalo 3–6 (**0,201 —
baixa**: comportamento é um contínuo, e os clusters são
segmentos de trabalho, não tipos puros):

| Cluster | n | Atraso | Nota | Ticket |
|---|---|---|---|---|
| Locais de ticket baixo e frete pesado | 203 | 5,0% | 4,23 | R$ 78,70 |
| Alto atraso e pior nota | 83 | **15,2%** | **3,72** | R$ 136,32 |
| Interestaduais eficientes | 189 | **4,1%** | 4,25 | R$ 149,28 |
| Grandes vendedores | 130 | 6,8% | 4,14 | R$ 133,80 |
| Premium de ticket alto | 22 | 5,3% | 4,31 | **R$ 716,26** |

Artefato: `data/processed/vendedores_segmentados.csv` (627
linhas, versionado). Os dois achados que se conversam: existe
um grupo pequeno e claramente problemático (83 vendedores com
15,2% de atraso) — e vender longe **não** implica atrasar: os
interestaduais (756 km em média) têm o menor atraso de todos.
(Tabela regenerada na Correção C3, já com a régua de atraso
por data da C1; os valores originais, da régua por timestamp,
estão no histórico do Git.)

## Fase 5 — Dashboard Streamlit

A vitrine interativa do projeto agora é o app em `app/`
(`app/streamlit_app.py`). O `dashboard.html` continua existindo
como **relatório estático** (gerado por `src/analise.py`), mas
quem quer explorar os resultados — e testar o modelo — usa o
Streamlit:

```bash
# da raiz do projeto, com as dependências instaladas
streamlit run app/streamlit_app.py
```

As seis seções, cada uma lendo o arquivo-fonte da sua fase
(nenhum número de resultado é digitado na mão no app):

- **Visão geral** — KPIs (96.476 pedidos entregues, receita de
  R$ 13,22 mi, ticket de R$ 137,04, atraso de 6,77%, nota 4,29
  no prazo × 2,27 atrasado) e os gráficos da EDA (atraso por
  estado e por faixa de distância), dos agregados leves
  gerados por `src/gerar_agregados_app.py` em
  `data/processed/` — o app não carrega o banco de ~114 MB.
  Nenhuma legenda do app traz número digitado na mão: taxas
  por estado, mesmo estado × interestadual e o Spearman
  distância × atraso são lidos dos agregados (Correção C3).
- **Modelo de atraso** — métricas lidas de
  `models/metricas_modelo.json`: ROC-AUC 0,628, PR-AUC 0,122
  (baseline 0,077), captura de 18,7% dos atrasos no top 10% de
  risco, e a leitura honesta (fila de prioridade, não oráculo;
  a baseline "nunca atrasa" tem a maior acurácia e recall
  zero). Valores do modelo retreinado na Correção C2 (teste
  2018, avaliação única).
- **Simulador** — o artefato `models/modelo_atraso.joblib` é
  carregado **sem retreinar** e responde a um pedido hipotético
  montado no formulário (schema exato de
  `src/treinar_modelo.py`; defaults = medianas do treino;
  distância desconhecida ativa a flag `distancia_ausente`;
  `frete_sobre_preco` e `preco_medio_item` são derivados, como
  na Fase 1). Como o modelo foi treinado com pesos
  balanceados, o percentual exibido é um **escore de risco
  relativo, não probabilidade calibrada** — a tradução é a
  faixa de risco, ancorada na taxa real de atraso da
  **validação** (out–dez/2017) em cada faixa de escore:
  **baixo (≤ 0,20) → 5,1%; moderado (0,20–0,50) → 8,0%;
  alto (> 0,50) → 13,9%** (defaults regenerados na Correção
  C3, copiando as faixas de `models/metricas_modelo.json` —
  sem carregar o modelo nem rodar `predict_proba`).
  Cenários de sanidade com o modelo retreinado na C2: o
  pedido típico marca ~27%; um cenário fácil (SP, mesmo
  estado, prazo de 30 dias, 100 km) marca ~29%; um difícil
  (AL, interestadual, prazo de 7 dias, 2.500 km) marca
  **~84%** (alto) — a escala de escores subiu com o retreino,
  sem mudar a ordenação. Entradas impossíveis (distância
  negativa, mais vendedores que itens, valor ≤ 0) são
  rejeitadas com mensagem amigável, não previstas.
- **Previsão de demanda** — série semanal + previsão de 8
  semanas e a tabela do backtest da Fase 4, com a ressalva do
  colapso do registro em ago/2018.
- **Segmentação de vendedores** — dispersão volume × atraso
  dos 627 vendedores colorida por cluster e a tabela de
  perfis dos 5 clusters.
- **Voz do cliente** — a aba da Fase 8 (Radar de
  Insatisfação): cruzamentos tema × atraso/nota/cluster/
  categoria dos comentários de insatisfação, a tabela do
  duelo de modelos e exemplos reais com PII mascarada (ver
  a seção da Fase 8, abaixo).

**Achado de reprodutibilidade (o pin do scikit-learn).** O
artefato da Fase 3 foi serializado com o **scikit-learn
1.5.2**; as versões 1.6+ removeram a classe interna
`_RemainderColsList` do `ColumnTransformer` e **não abrem o
modelo**. Sem o pin que entrou no `requirements.txt`
(`scikit-learn==1.5.2`), quem instala o projeto hoje recebe
um sklearn incompatível com o artefato — modelo salvo sem a
versão que o gerou registrada não é artefato, é armadilha.
Validação desta fase (com o artefato então vigente): carga
do artefato reproduzindo as métricas do teste de 2018
(ROC-AUC 0,670 / PR-AUC 0,172 — desenho original, substituído
pela Correção C2),
`streamlit.testing.v1.AppTest` rodando as 5 seções e o
submit do simulador sem exceções, e subida real do servidor
(`streamlit run` headless, health check OK).

## Fase 6 — Testes e CI

O projeto ganhou uma suíte de testes automatizados (`tests/`,
pytest) e integração contínua (GitHub Actions, workflow
`.github/workflows/ci.yml`): a cada push ou pull request para a
`main`, o CI instala as dependências e roda a suíte inteira.

```bash
# da raiz do projeto, com as dependências instaladas
pip install pytest
python -m pytest
```

A suíte é **hermética por desenho**: roda sem o banco de
~114 MB e sem os CSVs brutos do Kaggle (nenhum dos dois é
versionado), com fixtures sintéticas pequenas criadas pelos
próprios testes. São 69 testes (34 da Fase 6 original, mais
os das correções C1–C4 e da Fase 8):

- **Geolocalização** — haversine contra valores conhecidos
  (1° de latitude no equador, SP–RJ) e a agregação por prefixo
  de CEP usando a mediana (um outlier grosseiro no CSV
  sintético não pode arrastar o centro do CEP).
- **Regressão do bug do CEP (Fase 1)** — a normalização que
  garante o zero à esquerda (`9790` → `09790`) tem testes
  dedicados: sem ela, metade dos pedidos ficava sem distância.
  Há também um teste de ponta a ponta de
  `features.montar_features` sobre um SQLite temporário com 2
  pedidos montados à mão — incluindo o cliente com o CEP
  gravado sem zero no banco — conferindo agregados, derivadas
  (`frete_sobre_preco`, `preco_medio_item`), o NaN de aprovação
  mantido (Correção C1) e a distância calculada.
- **Regras do modelo** — distância > 4.500 km vira ausente e
  ativa a flag `distancia_ausente`; exatamente 4.500 km é
  distância válida (a regra é estrita); a divisão temporal em
  três conjuntos (treino até set/2017, validação out–dez/2017,
  teste 2018 — Correção C2) é conferida com dados sintéticos.
- **Artefato do modelo** — o `modelo_atraso.joblib` é carregado
  e exercitado pela mesma função que o simulador usa: os
  escores ficam em (0, 1) e a ordenação é a que a EDA mostrou
  (pedido difícil — AL, interestadual, prazo de 7 dias,
  2.500 km — com escore maior que o fácil — SP, mesmo estado,
  prazo de 30 dias, 100 km; faixas "alto" × "baixo"). Os testes
  **não fixam valores exatos** de escore: fixam o contrato
  (schema, intervalo, ordenação), para um retreino legítimo não
  quebrar a suíte à toa. A checagem anti-vazamento da Fase 3 e a
  igualdade entre o schema do simulador e o do treino também
  viraram testes.
- **Texto e rótulos da Fase 8** — normalização e máscara de
  PII de `src/texto.py`; integridade do CSV de rótulos
  versionado (só ids + tema, sem texto cru, classes válidas,
  sem sobreposição ouro × suplemento); e a **régua fixa de 6
  classes** no Macro-F1 dos confiantes, travada por teste —
  é o teste que impede o artefato do 0,642 de voltar (ver a
  seção da Fase 8).
- **Dados locais (pulados no CI)** — quando o banco e a
  `features_pedido.csv` existem na máquina, 2 testes conferem
  os números de referência das fases (96.476 pedidos, 6.535
  atrasos pela régua por data da Correção C1, 19.015 prefixos
  na geo). No CI eles são pulados (`skipif`), não falham.

**O que a suíte NÃO cobre:** os notebooks (a validação deles é
a execução registrada em cada fase), a interface do Streamlit
além do AppTest da Fase 5, e o desempenho do modelo em dados
novos — métrica de modelo se acompanha no relatório da Fase 3,
não em teste unitário.

A fase também padronizou o **logging** dos scripts de `src/`
(`logging` do Python, um logger por módulo, com timestamp e
nível, no lugar dos `print()` de progresso — o comportamento
dos scripts não mudou) e ligou o **Dependabot**
(`.github/dependabot.yml`, pip, semanal): atualizações de
dependência chegam como pull requests e passam pelo CI antes
de qualquer merge — é a mitigação direta do problema de
reprodutibilidade da Fase 5, em que um scikit-learn novo
quebrou a leitura do modelo salvo.

## Correção C1 — régua de atraso por data e base de features

Primeira etapa do plano de correção que saiu da revisão cruzada
de código (dez/2026). O alvo `atrasado` tinha uma inconsistência:
a comparação era por **timestamp**, então quem recebia **no dia
prometido**, mas depois do horário estimado, contava como
atraso. A régua agora é por **data** (`date(entrega) >
date(estimada)`, com estimada obrigatoriamente preenchida):

- `features_pedido` regenerada: **96.476 pedidos, 6.535
  atrasados (6,77%)** — antes 7.827 (8,11%); a diferença de
  1.292 é exatamente o grupo "entregue no dia, depois do
  horário".
- `tempo_aprovacao_horas` não é mais imputado na tabela (14
  nulos mantidos): a imputação passou para dentro do Pipeline
  do modelo, ajustada só no treino.
- O volume mediano de produtos virou a mediana do volume real
  (comprimento × altura × largura), calculada numa leitura só.
- O ETL passou a carregar os comentários das avaliações
  (`titulo_comentario`, `mensagem_comentario`, com texto em
  branco virando NULL) — preparação da futura análise de texto;
  cobertura: ~11,6 mil títulos e ~41,0 mil mensagens preenchidos
  em 99.224 avaliações.

Os números do modelo (Fase 3) ainda eram os da régua antiga
nesta etapa — foram refeitos na **Correção C2** (novo split
temporal e retreino); os agregados do app, na C3.

## Correção C2 — split treino/validação/teste e modelo retreinado

Segunda etapa do plano de correção. O desenho original da
Fase 3 dividia em treino ≤ 2017 e teste 2018 — e usava o
próprio teste para escolher o modelo vencedor e ancorar as
faixas de risco do simulador: o conjunto de avaliação estava
contaminado pelas decisões que ele deveria julgar. A C2
separou os papéis:

- **Treino** até set/2017 (26.419 pedidos); **validação**
  out–dez/2017 (17.279) decide tudo que é escolha: vencedor
  por PR-AUC (HistGradientBoosting, 0,128 — Logística logo
  atrás, com 0,126), faixas de risco e importância por
  permutação; **teste** 2018 (52.778) é avaliado **uma única
  vez**, no fim, só com o vencedor e sem retreino:
  ROC-AUC 0,628, PR-AUC 0,122 (baseline 0,077).
- As faixas de risco passam a ser ancoradas na **validação**:
  baixo (≤ 0,20) → 5,1% de atraso real; moderado → 8,0%;
  alto (> 0,50) → 13,9%.
- `models/metricas_modelo.json` ganhou contrato novo
  (resultados por conjunto, origem das faixas/importância e
  `sklearn_version`); a chave antiga `resultados` segue como
  alias do teste até a C3 atualizar o app.
- Efeito colateral registrado: o retreino deslocou a escala
  dos escores para cima (o cenário fácil do simulador, que
  marcava ~0,18, passou a ~0,29) — o escore nunca foi
  probabilidade calibrada, e os defaults/faixas exibidos pelo
  app são regenerados na C3.

## Correção C3 — agregados, segmentação e app na régua nova

Terceira etapa do plano de correção: tudo que o app mostra
foi regenerado sobre a régua por data (C1) e o desenho
treino/validação/teste (C2).

- **Agregados refeitos** (`src/gerar_agregados_app.py`):
  96.476 pedidos, 6.535 atrasos (6,77%), nota 4,29 no prazo ×
  **2,27** atrasado (a nota do atrasado "melhorou" no papel
  porque saíram dela os 1.292 entregues no dia prometido, de
  nota alta). O JSON de KPIs ganhou as taxas mesmo estado
  (4,5%) × interestadual (8,0%) e o Spearman distância ×
  atraso (+0,069) — o app parou de ter número de resultado
  digitado na mão nas legendas. A faixa de distância passou a
  incluir os pedidos de 0,0 km (+23 pedidos no gráfico).
- **Deduplicação de avaliações virou regra única**:
  `db.carregar_avaliacoes_unicas` (a mais recente por pedido,
  com desempate determinístico por data de criação, data de
  resposta e `review_id`) substituiu as cópias inline que
  existiam no gerador de agregados e no notebook de
  segmentação — e é a mesma função que a futura análise de
  comentários (Fase 8) vai usar. Medição de atribuição: o
  desempate novo muda a nota média em menos de 0,001; toda a
  diferença de nota vem da régua nova, não da deduplicação.
- **Defaults do simulador alinhados ao treino da C2**
  (medidas até set/2017, `distancia_ausente` com a mesma
  definição de `treinar_modelo.preparar`) e faixas de risco
  copiadas de `models/metricas_modelo.json` (validação:
  5,1% / 8,0% / 13,9%). A seção do modelo no app mostra as
  duas tabelas — seleção na validação e avaliação final no
  teste — sem usar o alias antigo `resultados`.
- **Segmentação regenerada** (notebook 04 executado do zero):
  mesmos 627 elegíveis; o cluster-problema redesenhou para
  **83 vendedores com 15,2% de atraso e nota 3,72** (antes:
  69 com 17,7% e 3,65); silhueta de k=5 praticamente igual
  (0,201). Detalhes em `output/segmentacao_resultados.md`.
- **Simulador com validações**: distância negativa/infinita,
  máxima menor que a média, mais vendedores que itens e
  valor ≤ 0 viram erro amigável; informar só a distância
  média ajusta a máxima automaticamente.

## Correção C4 — SQL analítico na régua de data

Quarta etapa do plano de correção: as consultas analíticas
eram o último canto do projeto com a régua antiga — e tinham
problemas próprios apontados na revisão.

- **Q5 (pagamentos)** — passou a considerar só pedidos
  entregues e a média virou `SUM(valor) / COUNT(DISTINCT
  order_id)`, na coluna `valor_medio_por_pedido`: é o valor
  médio daquele meio **nos pedidos em que ele foi usado** (um
  pedido pode combinar meios, ex.: cartão + voucher). A média
  por lançamento de antes subestimava o voucher: R$ 65,70 →
  **R$ 93,24** (cartão: **R$ 162,86**). O valor total cai de
  R$ 16,01M para **R$ 15,42M** — saem os pagamentos de pedidos
  não entregues, inclusive os 3 `not_defined`.
- **Q6 (nota × atraso)** — ganhou a deduplicação de avaliações
  via `ROW_NUMBER`, com o mesmo desempate determinístico de
  `db.carregar_avaliacoes_unicas`, e o filtro de estimada
  preenchida (a régua desta consulta já era por data). São
  **95.824 pedidos avaliados** (antes 96.353 avaliações, com
  duplicadas contadas), nota **4,29 no prazo × 2,27 atrasado**
  — convergindo com os agregados do app da C3.
- **QA1** — régua de data + estimada preenchida no ranking de
  vendedores, e a ordenação final passou a ser pelo `RANK()`
  (taxa sem arredondar), sem as inversões que o arredondamento
  causava. Com a régua nova, as taxas do ranking caem de 0 a
  −5,6 p.p. por vendedor.
- **QA2** — a série mensal virou contínua (CTE recursiva):
  2016-11, que não teve entregas, entra com receita 0 **antes**
  da média móvel e do `LAG` (24 meses, não 23), e a variação
  usa `NULLIF(..., 0)`: mês anterior zerado devolve NULL em
  vez de divisão por zero. De 2017-02 em diante, nada muda.
- **QA3 (percentis)** — p50/p90 agora usam o método
  nearest-rank (`MIN` da primeira linha com `rn >= p × total`);
  o `MAX(rn <= p × total)` anterior devolvia a linha anterior
  ao corte e subestimava o percentil (ex.: p90 de AL, 38,8 →
  40,4 dias).

O dashboard foi regenerado (`python src/analise.py`): no
`resumo_resultados.md` só mudam Q5 e Q6 — capa, Q1–Q4 e
Q7–Q11 intactos.

## Fase 8 — Radar de Insatisfação (NLP nos comentários)

A pergunta que faltava: **quando o cliente dá nota baixa SEM
ter havido atraso, do que ele está reclamando?** O modelo da
Fase 3 prevê o atraso e a Fase 2 mediu o estrago dele na nota;
ninguém tinha lido o texto de quem reclamou. A Fase 8 lê: um
classificador de temas sobre os comentários de insatisfação
(nota <= 3, com texto), em 6 temas operacionais — entrega/
atraso, produto errado ou faltando, defeito/qualidade,
atendimento/vendedor, preço/frete e outros/sem causa.

O desenho (o rigor é o produto):

- **Conjunto de ouro próprio:** 320 comentários sorteados do
  universo com amostragem estratificada (nota × atrasado) e
  rotulados à mão pelo autor, com protocolo escrito. É a régua
  de avaliação de tudo.
- **Duelo honesto:** 3 candidatos comparados por Macro-F1 em
  validação cruzada estratificada **agrupada pelo texto
  normalizado** (textos iguais nunca caem em folds diferentes —
  senão a métrica infla). Um suplemento de 30 comentários
  pré-filtrados reforça a classe rara (`preco_frete`, só 5 no
  ouro) **apenas no treino final**, nunca na avaliação.
- **Limiar de confiança:** previsão abaixo de 0,30 vira a
  categoria separada `incerto` — nunca é despejada em
  "outros/sem causa", que é um tema de verdade. O 0,30 não
  foi chutado: saiu da curva cobertura × Macro-F1 medida no
  OOF (é o pico da curva, com as 6 classes presentes entre os
  confiantes) — ver "Limiar de confiança" abaixo.
- **Privacidade:** o texto cru nunca é versionado. O repo tem
  só ids + rótulos (`rotulos_avaliacoes.csv`), agregados e
  exemplos com PII mascarada.

Resultados do duelo (Macro-F1 OOF no ouro):

| Candidato | Macro-F1 (OOF) | Folds (média ± dp) |
|---|---|---|
| TF-IDF palavras (1–2g) + logística | 0,506 | 0,488 ± 0,091 |
| **TF-IDF palavras + caracteres (3–5g) + logística** | **0,577** | 0,560 ± 0,053 |
| Embeddings e5-small (congelado) + logística | 0,575 | 0,561 ± 0,047 |

Empate técnico entre TF-IDF com caracteres e embeddings —
pelo critério pré-declarado (Macro-F1 OOF), venceu o TF-IDF.
Com 320 exemplos rotulados, o modelo pré-treinado não abriu
vantagem que justificasse o custo; o duelo existia justamente
para medir isso em vez de presumir. Por classe, o vencedor é
forte nos temas grandes (entrega/atraso F1 0,80; produto
errado/faltando 0,79) e fraco nos raros (atendimento 0,25;
preço/frete 0,40, com suporte de só 5 no ouro).

No universo de **12.842 comentários** (cobertura de 63,6% das
avaliações únicas com nota <= 3 — o resto não tem texto):

- **82,5% receberam tema (10.598); 17,5% ficaram `incerto`
  (2.244).** Nos comentários em que o modelo confia, o
  Macro-F1 (OOF) sobe de 0,577 para 0,627 — e os cruzamentos
  usam só os 10.598 comentários com tema.
- **A resposta da pergunta central:** entre os pedidos
  entregues **no prazo**, o tema líder é **produto errado ou
  faltando** (3.128 de 7.846 comentários com tema no prazo) —
  a insatisfação sem atraso é, antes de tudo, um problema de
  expedição/conferência, não de logística de entrega.
  Defeito/qualidade é quase exclusivo de pedido no prazo
  (1.524 × 76 atrasado). Nos atrasados, entrega/atraso domina
  (2.245 de 2.752 com tema, 81,6%), como esperado.
- **Tema × cluster:** no cluster-problema da Fase 4 ("Alto
  atraso e pior nota"), 40,2% dos comentários com tema são de
  entrega/atraso, contra 35,7% nos demais clusters — o
  problema daquele grupo continua desproporcionalmente
  logístico, com margem menor que a leitura inicial sugeria.

**Limiar de confiança — a curva e um artefato corrigido.**
A escolha do limiar foi medida, não presumida: curva de
cobertura × Macro-F1 dos confiantes no OOF, com o Macro-F1
sempre na **régua fixa das 6 classes** (classe ausente do
subconjunto confiante entra com F1 = 0):

| Limiar | Cobertura (OOF) | Macro-F1 confiantes | Classes presentes |
|---|---|---|---|
| sem limiar | 100,0% | 0,577 | 6 |
| 0,25 | 94,7% | 0,623 | 6 |
| **0,30** | **77,5%** | **0,627** | **6** |
| 0,35 | 60,6% | 0,614 | 6 |
| 0,40 | 47,5% | 0,535 | 5 |
| 0,50 | 24,7% | 0,486 | 4 |

O 0,30 é o pico. E a tabela carrega uma correção: a primeira
versão desta medição reportou **0,642** para o limiar 0,40 —
era a convenção padrão do sklearn, que tira da média as
classes ausentes do subconjunto; em 0,40,
`atendimento_vendedor` some por completo dos confiantes
(0 dos 16 do ouro atingem 0,40), então o 0,642 era média
sobre 5 classes. Na régua fixa, 0,40 vale 0,535 — PIOR que
não usar limiar. Limiar maior não é sinônimo de mais rigor:
pode só apagar a classe fraca da conta. A curva completa
(inclusive o % de `incerto` no universo por limiar) é gerada
automaticamente em `voz_metricas.json` e no relatório da
fase. Nas métricas seletivas do limiar escolhido, as duas
classes fracas aparecem com número: `atendimento_vendedor`
tem cobertura de 43,8% e precisão seletiva de 0,500;
`preco_frete`, cobertura de 40,0% e precisão seletiva de
0,333 — ambas são sinais direcionais, não medidas firmes.

A aba **"Voz do cliente"** do app Streamlit mostra os
cruzamentos (tema × atraso/nota/cluster/categoria), a tabela
do duelo e exemplos reais com PII mascarada — nenhum número
digitado à mão, tudo lido dos artefatos de
`src/classificar_avaliacoes.py`.

Como rodar (ambiente de NLP separado, para não tocar no pin
do scikit-learn do ambiente principal):

```bash
python -m venv ~/venv-nlp
~/venv-nlp/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
~/venv-nlp/bin/pip install -r requirements-nlp.txt
~/venv-nlp/bin/python src/classificar_avaliacoes.py
```

**Consistência do rotulador medida:** a re-rotulagem cega de 30
comentários, feita em 01/jan/2027 (3 dias após a rotulagem
original), rendeu concordância de 83,3% (25/30) e **Kappa de
Cohen de 0,769** (concordância substancial). As 5 discordâncias
ficaram nas fronteiras esperadas: entrega × produto errado (2)
e outros × defeito (2), mais 1 de atendimento. Detalhes em
`output/voz_cliente_resultados.md`.

## Correção C5 — documento final e remoção do alias

Etapa final do ciclo de correções: consolidação e faxina.

- **Alias removido:** `src/treinar_modelo.py` não grava mais
  a chave `resultados` em `models/metricas_modelo.json` (era
  um alias pré-C2 de `resultados_teste`, mantido até o app
  migrar). O JSON foi regenerado rodando o treino com a mesma
  seed: **todas as demais chaves saíram idênticas** — só o
  alias sumiu, e nada no app, nos scripts ou nos testes lia
  essa chave.
- **Documento final atualizado** (`docs/DOCUMENTO_FINAL.md`):
  ganhou a parte do ciclo de correções C1–C4 (com os números
  antes × depois), a Fase 8 completa e uma seção sobre o
  processo de revisão cruzada assistida por IA que originou
  as correções.
- **Passe de consistência** neste README e no
  `GUIA_DO_PROJETO.md`: nenhum número do desenho original
  restou como número vigente fora das seções de correção.

## Limitações

Registro consolidado e honesto do que este projeto é — e do que
ele não é:

- **Dados de 2016–2018.** O dataset da Olist é um retrato
  daquele período (e o registro de compras colapsa a partir de
  23/ago/2018, o que limita a série de demanda utilizável a 85
  semanas). Conclusões e o modelo valem para esse recorte; nada
  aqui é uma afirmação sobre o e-commerce brasileiro de hoje.
- **O modelo é um ranking de risco, não um oráculo.** ROC-AUC
  de 0,628 e PR-AUC de 0,122 no teste de 2018 (baseline
  0,077): útil para priorizar os pedidos com mais chance de
  atrasar (o top 10% de risco concentra 18,7% dos atrasos
  reais), insuficiente para cravar o destino de um pedido
  individual. Nenhuma variável isolada explica o atraso — é o
  que os dados mostram.
- **O escore do modelo não é probabilidade calibrada.** O
  treino usou pesos balanceados, o que desloca os escores para
  cima (o pedido típico marca ~26% no simulador, contra uma
  taxa real de 6,77%). O app traduz o escore em faixas
  ancoradas na taxa real observada na validação (out–dez/2017);
  calibrar de verdade (ex.: `CalibratedClassifierCV`) é
  evolução registrada, não algo fingido como feito.
- **O artefato depende de versão.** O modelo salvo só abre com
  o scikit-learn 1.5.2 (pin no `requirements.txt`); quem
  retreinar com outra versão precisa atualizar o pin junto.
- **App local.** O dashboard Streamlit roda localmente; não há
  deploy público. Uma versão pública leria só os agregados
  versionados e o modelo, sem o banco.
- **Segmentação de vendedores é descritiva.** O K-Means da
  Fase 4 teve silhueta de 0,201 (baixa): os 5 perfis são
  segmentos de um contínuo, úteis para conversa de negócio,
  não "tipos puros" de vendedor.

## Próximos passos

- Aprofundar o cruzamento receita x frete (Q11 já cobre por categoria) com a análise por estado
- Criar uma visão de coorte de clientes para estudar a recorrência ao longo do tempo
- Automatizar a atualização do dashboard com agendamento
- Migrar o banco para PostgreSQL mantendo as mesmas consultas

---

*Projeto desenvolvido para fins de estudo e portfólio, com dados públicos e anonimizados.*
