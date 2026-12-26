# app/

Pasta do dashboard interativo das próximas fases da evolução do
projeto:

- **Fase 5** — dashboard em **Streamlit** substituindo o
  `dashboard.html` estático atual (que continua sendo gerado por
  `src/analise.py` enquanto isso). Páginas previstas: visão geral,
  atrasos/modelo, vendedores e previsão de demanda, incluindo um
  simulador do modelo de atraso (informar distância, frete, peso,
  estado e prazo prometido → probabilidade de atraso).

O app deve ler tabelas agregadas leves (ou o
`data/processed/features_pedido.csv`), **não** o banco completo
de ~114 MB, que fica apenas local.
