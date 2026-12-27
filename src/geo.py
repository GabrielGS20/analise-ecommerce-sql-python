"""
geo.py - Geolocalizacao agregada por prefixo de CEP e distancias.

Le o CSV data/olist_geolocation_dataset.csv (1.000.164 linhas, com
dezenas de coordenadas diferentes para o mesmo prefixo de CEP),
agrega por prefixo usando a MEDIANA de latitude e longitude e
grava o resultado na tabela geo_prefixo do banco.

Por que a mediana e nao a media? O arquivo original tem pontos
errados/duplicados (a media por prefixo chega a 52,6 coordenadas,
com maximo de 1.146). A mediana e robusta a esses outliers: um
ponto muito errado nao arrasta o centro do CEP.

Tambem expoe haversine_km(), a distancia de circulo maximo entre
dois pontos (lat/lng), implementada so com a biblioteca padrao
(math) - nenhuma dependencia nova.

Uso:  python src/geo.py     (ou via src/etl.py, que chama este modulo)
"""

import logging
import math
import sqlite3

import pandas as pd

from db import DATA_DIR, conectar

GEO_CSV = DATA_DIR / "olist_geolocation_dataset.csv"
RAIO_TERRA_KM = 6371.0

logger = logging.getLogger(__name__)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia em km entre dois pontos (lat/lng) pela formula de haversine."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlamb = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(dlamb / 2) ** 2)
    return 2 * RAIO_TERRA_KM * math.asin(math.sqrt(a))


def agregar_geo() -> pd.DataFrame:
    """Le o CSV bruto e devolve 1 linha por prefixo de CEP (medianas)."""
    bruto = pd.read_csv(
        GEO_CSV,
        usecols=["geolocation_zip_code_prefix", "geolocation_lat",
                 "geolocation_lng"],
        dtype={"geolocation_zip_code_prefix": str},
    )
    geo = bruto.groupby("geolocation_zip_code_prefix").agg(
        lat_mediana=("geolocation_lat", "median"),
        lng_mediana=("geolocation_lng", "median"),
        qtd_pontos=("geolocation_lat", "size"),
    ).reset_index().rename(columns={
        "geolocation_zip_code_prefix": "cep_prefixo",
    })
    # cep_prefixo e TEXT no restante do banco; garante o mesmo formato
    geo["cep_prefixo"] = geo["cep_prefixo"].str.zfill(5)
    return geo


def carregar_geo(conexao: sqlite3.Connection) -> pd.DataFrame:
    """(Re)cria a tabela geo_prefixo no banco a partir do CSV bruto."""
    geo = agregar_geo()
    conexao.execute("DROP TABLE IF EXISTS geo_prefixo")
    conexao.execute("""
        CREATE TABLE geo_prefixo (
            cep_prefixo TEXT PRIMARY KEY,
            lat_mediana REAL NOT NULL,
            lng_mediana REAL NOT NULL,
            qtd_pontos  INTEGER NOT NULL
        )
    """)
    geo.to_sql("geo_prefixo", conexao, if_exists="append", index=False)
    conexao.commit()
    return geo


def main() -> None:
    if not GEO_CSV.exists():
        raise FileNotFoundError(f"CSV de geolocalizacao nao encontrado: {GEO_CSV}")
    conexao = conectar()
    geo = carregar_geo(conexao)
    total = conexao.execute("SELECT COUNT(*) FROM geo_prefixo").fetchone()[0]
    conexao.close()
    logger.info(f"Tabela geo_prefixo: {total:,} prefixos de CEP "
                f"(de {len(geo):,} agregados do CSV bruto)")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
