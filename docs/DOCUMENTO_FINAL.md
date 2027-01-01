# Documento Final — Análise de E-commerce Brasileiro (Olist): de SQL + Python a Ciência de Dados

**Autor:** Gabriel Guedes
**Repositório:** https://github.com/GabrielGS20/analise-ecommerce-sql-python
**Período de desenvolvimento:** 21 a 29 de dezembro de 2026 (projeto original em 21/12; evolução em 7 fases de 26 a 27/12; ciclo de correções C1–C5 e Fase 8 em 29/12)
**Dataset:** Brazilian E-Commerce Public Dataset by Olist (Kaggle) — dados públicos e anonimizados

Este documento consolida o projeto completo: proposta, arquitetura, o que foi
entregue em cada fase, os principais bugs e problemas encontrados (e como foram
corrigidos), os resultados com os números reais, as limitações assumidas e as
evoluções futuras registradas. Todos os números citados aqui vêm dos relatórios
das fases (`output/*.md`), do `models/metricas_modelo.json` e do README do
projeto — nenhum número foi produzido para este documento.

> **Atualização C5 (29/dez/2026) — leia antes das seções 3 a 6.** Depois da
> Fase 7, o projeto passou por um **ciclo de correções (C1–C4)** originado de
> uma revisão cruzada de código (seção 11) e ganhou uma **Fase 8** (Radar de
> Insatisfação, NLP sobre os comentários). As seções 3 a 6 preservam o registro
> das fases **como foram executadas originalmente** — incluindo números que as
> correções depois substituíram. Onde um número mudou, vale o da **seção 9**
> (correções, com os quadros antes × depois) e o da **seção 10** (Fase 8). As
> seções 1, 2, 6 e 7 já foram atualizadas para os números corrigidos.

---

## 1. Proposta e objetivos

### 1.1 Proposta

Construir, sobre os dados reais de um marketplace brasileiro (Olist, 2016–2018),
um projeto de dados **ponta a ponta**: começar pela fundação clássica de análise
(ETL, banco relacional modelado, consultas SQL que respondem perguntas de
negócio, dashboard) e evoluir, em fases, até um projeto completo de ciência de
dados — com tabela de features sob regra anti-vazamento, análise exploratória
guiada por hipóteses, modelo de machine learning avaliado com honestidade,
previsão de demanda, segmentação, um produto interativo (dashboard com
simulador do modelo) e engenharia de software de verdade (testes automatizados
e CI).

A pergunta de negócio que costura o projeto inteiro é uma só:

> **O que faz um pedido atrasar — e dá para saber disso no momento da compra?**

Ela importa porque o dado responde o custo do atraso: pedidos entregues no
prazo têm nota média **4,29**; os atrasados, **2,27** (avaliação mais recente
por pedido, régua de atraso por data — o valor original, 2,57, foi corrigido
no ciclo C1–C4, seção 9). Atraso é o maior fator mensurável de insatisfação
do cliente — prever atraso é prever insatisfação.

### 1.2 Objetivos

1. **Fundação sólida de dados:** ETL reproduzível dos CSVs para um SQLite
   modelado (chaves, índices), com consultas SQL analíticas — inclusive CTEs e
   window functions — respondendo perguntas clássicas de e-commerce (receita,
   ticket, categorias, estados, pagamentos, logística, recorrência).
2. **Preparar os dados para modelagem sem vazamento:** construir uma tabela de
   features (1 linha por pedido entregue) usando **apenas** informações
   conhecidas antes da entrega, incorporando geolocalização (distância real
   vendedor → cliente) a partir de um arquivo bruto de ~1 milhão de coordenadas.
3. **Entender antes de modelar:** EDA no formato hipótese → resultado →
   conclusão, para descobrir o que explica o atraso antes de treinar qualquer
   modelo.
4. **Modelar com avaliação honesta:** prever o atraso no momento da compra com
   divisão temporal (treinar no passado, testar no futuro), métricas adequadas
   a uma base desbalanceada (PR-AUC e ranking de risco, não acurácia) e leitura
   explícita do que o modelo é — e do que ele não é.
5. **Ampliar o repertório analítico:** previsão de demanda semanal com backtest
   temporal e segmentação de vendedores com clusterização, cada uma com método,
   critério de recorte e limitações declarados.
6. **Virar produto:** um dashboard interativo (Streamlit) que apresenta os
   resultados e inclui um **simulador** que carrega o modelo treinado e estima
   o risco de atraso de um pedido hipotético.
7. **Fechar com engenharia:** suíte de testes automatizados (incluindo teste de
   regressão dos bugs encontrados), CI no GitHub Actions, logging padronizado
   e Dependabot — para o projeto ser reproduzível e defensável, não apenas
   "funcionar na máquina do autor".

### 1.3 O que o projeto deliberadamente não é

- Não é um estudo sobre o e-commerce brasileiro atual: os dados são de
  2016–2018 (ver Limitações, seção 6).
- Não promete um modelo "preciso": os sinais individuais de atraso são fracos
  (nenhuma correlação acima de |0,07|) e o resultado é apresentado como
  **ranking de risco**, não como oráculo de pedidos individuais.

---

## 2. Arquitetura e pipeline

### 2.1 Fontes de dados

O dataset da Olist tem 9 arquivos CSV. O projeto usa 7 tabelas no banco
principal e, a partir da Fase 1, também o arquivo de geolocalização:

| Tabela no banco | Linhas |
|---|---|
| pedidos | 99.441 |
| itens_pedido | 112.650 |
| pagamentos | 103.886 |
| clientes | 99.441 |
| avaliacoes | 99.224 |
| produtos | 32.951 |
| vendedores | 3.095 |
| **Total nas 7 tabelas** | **550.688** |
| geolocalização (CSV bruto, agregado na Fase 1) | 1.000.164 |

Período dos pedidos: 04/set/2016 a 17/out/2018. A tabela de tradução de
categorias é usada no ETL (merge com produtos). O banco SQLite gerado
(`data/olist.db`) tem ~114 MB e **não é versionado** (nem os CSVs brutos);
o que é versionado são o código, os relatórios, o artefato do modelo e os
agregados leves em `data/processed/`.

### 2.2 Pipeline

```
CSVs do Kaggle
   │
   ▼
src/etl.py ──────────────► data/olist.db (SQLite, schema em sql/schema.sql)
   │                              │
   │                              ├──► src/analise.py ──► sql/consultas.sql (Q1–Q11)
   │                              │         + consultas_avancadas.sql (QA1–QA3)
   │                              │         └──► output/resumo_resultados.md + dashboard.html
   │                              │
   ├──► src/geo.py ────────► tabela geo_prefixo (mediana por prefixo de CEP)
   │                              │
   └──► src/features.py ───► tabela features_pedido (96.476 × 22) + CSV
                                      │
                                      ├──► notebooks/01_eda.ipynb ──► output/eda_achados.md
                                      ├──► src/treinar_modelo.py + notebooks/02_modelo_atraso.ipynb
                                      │         └──► models/modelo_atraso.joblib + metricas_modelo.json
                                      ├──► notebooks/03_previsao_demanda.ipynb ──► output/previsao_resultados.md
                                      └──► notebooks/04_segmentacao_vendedores.ipynb
                                                └──► data/processed/vendedores_segmentados.csv

models/*.joblib/json + agregados de data/processed/
   └──► app/streamlit_app.py (dashboard + simulador) ◄── src/gerar_agregados_app.py

tests/ (pytest, herméticos) + .github/workflows/ci.yml (GitHub Actions) + Dependabot
```

### 2.3 Camadas do repositório

```
├── sql/
│   ├── schema.sql              # 7 tabelas, chaves primárias/estrangeiras, índices
│   ├── consultas.sql           # 11 consultas analíticas comentadas (Q1–Q11)
│   └── consultas_avancadas.sql # CTEs e window functions (QA1–QA3)
├── src/
│   ├── db.py          # camada de acesso a dados: centraliza caminho/conexão do SQLite
│   ├── etl.py         # CSVs → SQLite (+ geo_prefixo, via geo.py)
│   ├── geo.py         # agregação da geolocalização por prefixo de CEP (mediana) + haversine
│   ├── features.py    # gera a tabela features_pedido (anti-vazamento)
│   ├── analise.py     # executa as consultas e gera o dashboard HTML estático
│   ├── treinar_modelo.py      # treina/avalia o modelo de atraso (seed 42) e salva o artefato
│   ├── gerar_agregados_app.py # gera os agregados leves que o app Streamlit lê
│   ├── texto.py               # Fase 8: limpeza/normalização de texto e máscara de PII
│   ├── exportar_rotulos.py    # Fase 8: consolida os rótulos manuais (só ids + tema)
│   └── classificar_avaliacoes.py # Fase 8: duelo de classificadores de temas + agregados
├── notebooks/         # 01 EDA · 02 modelo · 03 previsão · 04 segmentação (executados, com outputs)
├── models/            # modelo_atraso.joblib (Pipeline completo) + metricas_modelo.json
├── app/               # dashboard Streamlit (6 seções) + simulador do modelo
├── tests/             # suíte pytest hermética (69 testes)
├── data/processed/    # features_pedido.csv, vendedores_segmentados.csv, agregados do app
└── output/            # relatórios em texto de cada fase (a fonte dos números deste documento)
```

