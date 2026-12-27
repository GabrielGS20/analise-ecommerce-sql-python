"""Fase 3 — Modelo de previsão de atraso de entrega.

Treina e avalia modelos de classificação sobre a tabela
``features_pedido`` (Fase 1) para prever se um pedido vai atrasar
(``atrasado`` = 1).

Decisões de desenho (documentadas também no README e no GUIA):

- **Divisão temporal estrita:** treino = compras até 2017-12-31;
  teste = compras em 2018. Nunca embaralhar: embaralhar vazaria
  informação do futuro para o treino e inflaria as métricas.
  ``ano_compra`` é o eixo da divisão, por isso NÃO é feature.
- **Anti-vazamento:** só entram features conhecidas antes da
  entrega (a tabela da Fase 1 já foi construída assim). Um assert
  garante que nenhuma coluna proibida (datas de entrega, nota,
  avaliação, durações reais) está na lista de features.
- **Tudo que é ajustado** (imputação, one-hot, escala) é ajustado
  **só no treino**, dentro de um ``Pipeline`` do sklearn — o teste
  apenas passa pelo pipeline já ajustado.
- **Tratamento da distância:** valores > 4.500 km são fisicamente
  impossíveis no Brasil e vêm de coordenadas erradas do arquivo
  original (8 prefixos, ver Fase 1); são tratados como ausentes.
  Distância ausente (476 pedidos sem geo + os > 4.500 km) é
  imputada pela mediana do treino e ganha a flag
  ``distancia_ausente``.
- **Avaliação por ranking de risco, não por acurácia:** com só
  ~8% de positivos, prever "nunca atrasa" já acerta ~92%. O que
  importa é ROC-AUC, PR-AUC e quantos dos atrasos reais caem nos
  decis de maior risco previsto (captura no top 10% / top 20%).

Uso:
    python src/treinar_modelo.py

Saídas:
    models/modelo_atraso.joblib   — Pipeline completo do melhor modelo
    models/metricas_modelo.json    — métricas, features, importâncias
    output/modelo_resultados.md    — relatório em texto
"""

import json
import logging
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import conectar  # noqa: E402

SEED = 42
RAIZ = Path(__file__).resolve().parent.parent
DIR_MODELOS = RAIZ / "models"
ARQ_JOBLIB = DIR_MODELOS / "modelo_atraso.joblib"
ARQ_METRICAS = DIR_MODELOS / "metricas_modelo.json"
ARQ_RELATORIO = RAIZ / "output" / "modelo_resultados.md"

logger = logging.getLogger(__name__)

ALVO = "atrasado"
DIST_MAX_KM = 4500.0  # acima disso é erro de coordenada, não distância real

# Features numéricas: todas conhecidas antes da entrega.
FEATURES_NUMERICAS = [
    "valor_total",
    "frete_total",
    "frete_sobre_preco",
    "qtd_itens",
    "qtd_vendedores",
    "peso_total_g",
    "volume_total_cm3",
    "preco_medio_item",
    "prazo_prometido_dias",
    "tempo_aprovacao_horas",
    "distancia_km_media",
    "distancia_km_max",
    "mesmo_estado",
    "mes_compra",
    "dia_semana_compra",
    "num_parcelas",
    "distancia_ausente",  # criada em preparar(): 1 quando a distância faltava
]

# Features categóricas. Não existe coluna de estado do vendedor na
# features_pedido: a informação entra por `mesmo_estado` (numérica).
FEATURES_CATEGORICAS = [
    "estado_cliente",
    "categoria_principal",
    "pagamento_principal",
]

FEATURES = FEATURES_NUMERICAS + FEATURES_CATEGORICAS

# Colunas que NUNCA podem ser feature (pós-entrega ou o próprio alvo).
PROIBIDAS = [
    "order_id",
    "atrasado",
    "ano_compra",  # eixo da divisão temporal
    "data_entrega_cliente",
    "data_entrega_estimada",
    "data_entrega_transportadora",
    "nota",
    "avaliacao",
    "review_id",
]


def checar_antivazamento():
    """Garante que nenhuma coluna proibida está entre as features."""
    for coluna in FEATURES:
        assert coluna not in PROIBIDAS, f"VAZAMENTO: {coluna} é proibida"
        nome = coluna.lower()
        assert "entrega" not in nome, f"VAZAMENTO: {coluna} é pós-entrega"
        assert "nota" not in nome and "avalia" not in nome, (
            f"VAZAMENTO: {coluna} é avaliação do cliente"
        )


