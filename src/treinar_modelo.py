"""Fase 3 — Modelo de previsão de atraso de entrega.

Treina e avalia modelos de classificação sobre a tabela
``features_pedido`` (Fase 1) para prever se um pedido vai atrasar
(``atrasado`` = 1).

Decisões de desenho (documentadas também no README e no GUIA):

- **Divisão temporal estrita em três conjuntos** (Correção C2):
  treino = compras até 2017-09-30; validação = out–dez/2017;
  teste = compras em 2018. Nunca embaralhar: embaralhar vazaria
  informação do futuro para o treino e inflaria as métricas.
  ``ano_compra``/``mes_compra`` são o eixo da divisão.
- **Seleção na validação, teste tocado uma única vez:** os
  candidatos são treinados só no treino e comparados na
  validação (maior PR-AUC; desempate: captura no top 20%). As
  faixas de risco do simulador e a importância por permutação
  também são calculadas na validação. O teste de 2018 é
  avaliado uma única vez, no fim, só com o modelo vencedor —
  sem retreino em treino+validação. (Antes da C2 a seleção e
  as faixas eram feitas no próprio teste, o que o contaminava
  como conjunto de avaliação.)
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
import sklearn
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
    (treino, validacao, teste) já divididos por tempo.

    Regras linha a linha (não aprendem nada dos dados, por isso podem
    ser aplicadas antes da divisão): distância > 4.500 km vira
    ausente e a flag `distancia_ausente` marca toda distância que
    falta. Tudo que é *ajustado* (medianas, categorias, escala)
    acontece depois, dentro do Pipeline, só no treino.

    Cortes temporais (Correção C2): treino até 2017-09-30,
    validação em out–dez/2017, teste em 2018.
    """
    df = df.copy()
    for col in ("distancia_km_media", "distancia_km_max"):
        df.loc[df[col] > DIST_MAX_KM, col] = np.nan
    df["distancia_ausente"] = df["distancia_km_media"].isna().astype(int)

    treino = df[
        (df["ano_compra"] < 2017)
        | ((df["ano_compra"] == 2017) & (df["mes_compra"] <= 9))
    ].reset_index(drop=True)
    validacao = df[
        (df["ano_compra"] == 2017) & (df["mes_compra"] >= 10)
    ].reset_index(drop=True)
    teste = df[df["ano_compra"] >= 2018].reset_index(drop=True)
    return treino, validacao, teste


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
    """Calcula o pacote completo de métricas de um conjunto
    (validação ou teste), a partir de um único vetor de
    probabilidades já calculado — as capturas são computadas uma
    vez e reutilizadas (inclusive no lift)."""
    y_verdadeiro = np.asarray(y_verdadeiro)
    pred = (probabilidades >= 0.5).astype(int)
    captura10 = captura_ranking(y_verdadeiro, probabilidades, 0.10)
    captura20 = captura_ranking(y_verdadeiro, probabilidades, 0.20)
    return {
        "modelo": nome,
        "acuracia": float(accuracy_score(y_verdadeiro, pred)),
        "roc_auc": float(roc_auc_score(y_verdadeiro, probabilidades)),
        "pr_auc": float(average_precision_score(y_verdadeiro, probabilidades)),
        "precisao_0.5": float(precision_score(y_verdadeiro, pred, zero_division=0)),
        "recall_0.5": float(recall_score(y_verdadeiro, pred, zero_division=0)),
        "f1_0.5": float(f1_score(y_verdadeiro, pred, zero_division=0)),
        "captura_top10": captura10,
        "captura_top20": captura20,
        "lift_top10": captura10 / 0.10,
    }