Decisões de arquitetura que valem registrar:

- **`src/db.py` como camada de acesso:** caminho e conexão do SQLite ficam num
  lugar só; migrar para DuckDB/PostgreSQL seria uma troca localizada.
- **Tudo que é ajustado é ajustado só no treino:** imputação, one-hot e escala
  do modelo vivem dentro de um `Pipeline` do scikit-learn, ajustado apenas no
  conjunto de treino — a mesma disciplina anti-vazamento das features, aplicada
  ao pré-processamento.
- **O app não lê o banco de 114 MB:** lê agregados leves e versionados de
  `data/processed/` (gerados por `src/gerar_agregados_app.py` a partir das
  fontes de cada fase) e o JSON de métricas. Nenhum número de resultado é
  digitado na mão no código do app.
- **Reprodutibilidade como cadeia:** Python 3.12 fixo no CI + pin de versão do
  scikit-learn no `requirements.txt` (ver bug nº 6, seção 4).

---

## 3. Funcionalidades entregues por fase

### Projeto original (21/dez/2026) — a fundação

- **ETL** (`src/etl.py`): leitura dos CSVs com Pandas, renomeação de colunas
  para português, merge de produtos com a tradução de categorias e carga no
  SQLite na ordem correta (dimensões antes dos fatos), executando o
  `schema.sql` (7 tabelas com chaves primárias/estrangeiras e índices;
  dimensões × fatos, no espírito de um modelo dimensional).
- **11 consultas analíticas em SQL** (`sql/consultas.sql`, Q1–Q11): receita e
  pedidos por mês, ticket médio, top categorias, receita por estado, formas de
  pagamento, nota no prazo × atrasado (`CASE WHEN`), tempo médio de entrega por
  estado (`julianday`), clientes recorrentes (subconsulta sobre
  `customer_unique_id` — a pessoa, não o cadastro do pedido), top vendedores,
  pedidos por status e peso do frete por categoria.
- **Dashboard HTML estático** (`src/analise.py` + Plotly): executa as
  consultas, salva a auditoria em `output/resumo_resultados.md` e gera o
  `dashboard.html` autocontido (7 gráficos + KPIs), que abre em qualquer
  navegador sem servidor.

### Fase 1 — Arquitetura, geolocalização e `features_pedido`

- **Reorganização:** criação de `src/db.py`, das pastas `notebooks/` e `app/`
  (cada uma com seu README), sem quebrar o pipeline original — a regressão foi
  conferida rerodando o pipeline antigo numa cópia: receita de
  **R$ 13.221.498,11**, ticket de **R$ 137,04** e arquivo de resultados
  idêntico ao anterior.
- **Geolocalização** (`src/geo.py`): o CSV bruto (1.000.164 linhas; média de
  52,6 coordenadas por prefixo, máximo 1.146) foi agregado por prefixo de CEP
  usando a **mediana** de latitude/longitude → tabela `geo_prefixo` com
  **19.015 prefixos**. Distância vendedor → cliente pela fórmula de
  **haversine**, só com a biblioteca padrão do Python. Cobertura: 98,95% dos
  prefixos de clientes com correspondência na base.
- **Consultas avançadas** (`sql/consultas_avancadas.sql`): QA1 — ranking de
  vendedores por taxa de atraso com `RANK()` e mínimo de 50 pedidos (pior
  vendedor: 30,14% de atraso); QA2 — receita mensal com média móvel de 3 meses
  e variação (`AVG`/`LAG OVER`); QA3 — tempo de entrega por estado com média,
  p50 e p90 (percentil montado com `ROW_NUMBER`/`COUNT OVER`, porque o SQLite
  não tem função de percentil pronta; AM tem a maior média: 26,4 dias).
- **`features_pedido`** (`src/features.py`): 1 linha por pedido **entregue com
  data de entrega** — **96.476 linhas × 22 colunas**, alvo `atrasado` com
  **7.827 positivos (8,11%)**. Gravada como tabela no banco e exportada para
  `data/processed/features_pedido.csv`.
  - **Regra anti-vazamento:** só entram features conhecidas **antes** da
    entrega (valor, frete, frete/preço, itens, vendedores, peso, volume, preço
    médio, prazo prometido, tempo até a aprovação, distância, mesmo estado,
    estado do cliente, categoria e pagamento principais, mês/dia da semana da
    compra, parcelas). A tabela de avaliações **nem é lida** pelo script; a
    data de entrega real serve apenas para construir o alvo.
  - **Regras de agregação (pedido → 1 linha):** distância média e máxima entre
    os vendedores **distintos** do pedido; vendedor principal, categoria
    principal e pagamento principal definidos pela maior soma de
    preço/valor.
  - **Nulos tratados:** tempo de aprovação imputado pela mediana (14
    pedidos); peso/dimensões de 2 produtos imputados pela mediana; 1 pedido
    sem pagamento vira `sem_pagamento`/0 parcelas; a distância fica nula em
    476 pedidos (0,49%) de propósito — CEP sem geolocalização é informação, e
    a decisão de imputação ficou para a Fase 3.

### Fase 2 — EDA: o que explica o atraso

Notebook `notebooks/01_eda.ipynb` (24 células, executado do zero, outputs
salvos), no formato **hipótese → resultado → conclusão**, sobre a
`features_pedido`. Resumo em `output/eda_achados.md`. Método: volumes mínimos
(100 pedidos/estado, 500/categoria), avaliação mais recente por pedido, nota
usada só como desfecho (nunca como explicação — seria vazamento). Os achados
estão na seção 5.1.

### Fase 3 — Modelo de previsão de atraso

`src/treinar_modelo.py` (reproduzível, seed 42 — duas execuções geraram
métricas idênticas) + notebook `notebooks/02_modelo_atraso.ipynb`. Relatório:
`output/modelo_resultados.md`; métricas completas em
`models/metricas_modelo.json`.

- **Divisão temporal estrita:** treino ≤ 2017 (43.698 pedidos; 2.882 atrasos =
  6,60%); teste = 2018 (52.778 pedidos; 4.945 atrasos = 9,37%). Sem
  embaralhar: o uso real é treinar no passado e prever o futuro — e a divisão
  expôs a **mudança de regime** (a taxa de atraso subiu de 6,6% para 9,4%
  entre os períodos), que uma divisão aleatória esconderia.
- **Features:** 17 numéricas + 3 categóricas (`estado_cliente`,
  `categoria_principal`, `pagamento_principal`). Não há coluna de estado do
  vendedor na tabela — a origem entra pela flag `mesmo_estado`. `ano_compra`
  foi excluído por ser o próprio eixo da divisão.
- **Tratamentos:** distância > 4.500 km → ausente (ver bug nº 3); flag
  `distancia_ausente` (480 pedidos) + imputação pela mediana do treino; todo o
  pré-processamento ajustado só no treino, dentro dos Pipelines.
- **Modelos comparados:** baseline "sempre no prazo", Regressão Logística,
  Random Forest e HistGradientBoosting — escolhido por **PR-AUC + ranking**.
  Artefato final: o Pipeline completo em `models/modelo_atraso.joblib`
  (~300 KB), testado carregando do zero num processo separado. Resultados na
  seção 5.2.

### Fase 4 — Previsão de demanda e segmentação de vendedores

**Frente A — previsão de demanda semanal** (`notebooks/03_previsao_demanda.ipynb`;
`output/previsao_resultados.md`):
- Série de pedidos por semana de compra. Semanal, e não mensal (~25 pontos),
  porque a mensal não sustentaria backtest.
- **Recorte com critério explícito:** seg 02/jan/2017 a seg 13/ago/2018 —
  **85 semanas, 97.891 pedidos (98,4% da base)**, receita de itens de
  R$ 13.404.713 no período; correlação semanal pedidos × receita de 0,986.
  (O porquê do corte está no bug nº 5, seção 4.)
- **Backtest temporal de origem única:** treino de 73 semanas; teste = as 12
  últimas (28/mai a 13/ago/2018; média real de 1.528 pedidos/semana).
  Métodos: média móvel de 4 semanas (recursiva), Holt-Winters com tendência,
  Holt-Winters com tendência amortecida e ingênua (último valor).
