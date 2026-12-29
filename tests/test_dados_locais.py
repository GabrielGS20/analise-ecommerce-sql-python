"""Testes de sanidade sobre os dados LOCAIS completos (Fases 1–3).

Estes testes leem o banco ``data/olist.db`` e o
``data/processed/features_pedido.csv`` — arquivos grandes e NÃO
versionados (gerados pelo ETL a partir dos CSVs do Kaggle). Por
isso cada um tem ``skipif``: no CI, onde os arquivos não existem,
eles são pulados; na máquina de quem rodou o pipeline, eles
conferem os números de referência das fases (96.476 pedidos
entregues, 6.535 atrasos, 19.015 prefixos de CEP na geo).

Os atrasos seguem a régua por DATA da Correção C1 (dia da entrega
> dia estimado): 6.535 (6,77%). Pela régua antiga (timestamp)
eram 7.827 (8,11%) — 1.292 pedidos entregues no dia prometido
contavam como atraso só pelo horário.
"""

import sqlite3
from pathlib import Path

import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parent.parent
BANCO = RAIZ / "data" / "olist.db"
FEATURES_CSV = RAIZ / "data" / "processed" / "features_pedido.csv"

so_local = pytest.mark.skipif(
    not BANCO.exists() or not FEATURES_CSV.exists(),
    reason="banco/CSVs locais não gerados (rode src/etl.py e src/features.py)",
)


@so_local
def test_features_pedido_confere_com_os_numeros_da_fase_1():
    df = pd.read_csv(FEATURES_CSV)
    assert len(df) == 96476
    assert int(df["atrasado"].sum()) == 6535
    assert df["atrasado"].mean() == pytest.approx(0.0677, abs=0.001)


@so_local
def test_banco_tem_as_tabelas_das_fases_1_e_3():
    with sqlite3.connect(BANCO) as con:
        tabelas = {linha[0] for linha in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        n_geo = con.execute("SELECT COUNT(*) FROM geo_prefixo").fetchone()[0]
        n_features = con.execute(
            "SELECT COUNT(*) FROM features_pedido").fetchone()[0]
    assert {"features_pedido", "geo_prefixo"} <= tabelas
    assert n_geo == 19015
    assert n_features == 96476
