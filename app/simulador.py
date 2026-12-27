"""Lógica do simulador de atraso (Fase 5) — sem dependência de Streamlit.

Separada do app para poder ser testada de forma isolada
(``app/teste_simulador.py``) e para deixar explícito como a entrada
do usuário vira uma linha no schema EXATO de ``src/treinar_modelo.py``.

Regras (as mesmas do treino, Fase 3):

- O DataFrame de entrada tem as 17 features numéricas + 3
  categóricas, nas colunas e ordem de ``FEATURES``.
- Distância > 4.500 km é erro de coordenada (Fase 1): vira ausente.
- Distância ausente (usuário marcou "não sei") → NaN nas duas
  distâncias e ``distancia_ausente = 1``; o Pipeline imputa a
  mediana do treino, como foi treinado para fazer.
- ``frete_sobre_preco`` e ``preco_medio_item`` são derivados dos
  valores informados (frete/valor e valor/qtd_itens), em vez de
  campos separados — é a mesma definição da Fase 1.
- **A probabilidade do modelo é um escore de risco relativo, não
  uma probabilidade calibrada:** o HistGradientBoosting foi
  treinado com pesos balanceados (a classe positiva é só ~8%),
  o que desloca os escores para cima. A tradução honesta está nas
  faixas de ``simulador_defaults.json``: cada faixa de escore foi
  ancorada na taxa real de atraso observada no teste de 2018
  (baixo ≈ 3,7%; moderado ≈ 8,3%; alto ≈ 16,6%).
"""

import numpy as np
import pandas as pd

DIST_MAX_KM = 4500.0

FEATURES_NUMERICAS = [
    "valor_total", "frete_total", "frete_sobre_preco", "qtd_itens",
    "qtd_vendedores", "peso_total_g", "volume_total_cm3",
    "preco_medio_item", "prazo_prometido_dias", "tempo_aprovacao_horas",
    "distancia_km_media", "distancia_km_max", "mesmo_estado",
    "mes_compra", "dia_semana_compra", "num_parcelas", "distancia_ausente",
]
FEATURES_CATEGORICAS = ["estado_cliente", "categoria_principal",
                        "pagamento_principal"]
FEATURES = FEATURES_NUMERICAS + FEATURES_CATEGORICAS


def montar_entrada(valores, defaults):
    """Monta a linha de entrada do modelo a partir dos valores do
    formulário, usando as medianas do treino (de ``defaults``) para
    tudo que não foi informado.

    ``valores`` é um dict com as chaves do formulário; chaves de
    distância aceitam ``None`` para "não sei".
    """
    medianas = defaults["medianas_treino"]
    modas = defaults["modas_treino"]
    linha = {c: medianas[c] for c in FEATURES_NUMERICAS}
    linha.update({c: modas[c] for c in FEATURES_CATEGORICAS})
    linha.update({k: v for k, v in valores.items() if v is not None
                  or k in ("distancia_km_media", "distancia_km_max")})

    # Derivadas, com a definição da Fase 1 (não são campos à parte).
    if linha["valor_total"] > 0:
        linha["frete_sobre_preco"] = (linha["frete_total"]
                                      / linha["valor_total"])
    if linha["qtd_itens"] > 0:
        linha["preco_medio_item"] = (linha["valor_total"]
                                     / linha["qtd_itens"])

    # Distância: ausente ou impossível (> 4.500 km) → NaN + flag.
    for col in ("distancia_km_media", "distancia_km_max"):
        v = linha[col]
        if v is None or (isinstance(v, float) and np.isnan(v)) or v > DIST_MAX_KM:
            linha[col] = np.nan
    linha["distancia_ausente"] = int(
        linha["distancia_km_media"] is None
        or (isinstance(linha["distancia_km_media"], float)
            and np.isnan(linha["distancia_km_media"])))

    return pd.DataFrame([linha])[FEATURES]


def faixa_risco(probabilidade, defaults):
    """Devolve (nome da faixa, taxa real observada no teste 2018).

    Os limiares vêm de ``defaults['faixas_risco']`` (gerados por
    ``src/gerar_agregados_app.py`` a partir do teste de 2018).
    """
    for faixa in defaults["faixas_risco"]:
        if probabilidade <= faixa["limiar_superior"]:
            return faixa["faixa"], faixa["taxa_real_teste_2018"]
    ultima = defaults["faixas_risco"][-1]
    return ultima["faixa"], ultima["taxa_real_teste_2018"]


def prever(modelo, valores, defaults):
    """Roda o modelo e devolve dict com escore, faixa e taxa real."""
    entrada = montar_entrada(valores, defaults)
    prob = float(modelo.predict_proba(entrada)[0, 1])
    faixa, taxa_real = faixa_risco(prob, defaults)
    return {"probabilidade": prob, "faixa": faixa,
            "taxa_real_faixa": taxa_real, "entrada": entrada}