- **Previsão final:** vencedor reajustado nas 85 semanas → 8 semanas com média
  de **1.922 pedidos/semana** (soma de 15.375), com a ressalva escrita de que é
  demonstração de método sobre dados de 2018.

**Frente B — segmentação de vendedores** (`notebooks/04_segmentacao_vendedores.ipynb`;
`output/segmentacao_resultados.md`):
- **Por que vendedores, e não clientes:** a recorrência de clientes é de
  **3,12%** (2.997 de 96.096) — sem frequência, RFM/churn de clientes não se
  sustenta. Quem tem comportamento repetido e acionável é o vendedor.
- Base: vendedores com pedidos entregues (2.970); nota = avaliação mais
  recente por pedido, restrita a pedidos de vendedor único (pedidos
  multi-vendedor são só 1,3% dos pedidos). **Corte de ≥ 30 pedidos entregues →
  627 vendedores elegíveis** (21,1% dos 2.970), cobrindo 84,6% dos pedidos
  entregues e 77,1% da receita entregue. 1 vendedor teve a distância imputada
  pela mediana dos elegíveis.
- **K-Means** com log1p + StandardScaler, seed 42; k testado de 3 a 6 e
  escolhido pela silhueta. Artefato: `data/processed/vendedores_segmentados.csv`
  (627 linhas, versionado).

### Fase 5 — Dashboard Streamlit com simulador do modelo

`app/streamlit_app.py` — a vitrine interativa do projeto (o `dashboard.html`
segue existindo como relatório estático). Cinco seções, cada uma lendo o
arquivo-fonte da sua fase:

1. **Visão geral** — KPIs (96.476 pedidos entregues, receita de R$ 13,22 mi,
   ticket de R$ 137,04, atraso de 8,11%, nota 4,29 no prazo × 2,57 atrasado) e
   os gráficos da EDA (atraso por estado, atraso por faixa de distância).
2. **Modelo de atraso** — métricas lidas de `models/metricas_modelo.json`, com
   a leitura honesta (fila de prioridade, não oráculo).
3. **Simulador** — carrega `models/modelo_atraso.joblib` **sem retreinar** e
   estima o risco de um pedido hipotético montado num formulário com o schema
   exato do treino (defaults = medianas do treino; derivadas
   `frete_sobre_preco` e `preco_medio_item` calculadas como na Fase 1;
   distância desconhecida ativa a flag `distancia_ausente`). O escore é
   traduzido em **faixas de risco ancoradas na taxa real do teste de 2018**
   (ver bug nº 7): baixo (≤ 0,20) → 3,7% atrasaram de fato; moderado
   (0,20–0,50) → 8,3%; alto (> 0,50) → 16,6%.
4. **Previsão de demanda** — série semanal, previsão de 8 semanas e tabela do
   backtest, com a ressalva do colapso do registro em ago/2018.
5. **Segmentação de vendedores** — dispersão volume × atraso dos 627
   vendedores colorida por cluster + tabela de perfis dos 5 clusters.

Validação da fase: carga do artefato reproduzindo exatamente as métricas da
Fase 3; `streamlit.testing.v1.AppTest` rodando as 5 seções e o submit do
simulador sem exceções; subida real do servidor headless com health check OK
(HTTP 200); cenários de sanidade do simulador na direção esperada (seção 5.5).

### Fase 6 — Testes, CI, logging e Dependabot

- **Suíte pytest hermética** (`tests/`, 34 testes): roda sem o banco de
  ~114 MB e sem os CSVs brutos (nenhum dos dois é versionado), com fixtures
  sintéticas pequenas criadas pelos próprios testes.
  - *Geolocalização (7):* haversine contra valores conhecidos (1° de latitude
    no equador; SP–RJ entre 345–370 km; simetria; ponto zero), consistência
    entre o haversine escalar (`geo.py`) e o vetorizado (`features.py`), e
    agregação por prefixo com mediana (um outlier grosseiro de −50° no CSV
    sintético não arrasta o centro do CEP).
  - *Regressão do CEP (6):* a normalização do zero à esquerda travada em
    testes dedicados — `9790` → `09790` (inteiro, float, texto e NaN).
  - *Regras de features (13):* distância > 4.500 km vira ausente + flag;
    exatamente 4.500 km é válida (a regra é estrita); divisão temporal de
    `preparar()`; derivadas do simulador; e `montar_features` de ponta a
    ponta num SQLite temporário com 2 pedidos calculados à mão — incluindo
    cliente com o CEP gravado como inteiro `9790` no banco, vendedor
    principal por maior preço, pedido sem pagamento e aprovação imputada pela
    mediana.
  - *Artefato do modelo (8):* o joblib é carregado e exercitado pela mesma
    função do simulador — schema do simulador idêntico ao do treino, métricas
    registradas conferindo com o código de treino, checagem anti-vazamento
    rodando como teste, escores em (0, 1) e a ordenação difícil > fácil. Os
    testes fixam o **contrato** (schema, intervalo, ordenação), não valores
    exatos de escore — um retreino legítimo não deve quebrar a suíte à toa.
  - *Dados locais (2, `skipif`):* com o banco presente, conferem os números
    de referência (96.476 pedidos, 7.827 atrasos, 19.015 prefixos). No CI são
    pulados, não falham.
  - Resultado: **34 passed** localmente (com banco); **32 passed + 2 skipped**
    numa cópia limpa simulando o CI.
- **CI (GitHub Actions):** `.github/workflows/ci.yml` roda a suíte a cada push
  e pull request para a `main`, com **Python 3.12 fixo** (o teto compatível
  com o pin do scikit-learn), instalando o `requirements.txt` + pytest.
  Primeiro run real: **sucesso** (run 52119555681, job de testes em 34s).
  Badge no topo do README.
- **Logging padronizado:** os `print()` de progresso de `src/` viraram o
  módulo `logging` (um logger por módulo, nível INFO, formato com timestamp)
  nos 6 scripts (`etl.py`, `geo.py`, `features.py`, `treinar_modelo.py`,
  `gerar_agregados_app.py`, `analise.py`) — comportamento idêntico, provado
  rodando os scripts leves após a troca.
- **Dependabot:** `.github/dependabot.yml` (pip, semanal) — atualizações de
  dependência chegam como pull requests e passam pelo CI antes de qualquer
  merge. É a mitigação estrutural do bug nº 6: se um scikit-learn novo voltar
  a não abrir o modelo, o PR nasce com a suíte vermelha.
  - *Atualização (27/12/2026):* os 5 primeiros PRs do Dependabot foram
    mergeados, um por um e sempre com o CI verde — matplotlib >=3.11.2,
    scipy >=1.18.1, statsmodels >=0.15.0, plotly >=7.3.0 e
    pandas >=3.1.2. O PR do pandas (salto de versão maior, 2 → 3) passou
    ainda por uma validação local completa antes do merge, porque a suíte
    do CI é hermética (sem o banco real): pipeline regenerado contra o
    banco local reproduziu exatamente as 96.476 linhas e os 7.827 atrasos
    (8,11%) da Fase 1, o artefato carregado reproduziu as métricas das
    Fases 3/5 (ROC-AUC 0,670; PR-AUC 0,172) e os escores do simulador
    (18,0% no cenário fácil × 79,6% no difícil), com a suíte completa em
    34 passed. O pin `scikit-learn==1.5.2` segue intacto.
- **O que a suíte não cobre** (declarado no README): os notebooks (a validação
  deles é a execução registrada em cada fase), a interface do Streamlit além
  do AppTest da Fase 5, e o desempenho do modelo em dados novos.

---

## 4. Principais bugs e problemas encontrados — e corrigidos

Esta é a seção que mais diferencia o projeto: cada problema abaixo foi
encontrado nos dados ou no código, medido, corrigido (ou isolado e
documentado) e, quando cabível, travado por um teste.

### Bug 1 — CEP sem o zero à esquerda (o mais grave)

- **Sintoma:** o prefixo de CEP era lido pelo Pandas como número e perdia o
  zero à esquerda (`09790` virava `9790`). A junção com a tabela de
  geolocalização falhava para todos os CEPs iniciados em 0.
- **Impacto medido:** sem a correção, **50,6% dos pedidos ficariam sem
  distância** calculada — metade da feature mais importante da frente
  geográfica simplesmente não existiria.
- **Correção:** normalização para texto de 5 dígitos no ETL e, dentro de
  `features.py`, `printf('%05d')` na junção. A correspondência de prefixos de
  clientes subiu para **14.837 de 14.994 (98,95%)**.
- **Trava:** na Fase 6, o bug ganhou **teste de regressão** dedicado
  (`tests/test_etl_cep.py`) — se alguém "limpar" a normalização achando que é
  detalhe, a suíte quebra na hora.

