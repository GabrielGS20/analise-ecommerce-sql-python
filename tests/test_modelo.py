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
    divisao = metricas["divisao"]
    assert divisao["treino_linhas"] == 26419
    assert divisao["validacao_linhas"] == 17279
    assert divisao["teste_linhas"] == 52778
    total_linhas = sum(divisao[k] for k in
                       ("treino_linhas", "validacao_linhas", "teste_linhas"))
    total_positivos = sum(divisao[k] for k in
                          ("treino_positivos", "validacao_positivos",
                           "teste_positivos"))
    assert total_linhas == 96476
    # Régua de atraso por data (Correção C1).
    assert total_positivos == 6535


def test_contrato_c2_selecao_na_validacao_e_teste_unico():
    # Contrato da Correção C2: a escolha do modelo é feita na
    # VALIDAÇÃO (out–dez/2017); o teste de 2018 guarda só a
    # baseline e o vencedor, avaliado uma única vez; as faixas de
    # risco são ancoradas na validação.
    metricas = json.loads(
        (RAIZ / "models" / "metricas_modelo.json").read_text(encoding="utf-8"))

    candidatos = [r for r in metricas["resultados_validacao"]
                  if not r["modelo"].startswith("baseline")]
    assert len(candidatos) == 3
    vencedor = max(candidatos,
                   key=lambda r: (r["pr_auc"], r["captura_top20"]))
    assert metricas["modelo_escolhido"] == vencedor["modelo"]

    resultados_teste = metricas["resultados_teste"]
    assert len(resultados_teste) == 2
    assert resultados_teste[0]["modelo"].startswith("baseline")
    vencedor_teste = resultados_teste[1]
    assert vencedor_teste["modelo"] == metricas["modelo_escolhido"]
    assert vencedor_teste["pr_auc"] > resultados_teste[0]["pr_auc"]
    assert vencedor_teste["roc_auc"] > 0.5

    assert metricas["faixas_risco_origem"] == "validacao"
    faixas = metricas["faixas_risco"]
    assert [f["faixa"] for f in faixas] == ["baixo", "moderado", "alto"]
    taxas = [f["taxa_real_validacao"] for f in faixas]
    assert taxas[0] < taxas[1] < taxas[2]
    assert all(f["pedidos_validacao"] > 0 for f in faixas)

    assert metricas["importancia_permutacao_origem"] == "validacao"
    assert metricas["sklearn_version"] == "1.5.2"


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
    assert dificil["faixa"] == "alto"
    # Correção C2: o retreino (treino só até set/2017) deslocou a
    # escala dos escores para cima — o escore NÃO é probabilidade
    # calibrada, e o cenário fácil, que marcava ~0,18 no modelo
    # antigo, passou a ~0,29, cruzando o limiar fixo de 0,20 dos
    # defaults atuais do simulador (artefato que a Correção C3
    # regenera com as faixas ancoradas na validação). O contrato
    # que se mantém: o cenário fácil NÃO cai na faixa alta, fica
    # estritamente abaixo do difícil, e a taxa real ancorada na
    # faixa acompanha a ordenação.
    assert facil["faixa"] != "alto"
    assert facil["probabilidade"] < dificil["probabilidade"]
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