def carregar_features():
    """Lê a tabela features_pedido do banco (fonte única da Fase 1)."""
    with conectar(somente_leitura=True) as con:
        df = pd.read_sql_query("SELECT * FROM features_pedido", con)
    return df


def preparar(df):
    """Aplica as regras determinísticas (não ajustadas) e devolve
    (treino, teste) já divididos por tempo.

    Regras linha a linha (não aprendem nada dos dados, por isso podem
    ser aplicadas antes da divisão): distância > 4.500 km vira
    ausente e a flag `distancia_ausente` marca toda distância que
    falta. Tudo que é *ajustado* (medianas, categorias, escala)
    acontece depois, dentro do Pipeline, só no treino.
    """
    df = df.copy()
    for col in ("distancia_km_media", "distancia_km_max"):
        df.loc[df[col] > DIST_MAX_KM, col] = np.nan
    df["distancia_ausente"] = df["distancia_km_media"].isna().astype(int)

    treino = df[df["ano_compra"] <= 2017].reset_index(drop=True)
    teste = df[df["ano_compra"] == 2018].reset_index(drop=True)
    return treino, teste


def montar_preprocessador(com_escala=False, denso=False):
    """Pré-processamento ajustado só no treino (dentro do Pipeline).

    `denso=True` faz o one-hot sair como matriz densa — o
    HistGradientBoosting não aceita matriz esparsa.
    """
    numericas = Pipeline(
        steps=[
            ("imputar", SimpleImputer(strategy="median")),
            ("escala", StandardScaler() if com_escala else "passthrough"),
        ]
    )
    categoricas = Pipeline(
        steps=[
            ("imputar", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=not denso)),
        ]
    )
    return ColumnTransformer(
        transformers=[
            ("num", numericas, FEATURES_NUMERICAS),
            ("cat", categoricas, FEATURES_CATEGORICAS),
        ]
    )


def captura_ranking(y_verdadeiro, probabilidades, fracao):
    """% dos atrasos reais que caem nos `fracao` de maior risco previsto."""
    n = int(np.ceil(fracao * len(y_verdadeiro)))
    ordem = np.argsort(-probabilidades, kind="stable")
    top = np.asarray(y_verdadeiro)[ordem[:n]]
    return float(top.sum() / np.sum(y_verdadeiro))


def avaliar(nome, y_verdadeiro, probabilidades):
    """Calcula o pacote completo de métricas no conjunto de teste."""
    y_verdadeiro = np.asarray(y_verdadeiro)
    pred = (probabilidades >= 0.5).astype(int)
    return {
        "modelo": nome,
        "acuracia": float(accuracy_score(y_verdadeiro, pred)),
        "roc_auc": float(roc_auc_score(y_verdadeiro, probabilidades)),
        "pr_auc": float(average_precision_score(y_verdadeiro, probabilidades)),
        "precisao_0.5": float(precision_score(y_verdadeiro, pred, zero_division=0)),
        "recall_0.5": float(recall_score(y_verdadeiro, pred, zero_division=0)),
        "f1_0.5": float(f1_score(y_verdadeiro, pred, zero_division=0)),
        "captura_top10": captura_ranking(y_verdadeiro, probabilidades, 0.10),
        "captura_top20": captura_ranking(y_verdadeiro, probabilidades, 0.20),
        "lift_top10": captura_ranking(y_verdadeiro, probabilidades, 0.10) / 0.10,
    }