### Bug 2 — Coordenadas de geolocalização erradas no arquivo original

- **Sintoma:** o CSV de geolocalização da Olist tem, em média, 52,6
  coordenadas por prefixo de CEP (máximo 1.146), incluindo pontos errados e
  duplicados.
- **Tratamento:** agregação por prefixo usando a **mediana** de
  latitude/longitude, que é robusta a outliers — a média seria arrastada pelos
  pontos errados. Decisão travada por teste na Fase 6 (outlier de −50° no CSV
  sintético não move o centro calculado).

### Bug 3 — Prefixos com mediana fora do Brasil e distâncias impossíveis

- **Sintoma:** mesmo com a mediana, **8 dos 19.015 prefixos** têm coordenadas
  fora do Brasil no arquivo original, gerando **4 pedidos com distância
  > 4.500 km** (máxima de 8.678 km — impossível dentro do país).
- **Tratamento:** os valores **não foram alterados em silêncio**. Na EDA,
  esses 4 pedidos foram excluídos apenas da análise de distância, contados e
  declarados. No modelo (Fase 3), distância > 4.500 km virou **ausente** (com
  a flag `distancia_ausente` e imputação pela mediana do treino) em vez de
  apagar o pedido. A regra é estrita e testada: exatamente 4.500 km continua
  sendo distância válida.

### Bug 4 — Vazamento de dados (leakage): evitado por desenho

- **Risco:** a nota do cliente e a duração real da entrega "preveriam" o
  atraso quase perfeitamente — porque são **consequência** dele. Usá-las como
  features produziria um modelo com métricas lindas e utilidade zero (no
  momento da compra, nenhuma das duas existe).
- **Desenho:** a `features_pedido` só contém o que é conhecido **antes** da
  entrega; o script de features **nem lê** a tabela de avaliações; a data de
  entrega real é usada apenas para construir o alvo. A mesma disciplina foi
  aplicada ao pré-processamento do modelo (ajustado só no treino, dentro do
  Pipeline) e à divisão temporal (treinar no futuro para "prever" o passado
  seria outro vazamento). Na Fase 6, a checagem anti-vazamento virou teste
  automatizado.

### Bug 5 — O colapso do registro de compras em agosto de 2018

- **Descoberta (Fase 4):** ao montar a série de demanda, o fluxo de compras
  **colapsa a partir de 23/ago/2018**: de ~250 pedidos/dia para praticamente
  zero. Setembro e outubro de 2018 somam só **20 pedidos residuais** (19
  cancelados, 1 enviado, nenhum entregue), e a semana de 20/ago já está
  contaminada pela queda. Na outra ponta, 2016 é esparso (329 pedidos no ano
  inteiro). As duas pontas são **artefato de coleta/extração, não demanda**.
- **Correção:** recorte explícito e documentado da série utilizável —
  **85 semanas (02/jan/2017 a 13/ago/2018), 97.891 pedidos (98,4% da base)** —
  em vez de treinar a previsão sobre um "fim do mundo" que nunca aconteceu.
  Quem usasse a série bruta concluiria que o marketplace morreu em 2018.

### Bug 6 — Incompatibilidade de versão do scikit-learn (o artefato que não abria)

- **Sintoma (Fase 5):** ao carregar `modelo_atraso.joblib` num ambiente novo,
  o `joblib.load` quebrou com `AttributeError: Can't get attribute
  '_RemainderColsList'`. O artefato foi serializado com o **scikit-learn
  1.5.2** (a versão fica gravada no pickle, `_sklearn_version`), e as versões
  1.6+ removeram essa classe interna do `ColumnTransformer`. Ou seja: **quem
  instalasse o projeto com o `requirements.txt` sem pin receberia um sklearn
  que não abre o modelo** — modelo salvo sem a versão que o gerou registrada
  não é artefato, é armadilha.
- **Correção:** pin `scikit-learn==1.5.2` no `requirements.txt`, com o motivo
  comentado no próprio arquivo (e a instrução: ao retreinar com um sklearn
  mais novo, atualizar o pin junto). Com o pin, a carga reproduziu
  **exatamente** as métricas da Fase 3 no teste de 2018.
- **Mitigação estrutural (Fase 6):** Python fixo no CI + Dependabot — uma
  atualização que volte a quebrar a leitura do artefato aparece como PR com a
  suíte vermelha, não como surpresa na máquina de quem clonou o projeto.

### Bug 7 — O escore do modelo não é probabilidade calibrada

- **Sintoma (Fase 5):** o HistGradientBoosting foi treinado com pesos
  balanceados (a classe positiva é só ~8%), o que desloca os escores para
  cima: o pedido típico marca **19,7%** no simulador, embora a taxa real de
  atraso seja **8,11%**. Exibir esse número como "probabilidade de atraso"
  seria mentir com a interface.
- **Tratamento:** em vez de esconder, o app traduz o escore em **faixas de
  risco ancoradas na taxa real observada no teste de 2018** para cada faixa:
  baixo (≤ 0,20) → 3,7% atrasaram de fato; moderado (0,20–0,50) → 8,3%;
  alto (> 0,50) → 16,6%. Faixa sem taxa observada atrás é só nome bonito.
  Calibrar de verdade (`CalibratedClassifierCV`) está registrado como evolução
  futura (seção 8) — não fingido como feito.

### Bug 8 — Não-determinismo na regeneração de artefatos

- **Sintoma (Fase 6):** ao rodar `gerar_agregados_app.py` e `analise.py` para
  validar a troca de logging, os artefatos gerados diferiram das versões
  commitadas em detalhes: último dígito de floats nos JSONs, ordem de
  categorias empatadas e o `dashboard.html` regenerado com outra versão do
  Plotly. Regenerar esses artefatos hoje **não é bit a bit reprodutível**.
- **Tratamento:** os três arquivos foram restaurados às versões commitadas
  para o commit da fase conter só o que era da fase, e o comportamento ficou
  registrado aqui e no README. (Os pipelines de features e de treino, esses
  sim, são determinísticos: seed 42 e métricas idênticas em reexecução.)

### Problemas menores e armadilhas de granularidade (mapeados e tratados)

- **96.478 × 96.476 pedidos entregues:** o dashboard conta 96.478 por
  `status = 'delivered'`; a `features_pedido` tem 96.476 porque o critério é
  ter data de entrega. A conta fecha: 8 pedidos `delivered` não têm data de
  entrega (alvo indefinido) e 6 `canceled` têm → 96.478 − 8 + 6 = 96.476.
- **Pedidos multi-item e multi-vendedor:** 9.803 pedidos têm mais de um item e
  1.278 têm mais de um vendedor — daí as regras explícitas de agregação da
  Fase 1 (distância média/máxima entre vendedores distintos; principal =
  maior soma de preço).
- **Avaliações múltiplas:** 547 pedidos têm mais de uma avaliação; o critério
  adotado é a **mais recente** (é a que reflete a experiência final).
- **Pedidos sem entrega:** 2.965 pedidos não têm data de entrega — fora da
  base de modelagem, porque sem entrega não existe alvo.
- **Produtos sem categoria:** 610 produtos — tratados com `LEFT JOIN` nas
  consultas para não perder itens.
- **Sazonalidade anual não estimável (Fase 4):** tentar ajustar sazonalidade
  de 52 semanas com 73 semanas de treino foi recusado pelo statsmodels (exige
  ≥ 2 ciclos completos, 104 semanas) — e, honestamente, "aprender" a Black
  Friday a partir de um único novembro seria vender ruído como padrão. A
  tentativa e o motivo do descarte estão registrados no relatório da fase.

---

## 5. Resultados principais

### 5.1 EDA — o que explica o atraso (Fase 2)

Base: 96.476 pedidos entregues, 7.827 atrasados (8,11%).

- **O atraso é geográfico (estado do cliente):** AL **23,93%**, MA 19,67%,
  PI 15,97%, CE 15,32%, SE 15,22% — contra SP 5,89%, MG 5,62% e PR 5,00%
  (mínimo de 100 pedidos/estado). Um pedido para Alagoas atrasa ~4× mais que
  um para São Paulo.
- **A origem também importa:** vendedores do MA atrasam 23,20%; SP concentra
  68.393 pedidos (71% da base) e atrasa 8,77% (acima da média); origens mais
  pontuais: GO 4,02%, RS 4,32%, MT 4,44%. Pedidos no **mesmo estado** atrasam
  **6,06%**; **interestaduais, 9,27%**.