def resultado_baseline(y_verdadeiro):
    """Baseline burra de um conjunto: prever sempre "não atrasa".

    A PR-AUC dela é a prevalência do conjunto — o piso que
    qualquer modelo precisa superar para valer alguma coisa.
    """
    y_verdadeiro = np.asarray(y_verdadeiro)
    return {
        "modelo": "baseline_sempre_no_prazo",
        "acuracia": float(accuracy_score(y_verdadeiro, np.zeros_like(y_verdadeiro))),
        "roc_auc": 0.5,
        "pr_auc": float(y_verdadeiro.mean()),  # prevalência = PR-AUC de um chute
        "precisao_0.5": 0.0,
        "recall_0.5": 0.0,
        "f1_0.5": 0.0,
        "captura_top10": 0.10,
        "captura_top20": 0.20,
        "lift_top10": 1.0,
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


def treinar_candidatos(treino):
    """Treina todos os candidatos SOMENTE no treino."""
    X_tr, y_tr = treino[FEATURES], treino[ALVO].to_numpy()
    pipelines = {}
    for nome, pipe in definir_modelos().items():
        if nome == "hist_gb":
            pipe.fit(X_tr, y_tr, modelo__sample_weight=pesos_balanceados(y_tr))
        else:
            pipe.fit(X_tr, y_tr)
        pipelines[nome] = pipe
    return pipelines


def probabilidades(pipelines, conjunto):
    """Um único predict_proba por candidato no conjunto dado."""
    X = conjunto[FEATURES]
    return {nome: pipe.predict_proba(X)[:, 1] for nome, pipe in pipelines.items()}


def avaliar_conjunto(probs, y_verdadeiro):
    """Baseline + métricas de cada candidato num conjunto, a partir
    das probabilidades já calculadas (sem recalcular nada)."""
    resultados = [resultado_baseline(y_verdadeiro)]
    for nome, prob in probs.items():
        resultados.append(avaliar(nome, y_verdadeiro, prob))
    return resultados


# Limiares das faixas de risco sobre o escore do modelo (os mesmos
# usados pelo simulador desde a Fase 5).
LIMIARES_FAIXAS = [(0.20, "baixo"), (0.50, "moderado"), (float("inf"), "alto")]


def calcular_faixas(probabilidades_vencedor, y_verdadeiro):
    """Faixas de risco ancoradas num conjunto (a validação, na C2).

    Para cada faixa de escore: quantos pedidos caíram nela e qual
    foi a taxa REAL de atraso observada — é essa taxa que o
    simulador mostra ao usuário, porque o escore bruto do modelo
    não é probabilidade calibrada.
    """
    prob = np.asarray(probabilidades_vencedor)
    y = np.asarray(y_verdadeiro)
    faixas = []
    inferior = 0.0
    for superior, nome in LIMIARES_FAIXAS:
        if nome == "baixo":
            mascara = prob <= superior
        elif nome == "alto":
            mascara = prob > inferior
        else:
            mascara = (prob > inferior) & (prob <= superior)
        parte = y[mascara]
        faixas.append(
            {
                "faixa": nome,
                "limiar_inferior": float(inferior),
                "limiar_superior": None if superior == float("inf") else float(superior),
                "pedidos_validacao": int(len(parte)),
                "taxa_real_validacao": float(parte.mean()) if len(parte) else None,
            }
        )
        inferior = superior
    return faixas


def importancia_permutacao(pipe, conjunto, n_amostra=5000):
    """Permutation importance (queda de PR-AUC) numa amostra do
    conjunto dado (a validação, na C2 — nunca o teste)."""
    amostra = conjunto.sample(n=min(n_amostra, len(conjunto)), random_state=SEED)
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


def _tabela_metricas(resultados):
    linhas = [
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
    return linhas


def _resumo_conjunto(nome, conjunto):
    return (
        f"{nome} ({_fmt(len(conjunto))} pedidos, "
        f"{_fmt(int(conjunto[ALVO].sum()))} atrasos = "
        f"{conjunto[ALVO].mean():.2%})"
    )


def gerar_relatorio(resultados_validacao, resultados_teste, melhor_nome,
                    matriz, importancia, faixas, treino, validacao, teste):
    """Escreve output/modelo_resultados.md: seleção na validação,
    reporte único do teste, faixas ancoradas na validação."""
    linhas = [
        "# Fase 3 — Resultados do modelo de previsão de atraso",
        "",
        f"Gerado por `src/treinar_modelo.py` (seed 42, scikit-learn "
        f"{sklearn.__version__}). Divisão temporal em três conjuntos: "
        + "; ".join([
            _resumo_conjunto("treino até set/2017", treino),
            _resumo_conjunto("validação out–dez/2017", validacao),
            _resumo_conjunto("teste 2018", teste),
        ]) + ".",
        "",
        "## Seleção de modelo — validação (out–dez/2017)",
        "",
        "Candidatos treinados só no treino e comparados aqui; o "
        "teste de 2018 não participa de nenhuma escolha.",
        "",
    ]
    linhas += _tabela_metricas(resultados_validacao)
    linhas += [
        "",
        f"**Modelo escolhido (maior PR-AUC na validação, desempate "
        f"pela captura no top 20%): `{melhor_nome}`.** A baseline de "
        "prever sempre 'não atrasa' tem acurácia alta nas duas "
        "tabelas — e é inútil: recall zero, captura de ranking igual "
        "ao aleatório. É por isso que a escolha é por PR-AUC e "
        "captura nos decis de risco, não por acurácia.",
        "",
        "## Teste 2018 — avaliação única do modelo escolhido",
        "",
        "O teste foi avaliado uma única vez, no fim, só com o "
        "vencedor (sem retreino em treino+validação):",
        "",
    ]
    linhas += _tabela_metricas(resultados_teste)
    linhas += [
        "",
        "Matriz de confusão do modelo escolhido no teste (limiar "
        f"0,5) — VP={matriz[1][1]}, FP={matriz[0][1]}, "
        f"FN={matriz[1][0]}, VN={matriz[0][0]}.",
        "",
        "## Faixas de risco (ancoradas na validação)",
        "",
        "O escore do modelo não é probabilidade calibrada; cada "
        "faixa mostra a taxa REAL de atraso observada na validação "
        "para pedidos com aquele escore:",
        "",
        "| Faixa | Escore | Pedidos na validação | Taxa real de atraso |",
        "|---|---|---|---|",
    ]
    for f in faixas:
        if f["faixa"] == "baixo":
            escore = f"≤ {f['limiar_superior']:.2f}"
        elif f["faixa"] == "alto":
            escore = f"> {f['limiar_inferior']:.2f}"
        else:
            escore = (f"{f['limiar_inferior']:.2f} – "
                      f"{f['limiar_superior']:.2f}")
        linhas.append(
            f"| {f['faixa']} | {escore} | "
            f"{_fmt(f['pedidos_validacao'])} | "
            f"{f['taxa_real_validacao']:.1%} |"
        )
    linhas += [
        "",
        "## Importância das variáveis (permutation na validação, "
        "queda de PR-AUC)",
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
    treino, validacao, teste = preparar(df)

    assert len(treino) + len(validacao) + len(teste) == len(df) == 96476, (
        f"totais não batem: {len(treino)} + {len(validacao)} + "
        f"{len(teste)} != {len(df)}"
    )
    assert int(
        treino[ALVO].sum() + validacao[ALVO].sum() + teste[ALVO].sum()
    ) == 6535, "total de atrasos (régua por data, Correção C1) não bate"

    for nome, conjunto in (("treino", treino), ("validação", validacao),
                           ("teste", teste)):
        logger.info(
            f"{nome}: {len(conjunto):,} pedidos, "
            f"{int(conjunto[ALVO].sum()):,} positivos "
            f"({conjunto[ALVO].mean():.2%}); tempo_aprovacao_horas "
            f"nulos: {int(conjunto['tempo_aprovacao_horas'].isna().sum())} "
            "(imputados pela mediana dentro do Pipeline)"
        )

    # 1) Candidatos treinados SÓ no treino; seleção na VALIDAÇÃO.
    pipelines = treinar_candidatos(treino)
    y_val = validacao[ALVO].to_numpy()
    probs_val = probabilidades(pipelines, validacao)
    resultados_validacao = avaliar_conjunto(probs_val, y_val)

    candidatos = [
        r for r in resultados_validacao if not r["modelo"].startswith("baseline")
    ]
    melhor = max(candidatos, key=lambda r: (r["pr_auc"], r["captura_top20"]))
    melhor_nome = melhor["modelo"]
    melhor_pipe = pipelines[melhor_nome]
    prob_val_vencedor = probs_val[melhor_nome]

    # 2) Faixas de risco e importância: também na VALIDAÇÃO.
    faixas = calcular_faixas(prob_val_vencedor, y_val)
    taxas = [f["taxa_real_validacao"] for f in faixas]
    assert all(t is not None for t in taxas), "faixa de risco vazia na validação"
    assert taxas[0] < taxas[1] < taxas[2], (
        f"faixas fora de ordem na validação: {taxas}"
    )
    for f in faixas:
        assert f["pedidos_validacao"] >= 0.05 * len(validacao), (
            f"faixa {f['faixa']} com menos de 5% da validação"
        )
    importancia = importancia_permutacao(melhor_pipe, validacao)

    # 3) TESTE 2018: uma única avaliação, só do vencedor, sem retreino.
    y_te = teste[ALVO].to_numpy()
    prob_te = melhor_pipe.predict_proba(teste[FEATURES])[:, 1]
    resultados_teste = [
        resultado_baseline(y_te),
        avaliar(melhor_nome, y_te, prob_te),
    ]
    matriz = confusion_matrix(y_te, (prob_te >= 0.5).astype(int)).tolist()

    DIR_MODELOS.mkdir(exist_ok=True)
    joblib.dump(melhor_pipe, ARQ_JOBLIB)

    metricas = {
        "modelo_escolhido": melhor_nome,
        "criterio_escolha": (
            "maior PR-AUC na validação out–dez/2017 "
            "(desempate: captura top 20%)"
        ),
        "seed": SEED,
        "sklearn_version": sklearn.__version__,
        "divisao": {
            "treino_periodo": "2016-01 a 2017-09",
            "treino_linhas": int(len(treino)),
            "treino_positivos": int(treino[ALVO].sum()),
            "treino_aprovacao_nulos": int(
                treino["tempo_aprovacao_horas"].isna().sum()),
            "validacao_periodo": "2017-10 a 2017-12",
            "validacao_linhas": int(len(validacao)),
            "validacao_positivos": int(validacao[ALVO].sum()),
            "validacao_aprovacao_nulos": int(
                validacao["tempo_aprovacao_horas"].isna().sum()),
            "teste_ano": 2018,
            "teste_linhas": int(len(teste)),
            "teste_positivos": int(teste[ALVO].sum()),
            "teste_aprovacao_nulos": int(
                teste["tempo_aprovacao_horas"].isna().sum()),
        },
        "features_numericas": FEATURES_NUMERICAS,
        "features_categoricas": FEATURES_CATEGORICAS,
        "resultados_validacao": resultados_validacao,
        "resultados_teste": resultados_teste,
        # Alias temporário (até a Correção C3): o app da Fase 5 lê
        # "resultados" esperando baseline + modelo escolhido.
        "resultados": resultados_teste,
        "matriz_confusao_melhor": {
            "vn": matriz[0][0],
            "fp": matriz[0][1],
            "fn": matriz[1][0],
            "vp": matriz[1][1],
        },
        "faixas_risco": faixas,
        "faixas_risco_origem": "validacao",
        "importancia_permutacao": importancia,
        "importancia_permutacao_origem": "validacao",
    }
    ARQ_METRICAS.write_text(
        json.dumps(metricas, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    gerar_relatorio(resultados_validacao, resultados_teste, melhor_nome,
                    matriz, importancia, faixas, treino, validacao, teste)

    for r in resultados_validacao:
        logger.info(f"[validação] {r['modelo']:>28}: ROC-AUC={r['roc_auc']:.3f} "
                    f"PR-AUC={r['pr_auc']:.3f} recall={r['recall_0.5']:.3f} "
                    f"top10={r['captura_top10']:.1%} "
                    f"top20={r['captura_top20']:.1%}")
    for r in resultados_teste:
        logger.info(f"[teste]     {r['modelo']:>28}: ROC-AUC={r['roc_auc']:.3f} "
                    f"PR-AUC={r['pr_auc']:.3f} recall={r['recall_0.5']:.3f} "
                    f"top10={r['captura_top10']:.1%} "
                    f"top20={r['captura_top20']:.1%}")
    for f in faixas:
        logger.info(f"[faixa] {f['faixa']:>9}: "
                    f"{f['pedidos_validacao']:,} pedidos na validação, "
                    f"taxa real {f['taxa_real_validacao']:.2%}")
    logger.info(f"Melhor modelo: {melhor_nome} -> {ARQ_JOBLIB}")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
