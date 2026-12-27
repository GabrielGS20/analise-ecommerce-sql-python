"""Fase 5 — Gera os agregados leves que o dashboard Streamlit lê.

O app (``app/streamlit_app.py``) NÃO deve depender do banco de
~114 MB nem da ``features_pedido`` completa: ele lê arquivos
pequenos e versionados em ``data/processed/``. Este script é quem
os produz, a partir das fontes de cada fase:

- ``agregados_kpis.json`` — KPIs da visão geral (features_pedido +
  avaliação mais recente por pedido, critério da Fase 2).
- ``atraso_por_estado.csv`` — taxa de atraso por estado do cliente
  (features_pedido).
- ``atraso_por_distancia.csv`` — taxa de atraso por faixa de
  distância (mesmas faixas e exclusões da Fase 2: fora os 476 sem
  distância e os 4 com distância > 4.500 km).
- ``demanda_semanal.csv`` — série semanal do recorte utilizável
  da Fase 4 (seg 02/jan/2017 a seg 13/ago/2018, 85 semanas).
- ``previsao_demanda.csv`` — previsão de 8 semanas pelo método
  vencedor da Fase 4 (média móvel de 4 semanas, recursiva,
  reajustada nas 85 semanas).
- ``previsao_metricas.json`` — tabela de métricas do backtest,
  extraída de ``output/previsao_resultados.md`` (o arquivo-fonte
  da Fase 4; nada é digitado na mão aqui).
- ``simulador_defaults.json`` — medianas e modas do TREINO
  (≤ 2017) para os defaults do simulador, opções reais das
  categóricas e as faixas de risco do modelo, ancoradas na taxa
  real de atraso observada no teste de 2018 em cada faixa de
  probabilidade prevista (ver ``faixa_risco`` no app).

Uso:
    python src/gerar_agregados_app.py
"""

import json
import logging
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import conectar  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
PROCESSED = RAIZ / "data" / "processed"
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

logger = logging.getLogger(__name__)


def carregar_features(con):
    return pd.read_sql_query("SELECT * FROM features_pedido", con)


def gerar_kpis(con, f):
    """KPIs da visão geral + notas (avaliação mais recente/pedido)."""
    av = pd.read_sql_query(
        "SELECT order_id, nota, data_criacao FROM avaliacoes", con)
    av = (av.sort_values("data_criacao")
            .drop_duplicates("order_id", keep="last"))
    fn = f.merge(av[["order_id", "nota"]], on="order_id", how="left")
    notas = fn.dropna(subset=["nota"]).groupby("atrasado")["nota"].mean()
    kpis = {
        "pedidos_entregues": int(len(f)),
        "atrasos": int(f["atrasado"].sum()),
        "taxa_atraso": float(f["atrasado"].mean()),
        "receita_itens": float(f["valor_total"].sum()),
        "ticket_medio": float(f["valor_total"].mean()),
        "nota_no_prazo": float(notas.loc[0]),
        "nota_atrasado": float(notas.loc[1]),
        "pedidos_avaliados": int(fn["nota"].notna().sum()),
    }
    (PROCESSED / "agregados_kpis.json").write_text(
        json.dumps(kpis, ensure_ascii=False, indent=2), encoding="utf-8")
    return kpis


def gerar_atraso_estado(f):
    g = (f.groupby("estado_cliente")["atrasado"]
           .agg(["size", "mean"])
           .rename(columns={"size": "pedidos", "mean": "taxa_atraso"})
           .reset_index())
    g.to_csv(PROCESSED / "atraso_por_estado.csv", index=False)
    return g


def gerar_atraso_distancia(f):
    d = f[f["distancia_km_media"].notna()].copy()
    d = d[d["distancia_km_media"] <= DIST_MAX_KM]
    bins = [0, 100, 300, 500, 1000, 1500, 2000, 3000, 4500]
    rotulos = ["até 100", "100–300", "300–500", "500–1.000", "1.000–1.500",
               "1.500–2.000", "2.000–3.000", "3.000–4.500"]
    d["faixa"] = pd.cut(d["distancia_km_media"], bins=bins, labels=rotulos)
    g = (d.groupby("faixa", observed=True)["atrasado"]
           .agg(["size", "mean"])
           .rename(columns={"size": "pedidos", "mean": "taxa_atraso"})
           .reset_index())
    g.to_csv(PROCESSED / "atraso_por_distancia.csv", index=False)
    return g


def gerar_demanda(con):
    pedidos = pd.read_sql_query(
        "SELECT order_id, data_compra FROM pedidos", con,
        parse_dates=["data_compra"])
    itens = pd.read_sql_query("SELECT order_id, preco FROM itens_pedido", con)
    receita = itens.groupby("order_id")["preco"].sum().rename("receita_pedido")
    pedidos = pedidos.merge(receita, on="order_id", how="left")
    pedidos["semana"] = (pedidos.data_compra.dt.to_period("W")
                          .apply(lambda r: r.start_time))
    semanal = (pedidos.groupby("semana")
                      .agg(pedidos=("order_id", "count"),
                           receita=("receita_pedido", "sum"))
                      .reset_index())
    serie = semanal[(semanal["semana"] >= "2017-01-02")
                    & (semanal["semana"] <= "2018-08-13")].copy()
    assert len(serie) == 85, f"recorte com {len(serie)} semanas (esperado 85)"
    assert int(serie["pedidos"].sum()) == 97891
    serie["semana"] = serie["semana"].dt.strftime("%Y-%m-%d")
    serie.to_csv(PROCESSED / "demanda_semanal.csv", index=False)

    # Previsão: média móvel de 4 semanas recursiva (vencedor da
    # Fase 4), reajustada nas 85 semanas do recorte.
    historico = list(semanal.set_index("semana")["pedidos"]
                     .loc["2017-01-02":"2018-08-13"].astype(float))
    previsao = []
    for _ in range(8):
        p = float(np.mean(historico[-4:]))
        previsao.append(p)
        historico.append(p)
    datas = pd.date_range("2018-08-20", periods=8, freq="W-MON")
    prev = pd.DataFrame({"semana": datas.strftime("%Y-%m-%d"),
                         "previsao": np.round(previsao, 0)})
    prev.to_csv(PROCESSED / "previsao_demanda.csv", index=False)
    return serie, prev