- **Atraso derruba a nota; frete caro, não:** nota média **4,29** (no prazo) ×
  **2,57** (atrasado) — queda de 1,73 ponto, com a avaliação mais recente de
  cada pedido (95.830 pedidos avaliados). A nota por faixa de frete/preço é
  praticamente plana (4,20 → 4,11; Spearman −0,031).
- **Distância: padrão claro, força individual fraca:** a taxa sobe de forma
  monotônica por faixa — 6,43% (≤ 100 km) → 13,65% (2.000–3.000 km) — mas o
  Spearman distância × atraso é só **+0,059**. Base da análise: 95.996 pedidos
  (excluídos os 476 sem distância e os 4 > 4.500 km).
- **Prazo prometido tem relação inversa com o atraso (hipótese inicial
  refutada):** prazo ≤ 10 dias atrasa **17,30%**; prazo > 40 dias, só
  **2,46%** (Spearman −0,047). Não é erro: o prazo já embute a dificuldade da
  rota — prazo folgado raramente estoura; prazo curto é promessa agressiva.
- **Categoria quase não separa:** de 5,43% (malas_acessorios) a 9,87%
  (eletronicos) entre as 26 categorias com ≥ 500 pedidos. A hipótese "produto
  pesado atrasa mais" foi refutada.
- **Nenhuma feature sozinha explica o atraso:** as maiores correlações com o
  alvo são distancia_km_media (+0,059), distancia_km_max (+0,058),
  mesmo_estado (−0,056) e prazo_prometido_dias (−0,047) — **nenhuma passa de
  |0,06|**. Sinais fracos e complementares: é o cenário que justifica um
  modelo multivariado avaliado por ranking, não por acurácia.

Achados do projeto original que continuam válidos: receita de **R$ 13,22
milhões** e ticket médio de **R$ 137,04** nos pedidos entregues; SP concentra
**38,3% da receita** (R$ 5,07 milhões, 40.501 pedidos) e tem o menor tempo
médio de entrega (**8,8 dias**, contra 26,4 dias no AM); cartão de crédito
responde por **78,3% do valor pago**; pico histórico na **Black Friday de
nov/2017** (7.289 pedidos entregues, R$ 987,8 mil no mês); recorrência de
apenas **3,12%** dos clientes (2.997 de 96.096).

> **Nota de método (duas notas para o mesmo fenômeno):** o relatório original
> do projeto (consulta Q6, sobre **todas** as avaliações: 89.944 no prazo ×
> 6.409 atrasadas) registra nota média de **2,27** para os atrasados. A EDA da
> Fase 2, usando a **avaliação mais recente de cada pedido** (95.830 pedidos
> avaliados), registra **2,57**. São dois recortes diferentes do mesmo
> fenômeno — a conclusão é idêntica (queda de ~1,7–2,0 pontos) — e este
> documento usa o número da EDA (2,57) ao falar das fases de evolução,
> mantendo o 2,27 identificado quando cita o relatório original.

### 5.2 Modelo de previsão de atraso (Fase 3)

Divisão temporal: treino ≤ 2017 (43.698 pedidos; 6,60% de atraso) × teste
2018 (52.778 pedidos; 9,37%).

| Modelo | Acurácia | ROC-AUC | PR-AUC | Recall@0,5 | Captura top 10% | Captura top 20% |
|---|---|---|---|---|---|---|
| baseline (sempre no prazo) | 0,906 | 0,500 | 0,094 | 0,000 | 10,0% | 20,0% |
| Regressão Logística | 0,761 | 0,637 | 0,144 | 0,364 | 17,7% | 34,6% |
| Random Forest | 0,906 | 0,632 | 0,142 | 0,000 | 18,4% | 33,5% |
| **HistGradientBoosting** | 0,754 | **0,670** | **0,172** | **0,404** | **22,7%** | **36,3%** |

- **A armadilha da acurácia, exposta pela própria tabela:** a baseline inútil
  ("nunca atrasa") tem a maior acurácia (0,906) com recall zero; o Random
  Forest empata na acurácia também com recall@0,5 = 0 (as probabilidades dele
  nunca chegam a 0,5, embora o ranking seja razoável). Com ~8% de positivos,
  acurácia não mede nada aqui — por isso a escolha foi por PR-AUC + ranking.
- **O vencedor como ranking de risco:** ordenando o teste pelo escore, os
  **10% de pedidos de maior risco concentram 22,7% de todos os atrasos reais
  (lift de 2,27×** sobre o aleatório); os 20% concentram 36,3%. Uso prático:
  fila de prioridade para acompanhamento/expedição — não bloquear pedidos
  individuais (a precisão no limiar 0,5 é 0,166).
- Matriz de confusão do vencedor (limiar 0,5): VP 1.999, FP 10.057, FN 2.946,
  VN 37.776.
- **Variáveis que mais importam** (importância por permutação, queda de
  PR-AUC): `prazo_prometido_dias` (0,0485), `estado_cliente` (0,0233),
  `mes_compra` (0,0147), `distancia_km_media` (0,0097) e `peso_total_g`
  (0,0073) — a mesma história da EDA: prazo, geografia e distância.

### 5.3 Previsão de demanda semanal (Fase 4, Frente A)

Backtest temporal (treino: 73 semanas; teste: as 12 últimas semanas do
recorte, com média real de 1.528 pedidos/semana):

| Método | MAE | RMSE | MAPE |
|---|---|---|---|
| **Média móvel 4s (recursiva)** | **286,32** | **345,31** | **20,14%** |
| Holt-Winters (tendência) | 369,80 | 440,07 | 22,15% |
| Holt-Winters (tendência amortecida) | 429,18 | 514,80 | 25,38% |
| Ingênua (último valor) | 573,92 | 659,38 | 34,49% |

- **A média móvel simples venceu os modelos de tendência neste backtest** —
  registrado com o motivo, sem virar lei: o treino termina em crescimento (os
  métodos de tendência extrapolam a inclinação), mas o teste começa com um
  mergulho (1.001 pedidos/semana) antes de subir para ~2.000; quem só olha o
  nível recente se adapta mais rápido.
- **Previsão final** (vencedor reajustado nas 85 semanas): 8 semanas entre
  1.892 e 1.953 pedidos/semana, **média de 1.922/semana, soma de 15.375** —
  demonstração de método sobre dados de 2018, não previsão de negócio atual.
- MAPE de ~20% significa ordem de grandeza para planejamento, não precisão
  fina.

### 5.4 Segmentação de vendedores (Fase 4, Frente B)

K-Means (log1p + StandardScaler, seed 42) sobre 627 vendedores elegíveis
(≥ 30 pedidos entregues). Silhuetas: k=3 → 0,178; k=4 → 0,184; **k=5 →
0,200**; k=6 → 0,193. A silhueta de 0,200 é **baixa** e é reportada como tal:
os clusters são segmentos de um contínuo, não "tipos puros" de vendedor.

| Cluster | n | Atraso | Nota | Ticket | Leitura |
|---|---|---|---|---|---|
| Locais de ticket baixo e frete pesado | 203 | 6,2% | 4,25 | R$ 80,55 | vendem perto e barato; o problema é o frete comer 31,2% do preço (margem, não entrega) |
| Alto atraso e pior nota | 69 | **17,7%** | **3,65** | R$ 117,71 | o cluster-problema: 2,3× a média de atraso dos elegíveis (7,7%), com volume comum (~72 pedidos) — é operação, não tamanho |
| Interestaduais eficientes | 208 | **5,5%** | 4,22 | R$ 149,09 | vendem a 753 km em média (só 15,7% no mesmo estado) e têm o **menor** atraso — distância sozinha não condena |
| Grandes vendedores | 124 | 8,2% | 4,14 | R$ 136,32 | a espinha dorsal (média de 364 pedidos, R$ 42,7 mil de receita); em volume absoluto, é deles que sai a maior parte dos atrasos |
| Premium de ticket alto | 23 | 7,1% | 4,27 | **R$ 707,35** | poucos e ricos: maior receita média (R$ 55,0 mil), frete de só 7,0% do preço — conta-chave |

Os dois achados que se conversam: existe um grupo pequeno e claramente
problemático (69 vendedores com 17,7% de atraso) — e vender longe **não**
implica atrasar (os interestaduais têm o menor atraso de todos).

### 5.5 Dashboard e simulador (Fase 5)

Cenários de sanidade do simulador (escore do modelo; faixas ancoradas na taxa
real de 2018, ver bug nº 7):

| Cenário | Escore | Faixa |
|---|---|---|
| Pedido típico (medianas do treino) | 19,7% | baixo |
| Fácil — SP, mesmo estado, prazo de 30 dias, 100 km | 18,0% | baixo |
| Difícil — AL, interestadual, prazo de 7 dias, 2.500 km | **79,6%** | alto |

