"""Testes das regras de features (Fases 1 e 3) com dados sintéticos.

Três frentes:
- a regra da distância impossível (> 4.500 km vira ausente) e a
  flag ``distancia_ausente`` de ``treinar_modelo.preparar``;
- as derivadas (``frete_sobre_preco``, ``preco_medio_item``) e o
  tratamento de distância na montagem da entrada do simulador
  (``app/simulador.py``, a mesma definição da Fase 1);
- ``features.montar_features`` de ponta a ponta sobre um SQLite
  temporário com 2 pedidos montados à mão — incluindo um cliente
  com CEP gravado SEM zero à esquerda no banco, o cenário do bug
  da Fase 1 no lado da consulta (que normaliza com printf %05d).
"""

import sqlite3

import numpy as np
import pandas as pd
import pytest

import features
import geo
from simulador import FEATURES, montar_entrada
from treinar_modelo import preparar


class TestRegraDistanciaImpossivel:
    def _df(self):
        return pd.DataFrame({
            "ano_compra": [2017, 2018, 2018],
            "mes_compra": [5, 3, 8],
            "distancia_km_media": [5000.0, 4500.0, np.nan],
            "distancia_km_max": [6000.0, 4500.0, np.nan],
        })

    def test_acima_de_4500_vira_ausente(self):
        treino, _, _ = preparar(self._df())
        assert np.isnan(treino.loc[0, "distancia_km_media"])
        assert np.isnan(treino.loc[0, "distancia_km_max"])
        assert treino.loc[0, "distancia_ausente"] == 1

    def test_exatamente_4500_e_distancia_valida(self):
        # A regra é ESTRITAMENTE maior que 4.500 km.
        _, _, teste = preparar(self._df())
        assert teste.loc[0, "distancia_km_media"] == 4500.0
        assert teste.loc[0, "distancia_ausente"] == 0

    def test_ausente_original_mantem_flag(self):
        _, _, teste = preparar(self._df())
        assert teste.loc[1, "distancia_ausente"] == 1

    def test_divisao_temporal(self):
        # Divisão em três conjuntos (Correção C2): treino até
        # set/2017, validação out–dez/2017, teste 2018 — sem
        # sobreposição e sem buraco entre os conjuntos.
        df = pd.DataFrame({
            "ano_compra": [2016, 2017, 2017, 2018],
            "mes_compra": [1, 9, 10, 2],
            "distancia_km_media": [100.0] * 4,
            "distancia_km_max": [100.0] * 4,
        })
        treino, validacao, teste = preparar(df)
        assert len(treino) == 2 and len(validacao) == 1 and len(teste) == 1
        assert validacao.loc[0, "mes_compra"] == 10


