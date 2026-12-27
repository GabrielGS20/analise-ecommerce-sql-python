"""REGRESSÃO do bug da Fase 1: prefixo de CEP sem o zero à esquerda.

O bug: os CSVs da Olist trazem o prefixo como número, e o pandas
lia ``09790`` como ``9790``. A junção com a tabela ``geo_prefixo``
(TEXT de 5 dígitos) falhava para TODOS os CEPs começados em 0 —
sem a correção em ``etl._normalizar_cep``, 50,6% dos pedidos
ficavam sem distância calculada.

Se alguém "simplificar" a normalização e este teste quebrar, é o
bug voltando: não mexa no teste, corrija o código.
"""

import numpy as np
import pandas as pd

from etl import _normalizar_cep


def test_prefixo_inteiro_ganha_zero_a_esquerda():
    resultado = _normalizar_cep(pd.Series([9790]))
    assert resultado.iloc[0] == "09790"


def test_prefixo_float_ganha_zero_a_esquerda():
    # CSV lido como float (quando há NaN na coluna) é o caminho real
    resultado = _normalizar_cep(pd.Series([9790.0]))
    assert resultado.iloc[0] == "09790"


def test_prefixo_texto_com_zero_e_preservado():
    resultado = _normalizar_cep(pd.Series(["09790"]))
    assert resultado.iloc[0] == "09790"


def test_prefixo_de_cinco_digitos_nao_muda():
    resultado = _normalizar_cep(pd.Series([13101, 90000]))
    assert list(resultado) == ["13101", "90000"]


def test_todos_os_prefixos_saem_com_cinco_digitos():
    resultado = _normalizar_cep(pd.Series([9790, 4000, 13101, 69000]))
    assert all(isinstance(v, str) and len(v) == 5 for v in resultado)


def test_prefixo_ausente_continua_ausente():
    resultado = _normalizar_cep(pd.Series([np.nan]))
    assert pd.isna(resultado.iloc[0])