O contraste está na direção que a EDA mostrou (geografia + prazo), com folga —
é esse comportamento, e não um valor decorado, que os testes da Fase 6
verificam.

---

## 6. Limitações honestas

Registro consolidado (o mesmo da seção "Limitações" do README):

- **Dados de 2016–2018.** O dataset da Olist é um retrato daquele período (e o
  registro de compras colapsa a partir de 23/ago/2018, o que limita a série de
  demanda utilizável a 85 semanas). Conclusões e modelo valem para esse
  recorte; nada aqui é uma afirmação sobre o e-commerce brasileiro de hoje.
  Some-se que o Olist é um dataset público muito conhecido: a diferenciação
  do projeto está na profundidade do tratamento, não na exclusividade dos
  dados.
- **O modelo é um ranking de risco, não um oráculo.** ROC-AUC de 0,628 e
  PR-AUC de 0,122 no teste de 2018 (baseline 0,077): útil para priorizar os
  pedidos com mais chance de atrasar (o top 10% de risco concentra 18,7% dos
  atrasos reais), insuficiente para cravar o destino de um pedido individual.
  Nenhuma variável isolada explica o atraso — e o dataset não tem estoque,
  transportadora nem clima, que provavelmente ajudariam. (Os valores
  originais — ROC-AUC 0,670, PR-AUC 0,172, captura de 22,7% — eram otimistas
  pelos motivos da seção 9: régua por timestamp e teste participando da
  seleção.)
- **O escore do modelo não é probabilidade calibrada.** O treino usou pesos
  balanceados, o que desloca os escores para cima (o pedido típico marca
  escore muito acima da taxa real de atraso, 6,77%). O app traduz o escore
  em faixas ancoradas na taxa real observada na **validação** (out–dez/2017);
  calibrar de verdade (ex.: `CalibratedClassifierCV`) é evolução registrada,
  não algo fingido como feito.
- **O artefato depende de versão.** O modelo salvo só abre com o scikit-learn
  1.5.2 (pin no `requirements.txt`); quem retreinar com outra versão precisa
  atualizar o pin junto. Pickle/joblib não é formato de intercâmbio estável
  entre versões.
- **App local.** O dashboard Streamlit roda localmente; não há deploy
  público. Uma versão pública leria só os agregados versionados e o modelo,
  sem o banco.
- **Segmentação de vendedores é descritiva.** O K-Means teve silhueta de
  0,201 (baixa): os 5 perfis são segmentos de um contínuo, úteis para
  conversa de negócio, não "tipos puros". Além disso, a segmentação cobre os
  vendedores relevantes (≥ 30 pedidos entregues), não os 3.095 — e é uma
  fotografia agregada de 2016–2018: quem piorou em 2018 aparece diluído na
  própria média.
- **O Radar de Insatisfação (Fase 8) mede quem comenta, não quem está
  insatisfeito.** Só 63,6% das avaliações únicas com nota ≤ 3 têm texto
  (12.842 de 20.193) — os percentuais de temas descrevem esse recorte. Duas
  das seis classes são fracas e tratadas como sinais direcionais:
  `atendimento_vendedor` (F1 0,250; precisão seletiva de 0,500 no limiar
  adotado) e `preco_frete` (F1 medido sobre apenas 5 exemplos do conjunto de
  ouro). A consistência do rotulador foi medida na re-rotulagem cega
  (01/jan/2027): Kappa de Cohen de 0,769, concordância substancial
  (seção 10.5).
- **Previsão de demanda é demonstração de método.** Backtest de origem única
  (uma foto, não um filme), série curta (85 semanas) sem sazonalidade anual
  estimável, e o período "previsto" é justamente onde o registro real definha
  pela extração. MAPE de ~20%: ordem de grandeza, não precisão fina.
- **Recorrência baixa limita análises de cliente.** Com só 3,12% de clientes
  recorrentes, RFM/churn de clientes não se sustenta nesta base — por isso a
  segmentação foi de vendedores.
- **Regeneração de artefatos não é bit a bit reprodutível** (bug nº 8):
  floats e ordenações de empates podem variar entre regenerações do dashboard
  estático e dos JSONs de agregados.

---

## 7. Como rodar

Pré-requisitos: **Python 3.12** (a versão do CI; o pin do scikit-learn foi
feito para esse ambiente) e os CSVs do dataset na pasta `data/` (download no
Kaggle: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce — os
arquivos `olist_*.csv`, `product_category_name_translation.csv` e
`olist_geolocation_dataset.csv`).

```bash
# 1. Instalar as dependências (respeite o pin do scikit-learn — ver bug nº 6)
pip install -r requirements.txt

# 2. Criar o banco e carregar os dados (ETL)
python src/etl.py

# 3. Análise original: consultas + dashboard HTML estático
python src/analise.py        # gera output/resumo_resultados.md e dashboard.html

# 4. Geolocalização e features (Fase 1)
python src/geo.py            # (re)cria a tabela geo_prefixo
python src/features.py       # (re)cria features_pedido + data/processed/features_pedido.csv

# 5. Modelo de atraso (Fase 3) — retreina e salva o artefato
python src/treinar_modelo.py # gera models/modelo_atraso.joblib + metricas_modelo.json

# 6. Notebooks das Fases 2–4 (EDA, modelo, previsão, segmentação)
#    abrir em notebooks/ e executar — os outputs salvos contam a análise

# 7. Agregados do app (Fase 5) e o dashboard Streamlit
python src/gerar_agregados_app.py
streamlit run app/streamlit_app.py

# 8. Radar de Insatisfação (Fase 8) — ambiente de NLP separado
python -m venv ~/venv-nlp
~/venv-nlp/bin/pip install -r requirements-nlp.txt
~/venv-nlp/bin/python src/classificar_avaliacoes.py

# 9. Testes (Fase 6 + correções + Fase 8)
pip install pytest
python -m pytest             # 69 testes; 2 pulam sem o banco local, por desenho
```

Ordem que importa: ETL → geo → features → (treino / notebooks) → agregados →
app. Os testes não dependem dessa ordem nem do banco (são herméticos); só os
2 testes de dados locais exigem o banco gerado no passo 2.

---

## 8. Evoluções futuras registradas

Registradas ao longo das fases — nenhuma fingida como feita:

- **Calibração do modelo:** `CalibratedClassifierCV` (Platt/isotônica)
  ajustado num conjunto de calibração posterior ao treino, para o simulador
  poder exibir probabilidade de verdade em vez de escore + faixa ancorada.
- **Deploy público do app:** versão do Streamlit lendo apenas os agregados
  versionados e o modelo (sem o banco de 114 MB), publicável no Streamlit
  Community Cloud.
- **Previsão de demanda com origens rolantes:** trocar o backtest de origem
  única por janelas rolantes, para uma comparação de métodos mais robusta; e,
  com uma série mais longa, estimar a sazonalidade anual hoje inviável.
- **Segmentação por janela temporal:** repetir os clusters por período para
  enxergar quem está piorando, em vez da fotografia agregada 2016–2018.
- **Formato de artefato estável entre versões:** avaliar ONNX/PMML para o
  modelo, ao custo de não serializar o pré-processamento junto — a lição do
  bug nº 6 aplicada ao formato.
- **Visão de coorte de clientes** para estudar a recorrência ao longo do tempo
  e **cruzamento receita × frete por estado** (a Q11 já cobre por categoria),
  herdados dos próximos passos do projeto original.
- **Migração do banco para PostgreSQL** mantendo as mesmas consultas, com a
  troca localizada em `src/db.py` — e automação/agendamento da atualização
  dos artefatos.
- **Consistência do rotulador da Fase 8 (medida em 01/jan/2027):**
  re-rotulagem cega de 30 comentários do conjunto de ouro, 3 dias após a
  rotulagem original — concordância de 83,3% (25/30) e Kappa de Cohen de
  0,769 (substancial). Era a última medida de qualidade que faltava ao
  Radar de Insatisfação.

---

## 9. Ciclo de correções C1–C4 (29/dez/2026) — o que estava errado e o que mudou

Com o projeto "pronto" (Fase 7), o código passou por uma **revisão cruzada**
(processo descrito na seção 11). A revisão encontrou problemas reais — nenhum
cosmético: a definição do alvo era inconsistente, o conjunto de teste
participava das decisões que deveria julgar, e partes do projeto ainda liam
números da régua antiga. O ciclo de correções foi organizado por camada do
pipeline (dados → modelo → agregados/app → SQL) e executado em quatro etapas,
cada uma com commit próprio e CI verde. Esta seção é o registro consolidado,
com os números **antes × depois** onde a comparação é didática.

### C1 — Dados, ETL e features: a régua única de atraso