class TestMontarEntradaSimulador:
    def test_schema_exato_e_sem_nulos_fora_da_distancia(
            self, defaults_simulador):
        entrada = montar_entrada({}, defaults_simulador)
        assert list(entrada.columns) == FEATURES
        sem_distancia = [c for c in FEATURES
                         if not c.startswith("distancia_km")]
        assert not entrada[sem_distancia].isna().any().any()

    def test_derivadas_com_a_definicao_da_fase_1(self, defaults_simulador):
        entrada = montar_entrada(
            {"valor_total": 200.0, "frete_total": 50.0, "qtd_itens": 4},
            defaults_simulador)
        assert entrada.loc[0, "frete_sobre_preco"] == pytest.approx(0.25)
        assert entrada.loc[0, "preco_medio_item"] == pytest.approx(50.0)

    def test_distancia_impossivel_vira_ausente(self, defaults_simulador):
        entrada = montar_entrada(
            {"distancia_km_media": 5000.0, "distancia_km_max": 5000.0},
            defaults_simulador)
        assert np.isnan(entrada.loc[0, "distancia_km_media"])
        assert entrada.loc[0, "distancia_ausente"] == 1

    def test_distancia_nao_informada_vira_ausente(self, defaults_simulador):
        entrada = montar_entrada(
            {"distancia_km_media": None, "distancia_km_max": None},
            defaults_simulador)
        assert np.isnan(entrada.loc[0, "distancia_km_media"])
        assert entrada.loc[0, "distancia_ausente"] == 1

    def test_distancia_valida_nao_ativa_flag(self, defaults_simulador):
        entrada = montar_entrada(
            {"distancia_km_media": 100.0, "distancia_km_max": 100.0},
            defaults_simulador)
        assert entrada.loc[0, "distancia_km_media"] == 100.0
        assert entrada.loc[0, "distancia_ausente"] == 0

    # Validações de entrada do simulador (Correção C3): valor
    # impossível é erro amigável, não previsão sobre lixo.
    def test_distancia_negativa_levanta_erro(self, defaults_simulador):
        with pytest.raises(ValueError, match="distância"):
            montar_entrada({"distancia_km_media": -10.0},
                           defaults_simulador)

    def test_distancia_maxima_menor_que_a_media_levanta_erro(
            self, defaults_simulador):
        with pytest.raises(ValueError, match="máxima"):
            montar_entrada(
                {"distancia_km_media": 500.0, "distancia_km_max": 100.0},
                defaults_simulador)

    def test_so_media_informada_ajusta_a_maxima(self, defaults_simulador):
        entrada = montar_entrada(
            {"distancia_km_media": 300.0, "distancia_km_max": None},
            defaults_simulador)
        assert entrada.loc[0, "distancia_km_max"] == 300.0
        assert entrada.loc[0, "distancia_ausente"] == 0

    def test_valor_total_zero_levanta_erro(self, defaults_simulador):
        with pytest.raises(ValueError, match="valor total"):
            montar_entrada({"valor_total": 0.0}, defaults_simulador)

    def test_mais_vendedores_que_itens_levanta_erro(
            self, defaults_simulador):
        with pytest.raises(ValueError, match="vendedores"):
            montar_entrada({"qtd_itens": 1, "qtd_vendedores": 2},
                           defaults_simulador)


@pytest.fixture()
def banco_mini(tmp_path):
    """SQLite temporário com o schema mínimo que montar_features lê.

    Cenário montado à mão (valores esperados calculados no teste):
    - cliente de SP com CEP gravado como INTEIRO 9790 no banco —
      o cenário do bug da Fase 1; a consulta normaliza para
      '09790' e a distância tem que sair mesmo assim;
    - vendedor s1 no mesmo CEP do cliente (distância 0) e s2 em
      Porto Alegre (longe);
    - pedido o1 no prazo, com 2 itens de 2 vendedores e pagamento
      em 3 parcelas; pedido o2 atrasado, sem pagamento e sem data
      de aprovação (o NaN é mantido desde a Correção C1 — a
      imputação passou para o Pipeline do modelo).
    """
    caminho = tmp_path / "mini.db"
    con = sqlite3.connect(caminho)
    con.executescript("""
        CREATE TABLE pedidos (
            order_id TEXT, customer_id TEXT, data_compra TEXT,
            data_aprovacao TEXT, data_entrega_cliente TEXT,
            data_entrega_estimada TEXT);
        CREATE TABLE itens_pedido (
            order_id TEXT, seller_id TEXT, product_id TEXT,
            preco REAL, frete REAL);
        CREATE TABLE produtos (
            product_id TEXT, categoria TEXT, peso_g REAL,
            comprimento_cm REAL, altura_cm REAL, largura_cm REAL);
        CREATE TABLE clientes (
            customer_id TEXT, estado TEXT, cep_prefixo INTEGER);
        CREATE TABLE vendedores (
            seller_id TEXT, estado TEXT, cep_prefixo TEXT);
        CREATE TABLE pagamentos (
            order_id TEXT, tipo TEXT, parcelas INTEGER,
            valor REAL, sequencial INTEGER);
        CREATE TABLE geo_prefixo (
            cep_prefixo TEXT PRIMARY KEY, lat_mediana REAL,
            lng_mediana REAL, qtd_pontos INTEGER);
    """)
    con.executemany("INSERT INTO geo_prefixo VALUES (?, ?, ?, ?)", [
        ("09790", -23.5, -46.5, 10),
        ("90000", -30.0346, -51.2177, 10),
    ])
    con.execute("INSERT INTO clientes VALUES ('c1', 'SP', 9790)")
    con.executemany("INSERT INTO vendedores VALUES (?, ?, ?)", [
        ("s1", "SP", "09790"),
        ("s2", "RS", "90000"),
    ])
    con.execute("INSERT INTO produtos VALUES "
                "('p1', 'eletronicos', 1000, 10, 10, 10)")
    con.executemany("INSERT INTO pedidos VALUES (?, ?, ?, ?, ?, ?)", [
        ("o1", "c1", "2018-01-02 10:00:00", "2018-01-02 12:00:00",
         "2018-01-12 10:00:00", "2018-01-22 10:00:00"),
        ("o2", "c1", "2018-02-01 10:00:00", None,
         "2018-02-16 10:00:00", "2018-02-11 10:00:00"),
    ])
    con.executemany("INSERT INTO itens_pedido VALUES (?, ?, ?, ?, ?)", [
        ("o1", "s1", "p1", 200.0, 20.0),
        ("o1", "s2", "p1", 100.0, 30.0),
        ("o2", "s1", "p1", 100.0, 10.0),
    ])
    con.execute("INSERT INTO pagamentos VALUES "
                "('o1', 'credit_card', 3, 300.0, 1)")
    con.commit()
    yield con
    con.close()


