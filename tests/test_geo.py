"""Testes de src/geo.py — haversine e agregação por prefixo de CEP.

Tudo com valores conhecidos ou propriedades matemáticas: nenhum
teste depende do CSV bruto de geolocalização (1 milhão de linhas,
não versionado).
"""

import math

import pandas as pd
import pytest

import geo
from features import haversine_vetorizado


class TestHaversine:
    def test_mesmo_ponto_distancia_zero(self):
        assert geo.haversine_km(-23.5505, -46.6333, -23.5505, -46.6333) == 0.0

    def test_um_grau_de_latitude_no_equador(self):
        # 1 grau de arco = (2*pi*R)/360 com R = 6.371 km
        esperado = 2 * math.pi * geo.RAIO_TERRA_KM / 360
        assert geo.haversine_km(0.0, 0.0, 1.0, 0.0) == pytest.approx(
            esperado, rel=1e-9)

    def test_sao_paulo_rio_de_janeiro(self):
        # Distância rodoviária é ~430 km; a de círculo máximo (a que
        # o haversine mede) entre os centros é ~357 km.
        d = geo.haversine_km(-23.5505, -46.6333, -22.9068, -43.1729)
        assert 345 < d < 370

    def test_simetria(self):
        a = geo.haversine_km(-23.5505, -46.6333, -30.0346, -51.2177)
        b = geo.haversine_km(-30.0346, -51.2177, -23.5505, -46.6333)
        assert a == pytest.approx(b)

    def test_vetorizado_confere_com_escalar(self):
        # features.py tem a mesma fórmula em numpy (para o cálculo
        # em lote); as duas implementações têm que concordar.
        lat1 = pd.Series([-23.5505, 0.0])
        lon1 = pd.Series([-46.6333, 0.0])
        lat2 = pd.Series([-22.9068, 1.0])
        lon2 = pd.Series([-43.1729, 0.0])
        vetorial = haversine_vetorizado(lat1, lon1, lat2, lon2)
        assert vetorial.iloc[0] == pytest.approx(
            geo.haversine_km(-23.5505, -46.6333, -22.9068, -43.1729))
        assert vetorial.iloc[1] == pytest.approx(
            geo.haversine_km(0.0, 0.0, 1.0, 0.0))


class TestAgregarGeo:
    def test_mediana_robusta_a_outlier_e_cep_com_zero(self, tmp_path,
                                                      monkeypatch):
        # CSV sintético mínimo: 3 pontos para o prefixo 9790, um
        # deles um outlier grosseiro de latitude (-50). A MEDIANA
        # (decisão da Fase 1) ignora o outlier; a média daria -32,1.
        csv = tmp_path / "geo.csv"
        csv.write_text(
            "geolocation_zip_code_prefix,geolocation_lat,geolocation_lng\n"
            "9790,-23.0,-46.0\n"
            "9790,-23.2,-46.4\n"
            "9790,-50.0,-46.2\n"
            "13101,-23.5,-46.6\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(geo, "GEO_CSV", csv)

        resultado = geo.agregar_geo().set_index("cep_prefixo")

        assert resultado.loc["09790", "lat_mediana"] == pytest.approx(-23.2)
        assert resultado.loc["09790", "lng_mediana"] == pytest.approx(-46.2)
        assert resultado.loc["09790", "qtd_pontos"] == 3
        # Prefixo sem zero à esquerda no CSV vira texto de 5 dígitos
        assert "09790" in resultado.index
        assert resultado.loc["13101", "qtd_pontos"] == 1