**O problema.** O alvo `atrasado` era calculado por **timestamp**: quem recebia
no dia prometido, mas depois do horário estimado, contava como atrasado. A
definição de negócio é por **data** (recebeu depois do dia prometido = atrasou).

**A correção.** Régua única por data em todo o projeto
(`date(entrega) > date(estimada)`, com estimada obrigatoriamente preenchida),
`features_pedido` regenerada e dois preparos estruturais: a imputação de
`tempo_aprovacao_horas` saiu da tabela e foi para dentro do Pipeline do modelo
(ajustada só no treino), e o ETL passou a carregar as colunas de comentário
das avaliações (`titulo_comentario`/`mensagem_comentario`, texto em branco
virando NULL) — o que viabilizou a Fase 8 sem um segundo rebuild da base.

| Medida | Antes (timestamp) | Depois (data) |
|---|---|---|
| Pedidos atrasados | 7.827 | **6.535** |
| Taxa de atraso | 8,11% | **6,77%** |
| Nota média do atrasado | 2,57 | **2,27** |
| Nota média no prazo | 4,29 | 4,29 (inalterada) |
| Atraso no mesmo estado | 6,06% | **4,50%** |
| Atraso interestadual | 9,27% | **8,05%** |
| Spearman distância × atraso | +0,059 | **+0,069** |

A diferença de **1.292 pedidos** é exatamente o grupo "entregue no dia
prometido, depois do horário" — e a nota do atrasado *piorou* no papel
(2,57 → 2,27) justamente porque saíram dela esses pedidos de nota alta. Cada
número previsto para a correção foi conferido contra o banco real e bateu.

### C2 — Modelagem: seleção na validação, teste intocado

**O problema.** No desenho original, o modelo vencedor era escolhido e as
faixas de risco do simulador eram ancoradas **no próprio teste de 2018** — o
conjunto de avaliação participava das decisões que deveria julgar, inflando
as métricas finais.

**A correção.** Divisão temporal em três conjuntos com papéis separados:
treino ≤ set/2017 (26.419 pedidos), **validação** out–dez/2017 (17.279) para
todas as escolhas (vencedor por PR-AUC, faixas de risco, importância por
permutação) e **teste** 2018 (52.778) avaliado **uma única vez**, no fim, sem
retreino em treino+validação (a decisão de não retreinar é deliberada: sem um
conjunto intocado, não sobra medida honesta).

| Medida (teste 2018) | Desenho original | Corrigido (C2) |
|---|---|---|
| ROC-AUC | 0,670 | **0,628** |
| PR-AUC | 0,172 | **0,122** |
| PR-AUC da baseline (prevalência) | 0,094 | 0,077 |
| Lift de PR-AUC sobre a baseline | 1,83× | **1,58×** |
| Captura no top 10% de risco | 22,7% | **18,7%** |
| Captura no top 20% de risco | 36,3% | **31,8%** |
| Âncora das faixas de risco | o próprio teste | **a validação** |
| Faixas (baixo / moderado / alto) | 3,7% / 8,3% / 16,6% | **5,1% / 8,0% / 13,9%** |

O vencedor continuou sendo o HistGradientBoosting (PR-AUC de validação 0,128,
com a Regressão Logística colada em 0,126). Os números caíram por três motivos
somados — régua nova com positivos mais difíceis, treino menor (26,4 mil ×
43,7 mil pedidos) e o fim da contaminação do teste. É a troca certa: número
menor medido direito vale mais que número maior medido errado.

### C3 — Agregados, segmentação e app: uma régua só, uma dedup só

**Os problemas.** Os agregados do app e a segmentação ainda liam a régua
antiga; e a regra "qual é a avaliação deste pedido" existia em **cópias
inline** em mais de um lugar — divergência esperando acontecer.

**As correções.** (i) Deduplicação de avaliações extraída para a função
compartilhada `carregar_avaliacoes_unicas` em `src/db.py` (avaliação mais
recente por pedido, desempate determinístico), usada por agregados,
segmentação e, depois, pela Fase 8 — medição de atribuição: o desempate novo
muda a nota média em menos de 0,001, ou seja, **toda** a diferença de nota da
C1 vem da régua, não da dedup. (ii) Agregados e KPIs regenerados (96.476
pedidos; 6.535 atrasos; 4,29 × 2,27; mesmo estado 4,50% × interestadual
8,05%; Spearman +0,069), com o app lendo `resultados_validacao`/
`resultados_teste` do JSON — nenhum número de resultado digitado na mão.
(iii) Segmentação rodada de novo: o cluster-problema se redesenhou para
**83 vendedores, 15,2% de atraso e nota 3,72** (antes: 69 vendedores, 17,7%,
3,65), com silhueta de 0,201. (iv) Simulador com defaults alinhados ao treino
da C2 e validações de entrada (distância negativa, mais vendedores que itens
e valor ≤ 0 viram erro amigável, não previsão).

### C4 — SQL analítico: a última régua antiga

**Os problemas.** As consultas eram o último canto com a régua antiga — e
tinham problemas próprios: a Q5 somava pagamentos de pedidos **não entregues**
e calculava média **por lançamento**; a Q6 contava avaliações duplicadas; a
QA1 ordenava pela taxa arredondada (invertendo posições do ranking); a QA2
trabalhava sobre uma série mensal com buraco; a QA3 usava um percentil que
devolvia a linha anterior ao corte.

| Consulta | Antes | Depois (C4) |
|---|---|---|
| Q5 — total de pagamentos | R$ 16.008.872,12 (todos os pedidos) | **R$ 15.422.461,77** (só entregues) |
| Q5 — voucher médio | R$ 65,70 por lançamento | **R$ 93,24 por pedido** |
| Q5 — cartão médio | — | **R$ 162,86 por pedido** |
| Q6 — base da nota | 96.353 avaliações (com duplicadas) | **95.824 pedidos avaliados** (dedup) |
| Q6 — nota no prazo × atrasado | (régua/recorte antigos) | **4,29 × 2,27** — converge com a C3 |
| QA3 — p90 de entrega em AL | 38,8 dias (linha anterior ao corte) | **40,4 dias** (nearest-rank) |

A Q6 corrigida chegar aos **mesmos** 4,29 × 2,27 dos agregados da C3, por uma
rota independente (SQL puro × Python), é validação cruzada interna do número
mais citado do projeto. A QA2 passou a rodar sobre série contínua (CTE
recursiva preenche o mês sem entregas com zero antes da média móvel e do
`LAG`, com `NULLIF` contra divisão por zero), e a QA1 ganhou a régua de data
e a ordenação pelo `RANK()` sem arredondar.

### C5 — Fechamento (esta etapa)

Remoção da chave `resultados` de `models/metricas_modelo.json` (alias pré-C2
que o app não lê mais desde a C3): o treino foi rodado novamente com a mesma
seed e **todas as demais chaves do JSON saíram idênticas** — faxina com prova
de não-regressão. E este documento ganhou as seções 9, 10 e 11, com README e
`GUIA_DO_PROJETO.md` passando por um passe final de consistência (nenhum
número do desenho original restou como vigente fora das seções de correção).

---

## 10. Fase 8 — Radar de Insatisfação: NLP sobre os comentários (29/dez/2026)

A pergunta que faltava ao projeto: **quando o cliente dá nota baixa sem ter
havido atraso, do que ele está reclamando?** O modelo da Fase 3 prevê o atraso
e a Fase 2 mediu o estrago dele na nota — mas ninguém tinha lido o texto de
quem reclamou. A Fase 8 lê: um classificador de **temas de insatisfação**
sobre os comentários com nota ≤ 3, em 6 temas operacionais — `entrega_atraso`,
`produto_errado_ou_faltando`, `defeito_qualidade`, `atendimento_vendedor`,
`preco_frete` e `outros_sem_causa` — com os cruzamentos tema × atraso, tema ×
nota, tema × cluster de vendedor e tema × categoria exibidos na nova aba
**"Voz do cliente"** do app (a sexta seção). Relatório da fase:
`output/voz_cliente_resultados.md`.

### 10.1 O desenho (o rigor é o produto)

- **Universo:** 12.842 comentários (avaliações únicas com nota ≤ 3 e texto —
  cobertura de 63,6% das 20.193 avaliações únicas com nota ≤ 3; o restante
  não tem texto, e esse viés de seleção é declarado onde os números aparecem).
- **Conjunto de ouro próprio:** 320 comentários sorteados com amostragem
  estratificada (nota × atrasado) e **rotulados manualmente pelo autor**, com
  protocolo escrito (definição de cada tema + regra de prioridade para casos
  mistos). É a régua de avaliação de tudo — nenhum rótulo veio de modelo.
  Distribuição do ouro: entrega/atraso 122, produto errado/faltando 86,
  outros/sem causa 54, defeito/qualidade 37, atendimento/vendedor 16,
  preço/frete 5.