def definir_modelos():
    """Os três modelos comparados, todos com a mesma divisão/avaliação."""
    logistica = Pipeline(
        steps=[
            ("prep", montar_preprocessador(com_escala=True)),
            (
                "modelo",
                LogisticRegression(
                    class_weight="balanced", max_iter=1000, random_state=SEED
                ),
            ),
        ]
    )
    floresta = Pipeline(
        steps=[
            ("prep", montar_preprocessador()),
            (
                "modelo",
                RandomForestClassifier(
                    n_estimators=300,
                    class_weight="balanced_subsample",
                    n_jobs=-1,
                    random_state=SEED,
                ),
            ),
        ]
    )
    # HistGradientBoosting: implementação moderna de boosting do
    # sklearn — rápida em base tabular deste tamanho e forte com
    # interações não lineares, sem depender de biblioteca externa
    # (XGBoost/LightGBM). Não tem class_weight, então o balanceamento
    # entra via sample_weight na chamada de fit.
    boosting = Pipeline(
        steps=[
            ("prep", montar_preprocessador(denso=True)),
            (
                "modelo",
                HistGradientBoostingClassifier(
                    max_iter=300, learning_rate=0.08, random_state=SEED
                ),
            ),
        ]
    )
    return {"logistica": logistica, "random_forest": floresta, "hist_gb": boosting}


def pesos_balanceados(y):
    """Pesos inversos à frequência da classe (para o HistGB)."""
    y = np.asarray(y)
    n_pos = y.sum()
    n_neg = len(y) - n_pos
    return np.where(y == 1, len(y) / (2 * n_pos), len(y) / (2 * n_neg))


def treinar_e_avaliar(treino, teste):
    """Treina os modelos no treino e avalia todos no teste."""
    X_tr, y_tr = treino[FEATURES], treino[ALVO].to_numpy()
    X_te, y_te = teste[FEATURES], teste[ALVO].to_numpy()

    resultados = []

    # Baseline burra: prever sempre "não atrasa".
    resultados.append(
        {
            "modelo": "baseline_sempre_no_prazo",
            "acuracia": float(accuracy_score(y_te, np.zeros_like(y_te))),
            "roc_auc": 0.5,
            "pr_auc": float(y_te.mean()),  # prevalência = PR-AUC de um chute
            "precisao_0.5": 0.0,
            "recall_0.5": 0.0,
            "f1_0.5": 0.0,
            "captura_top10": 0.10,
            "captura_top20": 0.20,
            "lift_top10": 1.0,
        }
    )

    pipelines = {}
    for nome, pipe in definir_modelos().items():
        if nome == "hist_gb":
            pipe.fit(X_tr, y_tr, modelo__sample_weight=pesos_balanceados(y_tr))
        else:
            pipe.fit(X_tr, y_tr)
        prob = pipe.predict_proba(X_te)[:, 1]
        resultados.append(avaliar(nome, y_te, prob))
        pipelines[nome] = pipe

    return resultados, pipelines


def importancia_permutacao(pipe, teste, n_amostra=5000):
    """Permutation importance (queda de PR-AUC) numa amostra do teste."""
    amostra = teste.sample(n=min(n_amostra, len(teste)), random_state=SEED)
    resultado = permutation_importance(
        pipe,
        amostra[FEATURES],
        amostra[ALVO].to_numpy(),
        n_repeats=5,
        random_state=SEED,
        scoring="average_precision",
        n_jobs=-1,
    )
    ordem = np.argsort(-resultado.importances_mean)
    return [
        {
            "feature": FEATURES[i],
            "importancia_pr_auc": float(resultado.importances_mean[i]),
            "desvio": float(resultado.importances_std[i]),
        }
        for i in ordem
    ]


def _fmt(n):
    """Formata inteiro com ponto como separador de milhar (pt-BR)."""
    return f"{n:,}".replace(",", ".")