def gerar_metricas_previsao():
    """Extrai a tabela de métricas de output/previsao_resultados.md."""
    texto = (RAIZ / "output" / "previsao_resultados.md").read_text(
        encoding="utf-8")
    linhas = []
    for linha in texto.splitlines():
        m = re.match(r"\| (.+?) \| \*{0,2}([\d.,]+)\*{0,2} \| "
                     r"\*{0,2}([\d.,]+)\*{0,2} \| \*{0,2}([\d.,]+)%\*{0,2} \|",
                     linha)
        if m and "Método" not in m.group(1):
            linhas.append({
                "metodo": m.group(1).replace("**", ""),
                "mae": float(m.group(2).replace(".", "").replace(",", ".")),
                "rmse": float(m.group(3).replace(".", "").replace(",", ".")),
                "mape_pct": float(m.group(4).replace(",", ".")),
            })
    assert len(linhas) == 4, f"métricas extraídas: {len(linhas)}"
    (PROCESSED / "previsao_metricas.json").write_text(
        json.dumps(linhas, ensure_ascii=False, indent=2), encoding="utf-8")
    return linhas


def gerar_defaults_simulador(f):
    """Medianas/modas do treino + faixas de risco ancoradas no teste."""
    d = f.copy()
    for col in ("distancia_km_media", "distancia_km_max"):
        d.loc[d[col] > DIST_MAX_KM, col] = np.nan
    d["distancia_ausente"] = d["distancia_km_media"].isna().astype(int)
    treino = d[d["ano_compra"] <= 2017]
    teste = d[d["ano_compra"] == 2018]

    defaults = {
        "medianas_treino": {c: float(treino[c].median())
                            for c in FEATURES_NUMERICAS},
        "modas_treino": {c: str(treino[c].mode()[0])
                         for c in FEATURES_CATEGORICAS},
        "opcoes": {
            "estado_cliente": sorted(d["estado_cliente"].unique().tolist()),
            "categoria_principal": (d["categoria_principal"]
                                    .value_counts().index.tolist()),
            "pagamento_principal": sorted(
                d["pagamento_principal"].unique().tolist()),
        },
        "prevalencia_geral": float(d["atrasado"].mean()),
        "prevalencia_teste_2018": float(teste["atrasado"].mean()),
    }

    # Faixas de risco: limiares sobre a probabilidade prevista e a
    # taxa REAL de atraso de cada faixa no teste de 2018. O modelo
    # foi treinado com pesos balanceados, então a probabilidade é
    # um escore de risco relativo (não calibrado); as faixas são a
    # âncora empírica que traduz o escore para taxa observada.
    import joblib
    modelo = joblib.load(RAIZ / "models" / "modelo_atraso.joblib")
    prob = modelo.predict_proba(teste[FEATURES])[:, 1]
    t = pd.DataFrame({"prob": prob, "atrasado": teste["atrasado"].values})
    faixas = []
    for nome, lo, hi in [("baixo", 0.0, 0.20), ("moderado", 0.20, 0.50),
                         ("alto", 0.50, 1.01)]:
        parte = t[(t["prob"] > lo) & (t["prob"] <= hi)] if lo > 0 else \
            t[t["prob"] <= hi]
        faixas.append({
            "faixa": nome, "limiar_inferior": lo, "limiar_superior": min(hi, 1.0),
            "taxa_real_teste_2018": float(parte["atrasado"].mean()),
            "pedidos_teste_2018": int(len(parte)),
        })
    defaults["faixas_risco"] = faixas
    (PROCESSED / "simulador_defaults.json").write_text(
        json.dumps(defaults, ensure_ascii=False, indent=2), encoding="utf-8")
    return defaults


def main():
    PROCESSED.mkdir(parents=True, exist_ok=True)
    with conectar(somente_leitura=True) as con:
        f = carregar_features(con)
        kpis = gerar_kpis(con, f)
        serie, prev = gerar_demanda(con)
    gerar_atraso_estado(f)
    gerar_atraso_distancia(f)
    gerar_metricas_previsao()
    defaults = gerar_defaults_simulador(f)

    logger.info(f"KPIs: {kpis['pedidos_entregues']} pedidos, "
                f"atraso {kpis['taxa_atraso']:.2%}, "
                f"nota {kpis['nota_no_prazo']:.2f} x "
                f"{kpis['nota_atrasado']:.2f}")
    logger.info(f"Demanda: {len(serie)} semanas, previsão média "
                f"{prev['previsao'].mean():.0f}/semana")
    logger.info("Faixas de risco (taxa real no teste 2018): "
                + ", ".join(f"{x['faixa']}={x['taxa_real_teste_2018']:.1%}"
                            for x in defaults["faixas_risco"]))
    logger.info("Agregados gerados em data/processed/")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