- **Suplemento somente-treino:** 30 comentários pré-filtrados por
  palavras-chave de preço/frete (a classe rara tinha só 5 exemplos no ouro),
  rotulados pelo autor e usados **apenas no treino final** — nunca na
  avaliação, porque a seleção deles não foi aleatória.
- **Privacidade:** o texto cru nunca é versionado. O repositório guarda só
  ids + rótulos (`data/processed/rotulos_avaliacoes.csv`), agregados e
  exemplos com PII mascarada (e relidos um a um antes do commit); as
  previsões completas ficam em arquivo local fora do Git.

### 10.2 O duelo de modelos

Três candidatos comparados por **Macro-F1** em validação cruzada estratificada
**agrupada pelo texto normalizado** (textos iguais nunca caem em folds
diferentes — o vazamento clássico de NLP com comentários repetidos):

| Candidato | Macro-F1 (OOF) | Folds (média ± dp) |
|---|---|---|
| TF-IDF palavras (1–2g) + Regressão Logística | 0,506 | 0,488 ± 0,091 |
| **TF-IDF palavras + caracteres (3–5g) + Regressão Logística** | **0,577** | 0,560 ± 0,053 |
| Embeddings e5-small (congelado) + Regressão Logística | 0,575 | 0,561 ± 0,047 |

**Empate técnico** — pelo critério pré-declarado (Macro-F1 OOF), venceu o
TF-IDF com n-gramas de caracteres. Com 320 exemplos rotulados, o modelo
pré-treinado não abriu a vantagem que se esperaria dele (a expectativa
registrada antes do experimento era 0,60–0,72 para os embeddings); o duelo
existia para medir isso em vez de presumir. Por classe, o vencedor é forte
nos temas grandes (entrega/atraso F1 0,803; produto errado/faltando 0,789) e
fraco nos raros (atendimento/vendedor 0,250; preço/frete 0,400 sobre suporte
de 5) — as duas classes fracas são tratadas como **sinais direcionais** no
app e nos relatórios.

### 10.3 O limiar de confiança — e o episódio da régua fixa

Previsão fraca não é despejada em "outros/sem causa" (que é um tema de
verdade): abaixo do limiar, ela vira a categoria separada **`incerto`**. O
limiar foi escolhido por uma **curva cobertura × Macro-F1 dos confiantes**
medida no OOF, sempre na **régua fixa das 6 classes** (classe ausente do
subconjunto confiante entra com F1 = 0):

| Limiar | Cobertura (OOF) | Macro-F1 dos confiantes | Classes presentes |
|---|---|---|---|
| sem limiar | 100,0% | 0,577 | 6 |
| 0,25 | 94,7% | 0,623 | 6 |
| **0,30** | **77,5%** | **0,627** | **6** |
| 0,35 | 60,6% | 0,614 | 6 |
| 0,40 | 47,5% | 0,535 | 5 |
| 0,50 | 24,7% | 0,486 | 4 |

O 0,30 é o pico da curva. A tabela carrega uma correção que vale registrar: a
primeira versão desta medição reportou **0,642** para o limiar 0,40 — era a
convenção padrão do scikit-learn, que **tira da média as classes ausentes** do
subconjunto; em 0,40, `atendimento_vendedor` some por completo dos confiantes
(0 dos 16 do ouro atingem 0,40), então o 0,642 era média sobre 5 classes. Na
régua fixa, 0,40 vale 0,535 — **pior que não usar limiar**. A lição é
defensável em qualquer entrevista: limiar maior não é sinônimo de mais rigor;
pode só apagar a classe fraca da conta. A convenção da régua fixa está travada
por teste na suíte. No universo, o limiar 0,30 deixou 82,5% dos comentários
com tema (10.598) e 17,5% como `incerto` (2.244); os cruzamentos usam só os
comentários com tema.

### 10.4 Os achados

- **A resposta da pergunta central:** entre os pedidos entregues **no prazo**,
  o tema líder é **produto errado ou faltando** (3.128 de 7.846 comentários
  com tema no prazo) — a insatisfação sem atraso é, antes de tudo, um problema
  de **expedição/conferência, não de transporte**.
- **Defeito/qualidade é quase exclusivo de pedido no prazo** (1.524 × 76
  atrasado) — produto ruim não tem relação com a logística de entrega.
- Nos **atrasados**, entrega/atraso domina (2.245 de 2.752 com tema), como
  esperado — o Radar confirma com texto o que a régua de datas já dizia.
- **Tema × cluster:** no cluster-problema da Fase 4 ("Alto atraso e pior
  nota"), 40,2% dos comentários com tema são de entrega/atraso, contra 35,7%
  nos demais clusters — o grupo continua desproporcionalmente logístico, com
  margem menor que a leitura inicial (em limiar 0,40: 46,3%) sugeria; o
  limiar alto filtrava justamente os temas difíceis e inflava a participação
  relativa de entrega.

### 10.5 Limitações da fase

Além das registradas na seção 6: o conjunto de ouro tem 320 exemplos — pouco
para 6 classes, e é por isso que as métricas são reportadas com suporte por
classe e as classes raras viram "sinais direcionais"; a consistência do
rotulador foi medida na re-rotulagem cega de 30 comentários, feita em
01/jan/2027 (3 dias após a rotulagem original): concordância de 83,3%
(25/30) e Kappa de Cohen de 0,769 — concordância substancial na escala
de Landis & Koch (0,61–0,80). As 5 discordâncias se concentraram nas
fronteiras entrega_atraso × produto_errado_ou_faltando (2 casos) e
outros_sem_causa × defeito_qualidade (2), com 1 caso de
atendimento_vendedor reclassificado como produto errado — as mesmas
fronteiras difusas já visíveis nas métricas seletivas por classe; e o modelo
escolhido é deliberadamente simples (TF-IDF + regressão logística) — com um
ouro maior, o duelo contra embeddings mereceria ser refeito.

---

## 11. Revisão cruzada assistida por IA — o processo por trás das correções

Registro de processo, porque ele faz parte do resultado: as correções C1–C4 e
o desenho da Fase 8 nasceram de uma **revisão de código assistida por IA em
duas camadas**, conduzida pelo autor:

1. **Revisão:** um modelo de IA (Gemini) leu o código completo do projeto e
   levantou observações — na revisão inicial, 25 apontamentos.
2. **Triangulação:** cada apontamento foi conferido por outro modelo (Muse)
   **contra o código e contra o banco de dados real** antes de virar
   correção. Dos 25 apontamentos iniciais, **10 se confirmaram** — incluindo
   os dois mais graves (a régua de atraso por timestamp e o teste de 2018
   participando da seleção do modelo). Apontamento não confirmado não virou
   correção: virou registro.
3. **Execução com verificação:** em cada etapa do ciclo, o modelo revisor
   propôs o código e o executor aplicou no repositório real, rodou a suíte,
   conferiu os números contra o banco e só então commitou — com aprovação do
   autor etapa a etapa.

A triangulação não foi cerimônia: ela pegou erros **do próprio processo**.
Na C3 e de novo na Fase 8, o código proposto lia as colunas de comentário
pelos nomes em inglês do dataset original (`review_comment_title/message`),
que não existem no esquema em português do projeto — a aplicação só prosseguiu
após a correção para `titulo_comentario`/`mensagem_comentario`. Na Fase 8, o
resumo da proposta descrevia uma normalização de texto "sem acentos" diferente
da que a extração da amostra realmente usava; a implementação seguiu o código
real e a equivalência foi provada nos 350 textos (350/350). E foi a
re-análise independente que detectou o artefato do 0,642 na medição do limiar
(seção 10.3). Na direção oposta, a expectativa do revisor para o duelo da
Fase 8 (embeddings vencendo com 0,60–0,72) **não se confirmou** — e o
resultado medido, não a expectativa, é o que está nos relatórios.

**Autoria.** Todo o histórico do Git é do autor do projeto: os modelos de IA
atuaram como revisor e executor sob aprovação dele, etapa a etapa — nenhum
deles é co-autor de commit algum. O desenho é o mesmo de uma revisão por
pares com ferramentas melhores: quem assina o projeto é quem responde por
ele, e é por isso que cada número deste documento pode ser refeito a partir
do repositório.

---

*Documento montado ao fim da Fase 7, compilando os registros das Fases 1–6
(README, `GUIA_DO_PROJETO.md`, relatórios em `output/` e
`models/metricas_modelo.json`), e atualizado na Correção C5 com o ciclo de
correções C1–C4, a Fase 8 e o processo de revisão cruzada (seções 9–11).
Projeto desenvolvido para fins de estudo e portfólio, com dados públicos e
anonimizados.*
