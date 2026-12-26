# Fase 3 — Resultados do modelo de previsão de atraso

Gerado por `src/treinar_modelo.py` (seed 42). Divisão temporal: treino ≤ 2017 (43.698 pedidos. 2.882 atrasos = 6.60%); teste 2018 (52.778 pedidos. 4.945 atrasos = 9.37%).

| Modelo | Acurácia | ROC-AUC | PR-AUC | Precisão@0,5 | Recall@0,5 | F1 | Captura top 10% | Captura top 20% |
|---|---|---|---|---|---|---|---|---|
| baseline_sempre_no_prazo | 0.906 | 0.500 | 0.094 | 0.000 | 0.000 | 0.000 | 10.0% | 20.0% |
| logistica | 0.761 | 0.637 | 0.144 | 0.160 | 0.364 | 0.222 | 17.7% | 34.6% |
| random_forest | 0.906 | 0.632 | 0.142 | 0.000 | 0.000 | 0.000 | 18.4% | 33.5% |
| hist_gb | 0.754 | 0.670 | 0.172 | 0.166 | 0.404 | 0.235 | 22.7% | 36.3% |

**Melhor modelo (por PR-AUC + ranking): `hist_gb`.** A baseline de prever sempre 'não atrasa' tem a maior acurácia da tabela — e é inútil: recall zero, captura de ranking igual ao aleatório. É por isso que a escolha é por PR-AUC e captura nos decis de risco, não por acurácia.

Matriz de confusão do melhor modelo (limiar 0,5) — VP=1999, FP=10057, FN=2946, VN=37776.

## Importância das variáveis (permutation, queda de PR-AUC)

- `prazo_prometido_dias`: 0.0485 (± 0.0027)
- `estado_cliente`: 0.0233 (± 0.0066)
- `mes_compra`: 0.0147 (± 0.0026)
- `distancia_km_media`: 0.0097 (± 0.0021)
- `peso_total_g`: 0.0073 (± 0.0023)
- `distancia_km_max`: 0.0025 (± 0.0030)
- `volume_total_cm3`: 0.0022 (± 0.0014)
- `qtd_vendedores`: 0.0022 (± 0.0007)
- `valor_total`: 0.0021 (± 0.0013)
- `frete_total`: 0.0020 (± 0.0019)
