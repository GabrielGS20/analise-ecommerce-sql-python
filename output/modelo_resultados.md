# Fase 3 — Resultados do modelo de previsão de atraso

Gerado por `src/treinar_modelo.py` (seed 42, scikit-learn 1.5.2). Divisão temporal em três conjuntos: treino até set/2017 (26.419 pedidos, 954 atrasos = 3.61%); validação out–dez/2017 (17.279 pedidos, 1.502 atrasos = 8.69%); teste 2018 (52.778 pedidos, 4.079 atrasos = 7.73%).

## Seleção de modelo — validação (out–dez/2017)

Candidatos treinados só no treino e comparados aqui; o teste de 2018 não participa de nenhuma escolha.

| Modelo | Acurácia | ROC-AUC | PR-AUC | Precisão@0,5 | Recall@0,5 | F1 | Captura top 10% | Captura top 20% |
|---|---|---|---|---|---|---|---|---|
| baseline_sempre_no_prazo | 0.913 | 0.500 | 0.087 | 0.000 | 0.000 | 0.000 | 10.0% | 20.0% |
| logistica | 0.810 | 0.618 | 0.126 | 0.146 | 0.246 | 0.184 | 17.4% | 32.7% |
| random_forest | 0.913 | 0.579 | 0.115 | 0.000 | 0.000 | 0.000 | 16.2% | 28.4% |
| hist_gb | 0.778 | 0.616 | 0.128 | 0.139 | 0.298 | 0.189 | 17.6% | 31.4% |

**Modelo escolhido (maior PR-AUC na validação, desempate pela captura no top 20%): `hist_gb`.** A baseline de prever sempre 'não atrasa' tem acurácia alta nas duas tabelas — e é inútil: recall zero, captura de ranking igual ao aleatório. É por isso que a escolha é por PR-AUC e captura nos decis de risco, não por acurácia.

## Teste 2018 — avaliação única do modelo escolhido

O teste foi avaliado uma única vez, no fim, só com o vencedor (sem retreino em treino+validação):

| Modelo | Acurácia | ROC-AUC | PR-AUC | Precisão@0,5 | Recall@0,5 | F1 | Captura top 10% | Captura top 20% |
|---|---|---|---|---|---|---|---|---|
| baseline_sempre_no_prazo | 0.923 | 0.500 | 0.077 | 0.000 | 0.000 | 0.000 | 10.0% | 20.0% |
| hist_gb | 0.635 | 0.628 | 0.122 | 0.110 | 0.523 | 0.181 | 18.7% | 31.8% |

Matriz de confusão do modelo escolhido no teste (limiar 0,5) — VP=2134, FP=17308, FN=1945, VN=31391.

## Faixas de risco (ancoradas na validação)

O escore do modelo não é probabilidade calibrada; cada faixa mostra a taxa REAL de atraso observada na validação para pedidos com aquele escore:

| Faixa | Escore | Pedidos na validação | Taxa real de atraso |
|---|---|---|---|
| baixo | ≤ 0.20 | 2.482 | 5.1% |
| moderado | 0.20 – 0.50 | 11.563 | 8.0% |
| alto | > 0.50 | 3.234 | 13.9% |

## Importância das variáveis (permutation na validação, queda de PR-AUC)

- `distancia_km_media`: 0.0217 (± 0.0038)
- `estado_cliente`: 0.0071 (± 0.0040)
- `prazo_prometido_dias`: 0.0062 (± 0.0008)
- `frete_total`: 0.0047 (± 0.0012)
- `distancia_km_max`: 0.0029 (± 0.0012)
- `tempo_aprovacao_horas`: 0.0025 (± 0.0010)
- `volume_total_cm3`: 0.0018 (± 0.0022)
- `qtd_itens`: 0.0012 (± 0.0005)
- `qtd_vendedores`: 0.0012 (± 0.0006)
- `preco_medio_item`: 0.0007 (± 0.0011)
