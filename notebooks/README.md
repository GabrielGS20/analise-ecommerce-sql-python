# notebooks/

Pasta dos notebooks de exploração e modelagem das próximas fases
da evolução do projeto para ciência de dados:

- **Fase 2** — `01_eda.ipynb`: análise exploratória (EDA) dos
  pedidos, atrasos e da tabela `features_pedido`, com hipóteses
  escritas antes de cada gráfico.
- **Fase 3** — notebook/pipeline do modelo de previsão de atraso
  de entrega, treinado sobre a tabela `features_pedido` gerada
  na Fase 1 (ver `src/features.py`).

`01_eda.ipynb` (Fase 2) já mora aqui, executado do zero com os
outputs salvos. Os notebooks devem apenas
**ler** o banco/`features_pedido.csv` — a geração das features
fica sempre em `src/features.py`, para ser reproduzível fora de
notebook também.
