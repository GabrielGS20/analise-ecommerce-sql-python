# Análise de E-commerce Brasileiro com SQL + Python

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
├── dashboard.html          # dashboard gerado (abrir no navegador)
├── data/                   # CSVs brutos e o banco olist.db (gerado)
│   └── processed/          # features_pedido.csv (gerado, Fase 1)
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
│   └── treinar_modelo.py   # Fase 3: treina/avalia o modelo de atraso
├── models/                 # Fase 3: modelo_atraso.joblib + metricas_modelo.json
├── notebooks/              # Fases 2-3: EDA e modelo (ver README da pasta)
├── app/                    # próximas fases: dashboard Streamlit (ver README da pasta)
└── output/
    └── resumo_resultados.md  # resultado de todas as consultas em tabelas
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
- **QA1** — ranking de vendedores por taxa de atraso (`RANK()`),
  com mínimo de 50 pedidos entregues para não distorcer.
- **QA2** — receita mensal com média móvel de 3 meses e variação
  mensal (`AVG`/`LAG` com janela `OVER`).
- **QA3** — prazo de entrega por estado do cliente com média,
  p50 e p90 (percentil via `ROW_NUMBER`/`COUNT OVER`, porque o
  SQLite não tem função de percentil pronta).

**Tabela `features_pedido` (`src/features.py`) — a peça central**
- 1 linha por pedido **entregue** (com data de entrega real):
  **96.476 linhas × 22 colunas**, alvo `atrasado` com **7.827
  positivos (8,1%)**. Exportada também para
  `data/processed/features_pedido.csv`.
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
entrega na base `features_pedido` (96.476 pedidos, 7.827
atrasados)? Resumo em texto: `output/eda_achados.md`.

**Os 3 principais achados:**
- **O atraso é geográfico:** AL atrasa 23,93% e MA 19,67%
  (estado do cliente, mín. 100 pedidos), contra SP 5,89% e PR
  5,00% — ~4x de diferença. Pedidos no mesmo estado
  (vendedor = cliente) atrasam 6,06%, contra 9,27% interestaduais.
- **O atraso derruba a nota; o frete, não:** nota média 4,29
  (no prazo) x 2,57 (atrasado), com a avaliação mais recente de
  cada pedido. A nota por faixa de frete/preço é plana
  (4,20 → 4,11). Prever atraso é prever insatisfação.
- **Nenhuma feature sozinha explica o atraso:** as maiores
  correlações com o alvo são distancia_km_media (+0,059),
  mesmo_estado (−0,056) e prazo_prometido_dias (−0,047 — relação
  inversa: prazo até 10 dias atrasa 17,30%, prazo > 40 dias só
  2,46%, porque o prazo já embute a dificuldade da rota). Sinais
  fracos e complementares → é o cenário da Fase 3: modelo
  multivariado avaliado por ranking de risco.

## Fase 3 — Modelo de previsão de atraso

Modelo de classificação sobre a `features_pedido` para prever o
atraso **no momento da compra**, em `src/treinar_modelo.py`
(reproduzível, seed 42) e narrado no notebook
`notebooks/02_modelo_atraso.ipynb`. Relatório completo:
`output/modelo_resultados.md`.

- **Divisão temporal estrita:** treino ≤ 2017 (43.698 pedidos,
  2.882 atrasos = 6,60%); teste = 2018 (52.778 pedidos, 4.945
  atrasos = 9,37%). Sem embaralhar — e tudo que é ajustado
  (imputação, one-hot, escala) é ajustado só no treino, dentro
  de `Pipeline` do sklearn.
- **Tratamentos:** distância > 4.500 km (erro de coordenada da
  Fase 1) vira ausente; distância ausente ganha flag própria e
  imputação pela mediana do treino.
- **Modelos comparados:** baseline "sempre no prazo", Regressão
  Logística, Random Forest e HistGradientBoosting.

| Modelo | Acurácia | ROC-AUC | PR-AUC | Recall@0,5 | Captura top 10% | Captura top 20% |
|---|---|---|---|---|---|---|
| baseline (sempre no prazo) | 0,906 | 0,500 | 0,094 | 0,000 | 10,0% | 20,0% |
| Regressão Logística | 0,761 | 0,637 | 0,144 | 0,364 | 17,7% | 34,6% |
| Random Forest | 0,906 | 0,632 | 0,142 | 0,000 | 18,4% | 33,5% |
| **HistGradientBoosting** | 0,754 | **0,670** | **0,172** | **0,404** | **22,7%** | **36,3%** |

**Leitura honesta:** a baseline inútil tem a maior acurácia da
tabela (0,906, com recall zero) — com 8% de positivos, acurácia
não mede nada aqui. O modelo escolhido (HistGradientBoosting,
por PR-AUC + ranking) tem desempenho **modesto como oráculo**
individual, mas funciona como **ranking de risco**: os 10% de
pedidos de maior risco previsto concentram 22,7% dos atrasos
reais (lift de 2,27× sobre o aleatório) — é assim que ele seria
usado: priorizar acompanhamento dos pedidos do topo, não
bloquear compras. As variáveis que mais importam
(permutation importance): `prazo_prometido_dias`,
`estado_cliente`, `mes_compra`, `distancia_km_media` e
`peso_total_g`. O artefato final é o Pipeline completo em
`models/modelo_atraso.joblib` (é ele que o dashboard da
Fase 5 vai carregar).

## Próximos passos

- Aprofundar o cruzamento receita x frete (Q11 já cobre por categoria) com a análise por estado
- Criar uma visão de coorte de clientes para estudar a recorrência ao longo do tempo
- Automatizar a atualização do dashboard com agendamento
- Migrar o banco para PostgreSQL mantendo as mesmas consultas

---

*Projeto desenvolvido para fins de estudo e portfólio, com dados públicos e anonimizados.*