class TestMontarFeaturesPontaAPonta:
    def test_agregados_do_pedido_com_dois_vendedores(self, banco_mini):
        df = features.montar_features(banco_mini).set_index("order_id")
        o1 = df.loc["o1"]
        assert o1["atrasado"] == 0
        assert o1["valor_total"] == 300.0
        assert o1["frete_total"] == 50.0
        assert o1["frete_sobre_preco"] == pytest.approx(50 / 300, abs=1e-4)
        assert o1["preco_medio_item"] == pytest.approx(150.0)
        assert o1["qtd_itens"] == 2 and o1["qtd_vendedores"] == 2
        assert o1["peso_total_g"] == 2000
        assert o1["volume_total_cm3"] == 2000
        assert o1["categoria_principal"] == "eletronicos"
        assert o1["pagamento_principal"] == "credit_card"
        assert o1["num_parcelas"] == 3
        # Vendedor principal = maior soma de preço (s1, SP = cliente)
        assert o1["mesmo_estado"] == 1.0
        assert o1["prazo_prometido_dias"] == 20.0
        assert o1["tempo_aprovacao_horas"] == 2.0

    def test_distancia_sai_mesmo_com_cep_sem_zero_no_banco(self, banco_mini):
        # Sem a normalização printf('%05d') da consulta, o cliente
        # (cep inteiro 9790) não casaria com a geo ('09790') e a
        # distância viria NaN — era o bug da Fase 1.
        df = features.montar_features(banco_mini).set_index("order_id")
        o1 = df.loc["o1"]
        esperado_max = geo.haversine_km(-23.5, -46.5, -30.0346, -51.2177)
        assert o1["distancia_km_max"] == pytest.approx(esperado_max, abs=0.01)
        # Média entre os 2 vendedores distintos: (0 + max) / 2
        assert o1["distancia_km_media"] == pytest.approx(
            esperado_max / 2, abs=0.01)
        # o2 só tem o vendedor s1, no mesmo CEP do cliente
        assert df.loc["o2", "distancia_km_max"] == 0.0

    def test_pedido_atrasado_sem_pagamento_e_sem_aprovacao(self, banco_mini):
        df = features.montar_features(banco_mini).set_index("order_id")
        o2 = df.loc["o2"]
        assert o2["atrasado"] == 1
        assert o2["pagamento_principal"] == "sem_pagamento"
        assert o2["num_parcelas"] == 0
        # Aprovação ausente -> NaN mantido (Correção C1): a
        # imputação pela mediana agora é do Pipeline do modelo,
        # ajustada só no treino — não mais da tabela de features.
        assert pd.isna(o2["tempo_aprovacao_horas"])
