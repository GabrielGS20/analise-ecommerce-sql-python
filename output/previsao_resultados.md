# Previsão de demanda semanal — resultados (Fase 4, Frente A)

Notebook: `notebooks/03_previsao_demanda.ipynb` (executado do zero,
outputs salvos). Série: pedidos por semana de compra; receita
semanal como série companheira descritiva.

## A série e o recorte

- Série bruta: 101 semanas (set/2016–out/2018), 99.441 pedidos.
- **Recorte utilizável: seg 02/jan/2017 a seg 13/ago/2018 —
  85 semanas, 97.891 pedidos (98,4% da base)**, receita de itens
  de R$ 13.404.713 no período. Correlação semanal pedidos ×
  receita: **0,986**. Média de 1.151,7 pedidos/semana; máximo de
  3.008 (semana de 20/nov/2017, Black Friday); mínimo de 46
  (primeira semana do recorte, ainda na rampa inicial).
- Por que semanal: a série mensal teria só ~25 pontos; a semanal
  tem ~5x mais no mesmo intervalo.

### Cortes documentados (as pontas são artefato, não demanda)

- **2016 fora:** o ano inteiro soma 329 pedidos, com semanas de
  1–2 pedidos (início da operação/coleta). Janeiro/2017 ainda
  mostra rampa de subida (46 → 80 → 197 → 354 → 467/semana),
  mantida no recorte e sinalizada como crescimento inicial.
- **Fim em 13/ago/2018:** o fluxo de compras colapsa a partir de
  23/ago/2018 (~250 pedidos/dia → 14, 4, 1 nos dias seguintes).
  A semana de 20/ago/2018 (1.071 pedidos) já está contaminada
  pela queda; set+out/2018 somam só **20 pedidos residuais
  (19 cancelados, 1 enviado, nenhum entregue)**. Na prática, o
  registro de compras termina no fim de agosto/2018.

## Backtest temporal (origem única, horizonte de 12 semanas)

- Treino: 73 semanas (02/jan/2017 a 21/mai/2018)
- Teste: 12 semanas (28/mai a 13/ago/2018) — real com média de
  1.528 pedidos/semana, mín 1.001, máx 2.058 (período volátil)

| Método | MAE | RMSE | MAPE |
|---|---|---|---|
| **Média móvel 4s (recursiva)** | **286,32** | **345,31** | **20,14%** |
| Holt-Winters (tendência) | 369,80 | 440,07 | 22,15% |
| Holt-Winters (tendência amortecida) | 429,18 | 514,80 | 25,38% |
| Ingênua (último valor) | 573,92 | 659,38 | 34,49% |

**Vencedor: média móvel de 4 semanas (recursiva).** Os métodos
de tendência extrapolam a inclinação de crescimento do fim do
treino, mas o teste começa com um mergulho (1.001/semana) antes
de disparar para ~2.000 — a média móvel, que só olha o nível
recente, se adapta mais rápido. Todos os métodos batem a
ingênua com folga. O resultado é deste backtest, não uma lei:
com série mais longa, o jogo pode virar.

**Sazonalidade anual (52 semanas): tentada e descartada.** O
statsmodels exige ao menos 2 ciclos sazonais completos para
inicializar as componentes (104 semanas de treino; temos 73) e
recusa o ajuste (`ValueError`). Com ~1,6 ano de série, sazonalidade
anual não é estimável de forma honesta — picos como o da Black
Friday são tratados como eventos conhecidos, não como padrão
aprendido.

## Previsão final (vencedor reajustado nas 85 semanas)

Pedidos/semana para as 8 semanas seguintes ao recorte:

| Semana de | Previsão |
|---|---|
| 20/ago/2018 | 1.892 |
| 27/ago/2018 | 1.953 |
| 03/set/2018 | 1.927 |
| 10/set/2018 | 1.912 |
| 17/set/2018 | 1.921 |
| 24/set/2018 | 1.928 |
| 01/out/2018 | 1.922 |
| 08/out/2018 | 1.921 |

Média de **1.922 pedidos/semana**, soma de **15.375 pedidos**
nas 8 semanas.

## Ressalvas

- **Demonstração de método, não previsão de negócio:** o dataset
  termina em out/2018, e o período "previsto" é justamente onde
  o registro real definha pela extração. O valor entregue é o
  pipeline (recorte criterioso → backtest temporal → previsão)
  funcionando de ponta a ponta.
- MAPE de ~20% = ordem de grandeza para planejamento, não
  precisão fina.
- Backtest de **origem única**: uma foto, não um filme. Origens
  rolantes dariam robustez extra à comparação — evolução
  registrada, não fingida como feita.
- Receita semanal foi construída e analisada descritivamente
  (correlação 0,986 com pedidos); as métricas de previsão são
  em pedidos/semana.
