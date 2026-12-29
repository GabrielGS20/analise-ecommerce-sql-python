# app/

Dashboard interativo do projeto em **Streamlit** (Fase 5) — a
vitrine do projeto. O `dashboard.html` da raiz continua
existindo como relatório estático (gerado por
`src/analise.py`); o app é a versão explorável, com o
simulador do modelo de atraso.

## Como rodar

Pré-requisitos: dependências instaladas
(`pip install -r requirements.txt`, da raiz) e os artefatos
das fases anteriores gerados — o banco e a `features_pedido`
(`python src/etl.py`, `python src/features.py`), o modelo
(`python src/treinar_modelo.py`) e os agregados leves do app
(`python src/gerar_agregados_app.py`). O banco (~114 MB) e a
`features_pedido.csv` são locais e **não** versionados; os
agregados de `data/processed/` que o app lê são pequenos e
versionados.

```bash
# da raiz do projeto
streamlit run app/streamlit_app.py
```

> **Versão do scikit-learn:** o simulador carrega
> `models/modelo_atraso.joblib`, serializado com o
> **scikit-learn 1.5.2**. Versões 1.6+ não abrem o artefato
> (a classe interna `_RemainderColsList` foi removida). Por
> isso o `requirements.txt` fixa `scikit-learn==1.5.2` — sem
> o pin, a instalação de hoje quebra o simulador.

## Arquivos

- `streamlit_app.py` — o app, com 6 seções na barra lateral:
  **Visão geral** (KPIs e achados da EDA), **Modelo de
  atraso** (métricas de `models/metricas_modelo.json`),
  **Simulador** (o artefato da Fase 3 respondendo a um pedido
  hipotético), **Previsão de demanda** (série semanal e
  backtest da Fase 4), **Segmentação de vendedores**
  (clusters da Fase 4) e **Voz do cliente** (Fase 8: temas
  dos comentários de insatisfação, dos artefatos
  `voz_*` de `src/classificar_avaliacoes.py`).
- `simulador.py` — a lógica do simulador sem dependência de
  Streamlit: monta a entrada no schema exato de
  `src/treinar_modelo.py` (defaults = medianas do treino,
  distância ausente/> 4.500 km → flag `distancia_ausente`,
  derivadas `frete_sobre_preco` e `preco_medio_item`) e
  traduz o escore para a faixa de risco ancorada na taxa
  real do teste de 2018 (o escore **não** é probabilidade
  calibrada — o modelo foi treinado com pesos balanceados).
- `teste_simulador.py` — teste rápido dessa lógica:
  `python app/teste_simulador.py` carrega o modelo e confere
  os cenários típico/fácil/difícil (o difícil tem que sair
  com escore maior que o fácil).

Se algum artefato local faltar, cada seção mostra uma
mensagem clara dizendo o que rodar para gerá-lo, em vez de
um traceback.
