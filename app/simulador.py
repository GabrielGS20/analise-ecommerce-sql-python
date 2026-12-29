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
  treinado com pesos balanceados (a classe positiva é só ~7%),
  o que desloca os escores para cima. A tradução honesta está nas
  faixas de ``simulador_defaults.json``: cada faixa de escore foi
  ancorada na taxa real de atraso observada na VALIDAÇÃO
  (out–dez/2017), onde o modelo foi selecionado — baixo ≈ 5,1%;
  moderado ≈ 8,0%; alto ≈ 13,9% (Correções C2/C3).
- Entradas impossíveis (valor ≤ 0, distância negativa ou
  infinita, mais vendedores que itens, distância máxima menor
  que a média) levantam ``ValueError`` com mensagem amigável —
  o app mostra o erro em vez de prever sobre lixo.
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


def _validar_basicos(linha):
    """Rejeita valores impossíveis com mensagens amigáveis."""
    if linha["valor_total"] <= 0:
        raise ValueError("O valor total do pedido precisa ser "
                         "maior que zero.")
    if linha["qtd_itens"] < 1:
        raise ValueError("A quantidade de itens precisa ser "
                         "pelo menos 1.")
    if linha["qtd_vendedores"] < 1:
        raise ValueError("A quantidade de vendedores precisa ser "
                         "pelo menos 1.")
    if linha["qtd_vendedores"] > linha["qtd_itens"]:
        raise ValueError("A quantidade de vendedores não pode ser "
                         "maior que a de itens (cada vendedor tem "
                         "pelo menos 1 item no pedido).")


def _tratar_distancias(linha):
    """Valida e normaliza as distâncias da linha (in-place).

    Negativa ou infinita é erro de digitação → ``ValueError``.
    Ausente (``None``/NaN) ou impossível (> 4.500 km, erro de
    coordenada da Fase 1) → NaN, e a flag ``distancia_ausente``
    segue a definição do treino: olha só a distância MÉDIA.
    Se só a média foi informada, a máxima assume o mesmo valor
    (pedido de um vendedor só); informadas as duas, máxima menor
    que a média é erro.
    """
    for col in ("distancia_km_media", "distancia_km_max"):
        v = linha[col]
        if v is None or (isinstance(v, float) and np.isnan(v)):
            linha[col] = np.nan
            continue
        if not np.isfinite(v) or v < 0:
            raise ValueError("A distância precisa ser um número "
                             "maior ou igual a zero — ou marque "
                             "'não sei a distância'.")
        if v > DIST_MAX_KM:
            linha[col] = np.nan

    media, maxima = linha["distancia_km_media"], linha["distancia_km_max"]
    if not np.isnan(media) and np.isnan(maxima):
        linha["distancia_km_max"] = media
    elif not np.isnan(media) and not np.isnan(maxima) and maxima < media:
        raise ValueError("A distância máxima não pode ser menor "
                         "que a distância média.")
    linha["distancia_ausente"] = int(np.isnan(linha["distancia_km_media"]))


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

    _validar_basicos(linha)
    _tratar_distancias(linha)

    # Derivadas, com a definição da Fase 1 (não são campos à parte).
    linha["frete_sobre_preco"] = (linha["frete_total"]
                                  / linha["valor_total"])
    linha["preco_medio_item"] = (linha["valor_total"]
                                 / linha["qtd_itens"])

    return pd.DataFrame([linha])[FEATURES]


def faixa_risco(probabilidade, defaults):
    """Devolve (nome da faixa, taxa real observada na validação).

    Os limiares e as taxas vêm de ``defaults['faixas_risco']``
    (copiados por ``src/gerar_agregados_app.py`` de
    ``models/metricas_modelo.json``, onde a Correção C2 os
    ancorou na validação de out–dez/2017).
    """
    for faixa in defaults["faixas_risco"]:
        if probabilidade <= faixa["limiar_superior"]:
            return faixa["faixa"], faixa["taxa_real_validacao"]
    ultima = defaults["faixas_risco"][-1]
    return ultima["faixa"], ultima["taxa_real_validacao"]


def prever(modelo, valores, defaults):
    """Roda o modelo e devolve dict com escore, faixa e taxa real."""
    entrada = montar_entrada(valores, defaults)
    prob = float(modelo.predict_proba(entrada)[0, 1])
    faixa, taxa_real = faixa_risco(prob, defaults)
    return {"probabilidade": prob, "faixa": faixa,
            "taxa_real_faixa": taxa_real, "entrada": entrada}
