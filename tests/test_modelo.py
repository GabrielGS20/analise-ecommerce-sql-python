"""Testes do artefato do modelo (Fase 3) pela entrada do simulador.

Não fixam valores exatos de escore — isso amarraria o teste ao
artefato atual e quebraria a cada retreino legítimo. O que se
garante é o CONTRATO do modelo:

- a entrada montada pelo simulador tem o schema exato do treino;
- os escores são valores em (0, 1);
- a ORDENAÇÃO faz sentido de negócio: um pedido interestadual
  para AL, com prazo prometido curto e 2.500 km, tem escore de
  atraso MAIOR que um pedido dentro de SP, no mesmo estado, com
  prazo folgado e 100 km (é o padrão que a EDA da Fase 2 mostrou
  nos dados reais: AL 23,9% de atraso × SP 5,9%).
"""

import json
from pathlib import Path

import pytest

import treinar_modelo
from simulador import FEATURES as FEATURES_SIMULADOR
from simulador import prever

RAIZ = Path(__file__).resolve().parent.parent

FACIL = {
    "estado_cliente": "SP", "mesmo_estado": 1,
    "prazo_prometido_dias": 30.0,
    "distancia_km_media": 100.0, "distancia_km_max": 100.0,
}
DIFICIL = {
    "estado_cliente": "AL", "mesmo_estado": 0,
    "prazo_prometido_dias": 7.0,
    "distancia_km_media": 2500.0, "distancia_km_max": 2500.0,
}


def test_schema_do_simulador_e_o_schema_do_treino():
    # Se um dos dois lados mudar a lista de features sem o outro,
    # o simulador passaria a alimentar o Pipeline com a entrada
    # errada — este teste é a trava.
    assert FEATURES_SIMULADOR == treinar_modelo.FEATURES
    assert len(FEATURES_SIMULADOR) == 20  # 17 numéricas + 3 categóricas


def test_metricas_registradas_conferem_com_o_codigo_de_treino():
    metricas = json.loads(
        (RAIZ / "models" / "metricas_modelo.json").read_text(encoding="utf-8"))
    assert metricas["features_numericas"] == treinar_modelo.FEATURES_NUMERICAS
    assert (metricas["features_categoricas"]
            == treinar_modelo.FEATURES_CATEGORICAS)
    assert metricas["divisao"]["treino_linhas"] == 43698
    assert metricas["divisao"]["teste_linhas"] == 52778


def test_antivazamento_sem_coluna_proibida_nas_features():
    # A checagem da Fase 3 (nenhuma feature pós-entrega) também
    # roda como teste: se uma coluna proibida entrar na lista,
    # a suíte quebra antes de qualquer retreino.
    treinar_modelo.checar_antivazamento()


def test_escores_dentro_do_intervalo(modelo, defaults_simulador):
    for valores in ({}, FACIL, DIFICIL):
        escore = prever(modelo, valores, defaults_simulador)["probabilidade"]
        assert 0.0 < escore < 1.0


def test_pedido_dificil_tem_escore_maior_que_o_facil(
        modelo, defaults_simulador):
    facil = prever(modelo, FACIL, defaults_simulador)["probabilidade"]
    dificil = prever(modelo, DIFICIL, defaults_simulador)["probabilidade"]
    assert dificil > facil


def test_faixas_de_risco_dos_cenarios_extremos(modelo, defaults_simulador):
    facil = prever(modelo, FACIL, defaults_simulador)
    dificil = prever(modelo, DIFICIL, defaults_simulador)
    assert facil["faixa"] == "baixo"
    assert dificil["faixa"] == "alto"
    # E a taxa real ancorada na faixa acompanha a ordenação
    assert dificil["taxa_real_faixa"] > facil["taxa_real_faixa"]


@pytest.mark.parametrize("valores", [
    {"distancia_km_media": None, "distancia_km_max": None},
    {"distancia_km_media": 9000.0, "distancia_km_max": 9000.0},
])
def test_distancia_ausente_ou_impossivel_nao_quebra_a_previsao(
        modelo, defaults_simulador, valores):
    resultado = prever(modelo, valores, defaults_simulador)
    assert 0.0 < resultado["probabilidade"] < 1.0
    assert resultado["entrada"].loc[0, "distancia_ausente"] == 1
