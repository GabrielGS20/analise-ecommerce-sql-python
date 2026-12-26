# notebooks/

Pasta dos notebooks de exploração e modelagem das próximas fases
da evolução do projeto para ciência de dados:

- **Fase 2** — `01_eda.ipynb`: análise exploratória (EDA) dos
  pedidos, atrasos e da tabela `features_pedido`, com hipóteses
  escritas antes de cada gráfico.
- **Fase 3** — `02_modelo_atraso.ipynb`: modelo de previsão de
  atraso sobre a `features_pedido` (divisão temporal
  treino ≤ 2017 / teste 2018, comparação de modelos e ranking
  de risco). A lógica de treino mora em `src/treinar_modelo.py`;
  o notebook importa as funções de lá e narra as decisões.
- **Fase 4** — `03_previsao_demanda.ipynb`: previsão de demanda
  semanal de pedidos (recorte criterioso da série, backtest
  temporal de origem única, comparação ingênua × média móvel ×
  Holt-Winters; relatório em `output/previsao_resultados.md`).
- **Fase 4** — `04_segmentacao_vendedores.ipynb`: segmentação
  de vendedores com K-Means (corte de ≥ 30 pedidos entregues,
  k = 5 por silhueta, clusters nomeados pelos centróides;
  artefato em `data/processed/vendedores_segmentados.csv` e
  relatório em `output/segmentacao_resultados.md`).

Os quatro notebooks já moram aqui, executados do zero com os
outputs salvos. Os notebooks devem apenas
**ler** o banco/`features_pedido.csv` — a geração das features
fica sempre em `src/features.py`, para ser reproduzível fora de
notebook também.