def gerar_relatorio(resultados, melhor_nome, matriz, importancia, treino, teste):
    """Escreve output/modelo_resultados.md com a tabela de métricas."""
    linhas = [
        "# Fase 3 — Resultados do modelo de previsão de atraso",
        "",
        "Gerado por `src/treinar_modelo.py` (seed 42). Divisão temporal: "
        f"treino ≤ 2017 ({_fmt(len(treino))} pedidos, "
        f"{_fmt(int(treino[ALVO].sum()))} atrasos = "
        f"{treino[ALVO].mean():.2%}); teste 2018 "
        f"({_fmt(len(teste))} pedidos, "
        f"{_fmt(int(teste[ALVO].sum()))} atrasos = "
        f"{teste[ALVO].mean():.2%}).",
        "",
        "| Modelo | Acurácia | ROC-AUC | PR-AUC | Precisão@0,5 | Recall@0,5 | F1 | Captura top 10% | Captura top 20% |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in resultados:
        linhas.append(
            f"| {r['modelo']} | {r['acuracia']:.3f} | {r['roc_auc']:.3f} | "
            f"{r['pr_auc']:.3f} | {r['precisao_0.5']:.3f} | "
            f"{r['recall_0.5']:.3f} | {r['f1_0.5']:.3f} | "
            f"{r['captura_top10']:.1%} | {r['captura_top20']:.1%} |"
        )
    linhas += [
        "",
        f"**Melhor modelo (por PR-AUC + ranking): `{melhor_nome}`.** "
        "A baseline de prever sempre 'não atrasa' tem a maior acurácia "
        "da tabela — e é inútil: recall zero, captura de ranking igual "
        "ao aleatório. É por isso que a escolha é por PR-AUC e captura "
        "nos decis de risco, não por acurácia.",
        "",
        "Matriz de confusão do melhor modelo (limiar 0,5) — "
        f"VP={matriz[1][1]}, FP={matriz[0][1]}, FN={matriz[1][0]}, "
        f"VN={matriz[0][0]}.",
        "",
        "## Importância das variáveis (permutation, queda de PR-AUC)",
        "",
    ]
    for item in importancia[:10]:
        linhas.append(
            f"- `{item['feature']}`: {item['importancia_pr_auc']:.4f} "
            f"(± {item['desvio']:.4f})"
        )
    linhas.append("")
    ARQ_RELATORIO.write_text("\n".join(linhas), encoding="utf-8")


def main():
    checar_antivazamento()
    df = carregar_features()
    treino, teste = preparar(df)

    assert len(treino) + len(teste) == len(df) == 96476, (
        f"totais não batem: {len(treino)} + {len(teste)} != {len(df)}"
    )
    assert int(treino[ALVO].sum() + teste[ALVO].sum()) == 7827

    resultados, pipelines = treinar_e_avaliar(treino, teste)

    candidatos = [r for r in resultados if not r["modelo"].startswith("baseline")]
    melhor = max(candidatos, key=lambda r: (r["pr_auc"], r["captura_top20"]))
    melhor_nome = melhor["modelo"]
    melhor_pipe = pipelines[melhor_nome]

    y_te = teste[ALVO].to_numpy()
    pred = (melhor_pipe.predict_proba(teste[FEATURES])[:, 1] >= 0.5).astype(int)
    matriz = confusion_matrix(y_te, pred).tolist()
    importancia = importancia_permutacao(melhor_pipe, teste)

    DIR_MODELOS.mkdir(exist_ok=True)
    joblib.dump(melhor_pipe, ARQ_JOBLIB)

    metricas = {
        "modelo_escolhido": melhor_nome,
        "criterio_escolha": "maior PR-AUC no teste (desempate: captura top 20%)",
        "seed": SEED,
        "divisao": {
            "treino_ate": "2017-12-31",
            "treino_linhas": int(len(treino)),
            "treino_positivos": int(treino[ALVO].sum()),
            "teste_ano": 2018,
            "teste_linhas": int(len(teste)),
            "teste_positivos": int(teste[ALVO].sum()),
        },
        "features_numericas": FEATURES_NUMERICAS,
        "features_categoricas": FEATURES_CATEGORICAS,
        "resultados": resultados,
        "matriz_confusao_melhor": {
            "vn": matriz[0][0],
            "fp": matriz[0][1],
            "fn": matriz[1][0],
            "vp": matriz[1][1],
        },
        "importancia_permutacao": importancia,
    }
    ARQ_METRICAS.write_text(
        json.dumps(metricas, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    gerar_relatorio(resultados, melhor_nome, matriz, importancia, treino, teste)

    logger.info(f"Treino: {len(treino):,} ({int(treino[ALVO].sum()):,} "
                f"positivos) | Teste: {len(teste):,} "
                f"({int(teste[ALVO].sum()):,} positivos)")
    for r in resultados:
        logger.info(f"{r['modelo']:>28}: ROC-AUC={r['roc_auc']:.3f} "
                    f"PR-AUC={r['pr_auc']:.3f} recall={r['recall_0.5']:.3f} "
                    f"top10={r['captura_top10']:.1%} "
                    f"top20={r['captura_top20']:.1%}")
    logger.info(f"Melhor modelo: {melhor_nome} -> {ARQ_JOBLIB}")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
