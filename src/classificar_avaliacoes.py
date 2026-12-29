"""Fase 8 — Radar de Insatisfação: temas dos comentários (NLP).

Pergunta da fase: **quando o cliente dá nota baixa SEM ter havido
atraso, do que ele está reclamando?** As fases anteriores explicam
o atraso (Fase 3) e o estrago dele na nota (4,29 no prazo × 2,27
atrasado); faltava ler o TEXTO de quem reclamou. Este script
classifica os comentários de insatisfação (nota <= 3, com texto)
em 6 temas operacionais:

    entrega_atraso · produto_errado_ou_faltando · defeito_qualidade
    atendimento_vendedor · preco_frete · outros_sem_causa

Desenho (o rigor é o produto — ver GUIA_DO_PROJETO.md, seção 15):

- **Conjunto de ouro:** 320 comentários sorteados do universo com
  amostragem estratificada (nota × atrasado) e rotulados À MÃO
  pelo autor do projeto, seguindo um protocolo escrito. É a régua
  de avaliação — nenhum modelo foi treinado nem ajustado nele fora
  da validação cruzada abaixo.
- **Duelo honesto:** 3 candidatos comparados por Macro-F1 em
  validação cruzada estratificada AGRUPADA pelo texto normalizado
  (``StratifiedGroupKFold``, 5 folds): comentários com o mesmo
  texto normalizado nunca ficam em folds diferentes, senão o
  modelo decoraria a string e a métrica inflaria.
    1. ``tfidf_palavras`` — TF-IDF (1–2 gramas) + regressão
       logística balanceada;
    2. ``tfidf_palavras_char`` — o anterior + TF-IDF de caracteres
       (char_wb 3–5), que enxerga erro de digitação e flexão;
    3. ``embeddings_e5_small`` — embeddings pré-treinados
       (``intfloat/multilingual-e5-small``, encoder CONGELADO —
       os vetores são calculados uma vez, fora dos folds, sem
       nenhum ajuste no nosso dado, logo sem vazamento) +
       regressão logística balanceada.
- **Suplemento só-de-treino:** 30 comentários pré-filtrados por
  palavras de preço/frete reforçam a classe rara no treino FINAL
  (o ouro tem só 5 ``preco_frete``). Eles NÃO entram na avaliação.
- **Limiar de confiança:** no universo, previsão com probabilidade
  < 0,30 vira a categoria separada ``incerto`` — nunca é jogada
  em ``outros_sem_causa``, que é um tema de verdade (reclamação
  sem causa identificável), não uma lixeira de dúvidas. O valor
  0,30 saiu da curva cobertura × Macro-F1 medida no OOF (ver
  ``curva_limiares`` nas métricas): é o pico da curva com as 6
  classes presentes entre os confiantes. Em 0,40 a cobertura
  desabava para 47,5% e a classe ``atendimento_vendedor``
  desaparecia do subconjunto confiante.
- **Régua fixa nas métricas com abstenção:** todo Macro-F1
  calculado sobre subconjunto (só confiantes) usa SEMPRE as 6
  classes no denominador — classe ausente do subconjunto entra
  com F1 = 0. A convenção padrão do sklearn (média sobre as
  classes presentes) inflou uma medição inicial desta fase:
  reportou 0,642 em 0,40 quando a régua fixa dá 0,535, porque
  ``atendimento_vendedor`` tinha sumido da média. O artefato
  está documentado no relatório da fase.
- **Privacidade:** o texto cru NÃO sai do ambiente local. O repo
  recebe só ids + rótulos (``rotulos_avaliacoes.csv``, via
  ``src/exportar_rotulos.py``), agregados e 2–3 exemplos por tema
  com PII mascarada (``src/texto.py: mascarar_pii``). As previsões
  completas ficam em ``data/avaliacoes_classificadas.csv``,
  fora do Git (regra ``data/*.csv`` do .gitignore).

Ambiente: o duelo com embeddings exige o ambiente NLP separado
(``requirements-nlp.txt``, venv próprio — ver README, seção da
Fase 8). Sem ele, ``--sem-embeddings`` roda só os TF-IDF, como
diagnóstico (o relatório gerado deixa isso explícito).

Uso:
    ~/venv-nlp/bin/python src/classificar_avaliacoes.py

Saídas:
    data/avaliacoes_classificadas.csv   (local, fora do Git)
    data/processed/voz_tema_nota.csv
    data/processed/voz_tema_atraso.csv
    data/processed/voz_tema_cluster.csv
    data/processed/voz_tema_categoria.csv
    data/processed/voz_exemplos.json
    data/processed/voz_metricas.json
    output/voz_cliente_resultados.md
"""

import argparse
import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (confusion_matrix, f1_score,
                             precision_recall_fscore_support,
                             precision_score, recall_score)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import FeatureUnion, Pipeline

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import carregar_avaliacoes_unicas, conectar  # noqa: E402
from features import SQL_VENDEDOR_PRINCIPAL  # noqa: E402
from texto import (concatenar_comentario, limpar_texto,  # noqa: E402
                   mascarar_pii, normalizar_para_agrupamento)

RAIZ = Path(__file__).resolve().parent.parent
PROCESSED = RAIZ / "data" / "processed"
SAIDA_CLASSIFICADAS = RAIZ / "data" / "avaliacoes_classificadas.csv"
SAIDA_RELATORIO = RAIZ / "output" / "voz_cliente_resultados.md"

TEMAS = [
    "entrega_atraso",
    "produto_errado_ou_faltando",
    "defeito_qualidade",
    "atendimento_vendedor",
    "preco_frete",
    "outros_sem_causa",
]
INCERTO = "incerto"
LIMIAR_CONFIANCA = 0.30
LIMIARES_CURVA = [0.25, 0.30, 0.35, 0.40, 0.45, 0.50]
SEED = 42
N_SPLITS = 5
UNIVERSO_ESPERADO = 12_842
MODELO_EMBEDDINGS = "intfloat/multilingual-e5-small"
MIN_COMENTARIOS_CATEGORIA = 100

logger = logging.getLogger(__name__)

_modelo_e5 = None


# ------------------------------------------------------------------
# Cargas
# ------------------------------------------------------------------
def carregar_base_comentarios(con):
    """Avaliações únicas cruzadas com features_pedido + texto montado.

    Devolve ``(universo, base)``: a base é toda avaliação única de
    pedido entregue; o universo é o recorte da fase (nota <= 3 e
    texto não-vazio) — o mesmo recorte da extração da amostra de
    rotulagem, por isso o tamanho dele é conferido no ``main``.
    """
    feat = pd.read_sql_query(
        "SELECT order_id, atrasado, categoria_principal "
        "FROM features_pedido", con)
    av = carregar_avaliacoes_unicas(con, incluir_comentarios=True)
    base = av.merge(feat, on="order_id", how="inner")
    base["texto"] = [concatenar_comentario(t, m) for t, m in zip(
        base["titulo_comentario"], base["mensagem_comentario"])]
    universo = base[(base["nota"] <= 3) & (base["texto"] != "")].copy()
    return universo.reset_index(drop=True), base


def carregar_rotulos_com_texto(con, caminho_rotulos):
    """Rótulos versionados (ids + tema) + o texto de cada comentário.

    O texto vem do banco, nunca do CSV de rótulos (que não o tem).
    Acrescenta ``texto_limpo`` (entrada dos modelos) e ``grupo``
    (texto normalizado, a chave anti-vazamento do CV agrupado).
    """
    rot = pd.read_csv(caminho_rotulos)
    av = carregar_avaliacoes_unicas(con, incluir_comentarios=True)
    m = rot.merge(
        av[["review_id", "order_id", "titulo_comentario",
            "mensagem_comentario"]],
        on=["review_id", "order_id"], how="left", validate="one_to_one")
    if len(m) != len(rot):
        raise ValueError("Rótulos sem correspondência no banco")
    m["texto"] = [concatenar_comentario(t, msg) for t, msg in zip(
        m["titulo_comentario"], m["mensagem_comentario"])]
    if (m["texto"] == "").any():
        raise ValueError("Rótulo apontando para comentário sem texto")
    m["texto_limpo"] = m["texto"].map(limpar_texto)
    m["grupo"] = m["texto"].map(normalizar_para_agrupamento)
    return m


# ------------------------------------------------------------------
# Candidatos do duelo
# ------------------------------------------------------------------
def _lr() -> LogisticRegression:
    return LogisticRegression(class_weight="balanced", max_iter=1000)


def fabrica_tfidf_palavras() -> Pipeline:
    return Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2),
                                  strip_accents="unicode",
                                  min_df=2, sublinear_tf=True)),
        ("clf", _lr()),
    ])


def fabrica_tfidf_palavras_char() -> Pipeline:
    uniao = FeatureUnion([
        ("palavras", TfidfVectorizer(ngram_range=(1, 2),
                                     strip_accents="unicode",
                                     min_df=2, sublinear_tf=True)),
        ("caracteres", TfidfVectorizer(analyzer="char_wb",
                                       ngram_range=(3, 5),
                                       min_df=2, sublinear_tf=True)),
    ])
    return Pipeline([("tfidf", uniao), ("clf", _lr())])


def fabrica_embeddings() -> LogisticRegression:
    """Só a logística: os embeddings chegam prontos (encoder congelado)."""
    return _lr()


def calcular_embeddings(textos):
    """Embeddings e5-small dos textos (prefixo ``passage:``, normalizados).

    O modelo é carregado uma única vez por processo. O encoder é
    PRÉ-TREINADO e não é ajustado em nenhum dado nosso: calcular os
    vetores de todos os textos de uma vez, antes dos folds, não
    vaza informação de rótulo para a avaliação.
    """
    global _modelo_e5
    from sentence_transformers import SentenceTransformer

    if _modelo_e5 is None:
        logger.info(f"Carregando {MODELO_EMBEDDINGS}...")
        _modelo_e5 = SentenceTransformer(MODELO_EMBEDDINGS)
    return _modelo_e5.encode(
        ["passage: " + t for t in textos],
        normalize_embeddings=True, show_progress_bar=False,
        batch_size=64, convert_to_numpy=True)


# ------------------------------------------------------------------
# Avaliação (o duelo)
# ------------------------------------------------------------------
def checar_sem_vazamento(grupos, idx_treino, idx_teste) -> None:
    """Garante que nenhum texto normalizado aparece dos dois lados."""
    vazou = set(grupos[idx_treino]) & set(grupos[idx_teste])
    if vazou:
        raise AssertionError(
            f"Vazamento entre folds: {len(vazou)} texto(s) "
            f"normalizado(s) em treino e teste ao mesmo tempo")


def _metricas_completas(y_verdadeiro, y_previsto) -> dict:
    por_classe = {}
    f1s = f1_score(y_verdadeiro, y_previsto, labels=TEMAS,
                   average=None, zero_division=0)
    precs = precision_score(y_verdadeiro, y_previsto, labels=TEMAS,
                            average=None, zero_division=0)
    recs = recall_score(y_verdadeiro, y_previsto, labels=TEMAS,
                        average=None, zero_division=0)
    for i, tema in enumerate(TEMAS):
        por_classe[tema] = {
            "f1": float(f1s[i]),
            "precisao": float(precs[i]),
            "recall": float(recs[i]),
            "suporte": int((y_verdadeiro == tema).sum()),
        }
    return {
        "macro_f1_oof": float(f1_score(y_verdadeiro, y_previsto,
                                       average="macro")),
        "weighted_f1_oof": float(f1_score(y_verdadeiro, y_previsto,
                                          average="weighted")),
        "por_classe": por_classe,
        "matriz_confusao": confusion_matrix(
            y_verdadeiro, y_previsto, labels=TEMAS).tolist(),
    }


def avaliar_candidato(fabrica, X, y, grupos) -> tuple[dict, np.ndarray]:
    """Roda o CV agrupado e devolve (métricas, probabilidades OOF).

    ``X`` é a lista/array de textos (TF-IDF) ou a matriz de
    embeddings — a fábrica decide o que fazer com ela. As
    probabilidades OOF saem alinhadas na ordem de ``TEMAS``.
    """
    X = np.asarray(X, dtype=object)
    y = np.asarray(y)
    grupos = np.asarray(grupos)
    cv = StratifiedGroupKFold(n_splits=N_SPLITS, shuffle=True,
                              random_state=SEED)
    proba_oof = np.zeros((len(y), len(TEMAS)))
    f1_folds = []
    for idx_tr, idx_te in cv.split(X, y, grupos):
        checar_sem_vazamento(grupos, idx_tr, idx_te)
        modelo = fabrica()
        modelo.fit(X[idx_tr], y[idx_tr])
        proba = modelo.predict_proba(X[idx_te])
        for j, classe in enumerate(modelo.classes_):
            proba_oof[idx_te, TEMAS.index(classe)] = proba[:, j]
        f1_folds.append(f1_score(
            y[idx_te],
            [TEMAS[i] for i in proba_oof[idx_te].argmax(axis=1)],
            average="macro"))
    y_previsto = np.array([TEMAS[i] for i in proba_oof.argmax(axis=1)])
    metricas = _metricas_completas(y, y_previsto)
    metricas["macro_f1_folds_media"] = float(np.mean(f1_folds))
    metricas["macro_f1_folds_dp"] = float(np.std(f1_folds))
    return metricas, proba_oof


def rotulo_com_limiar(probabilidades, limiar: float = LIMIAR_CONFIANCA):
    """(tema, confiança) da maior probabilidade — ou ``incerto``.

    Abaixo do limiar, o comentário NÃO recebe tema: forçar um
    rótulo de baixa confiança contaminaria todos os cruzamentos.
    """
    i = int(np.argmax(probabilidades))
    confianca = float(probabilidades[i])
    if confianca >= limiar:
        return TEMAS[i], confianca
    return INCERTO, confianca


# ------------------------------------------------------------------
# Métricas com abstenção (régua fixa de 6 classes)
# ------------------------------------------------------------------
def _f1_por_classe_regua_fixa(y_verdadeiro, y_previsto) -> np.ndarray:
    """Vetor de F1 SEMPRE nas 6 posições de ``TEMAS``.

    ``labels=TEMAS`` + ``zero_division=0``: uma classe ausente do
    subconjunto avaliado entra com F1 = 0 na média, em vez de
    sumir do denominador — é a correção do artefato que fez 0,40
    parecer 0,642 (média sobre 5 classes) quando a régua fixa dá
    0,535.
    """
    _, _, f1s, _ = precision_recall_fscore_support(
        y_verdadeiro, y_previsto, labels=TEMAS, zero_division=0)
    return np.asarray(f1s, dtype=float)


def _previstos(probabilidades: np.ndarray) -> np.ndarray:
    return np.array([TEMAS[i] for i in probabilidades.argmax(axis=1)])


def macro_f1_confiantes(y_verdadeiro, probabilidades,
                        limiar: float) -> tuple[float, float]:
    """(Macro-F1, cobertura) só nos comentários acima do limiar.

    O Macro-F1 é o da régua fixa (6 classes, ausente = 0). A
    cobertura é a fração dos comentários que NÃO viraram
    ``incerto`` naquele limiar.
    """
    y = np.asarray(y_verdadeiro)
    mascara = probabilidades.max(axis=1) >= limiar
    if not mascara.any():
        return 0.0, 0.0
    f1s = _f1_por_classe_regua_fixa(y[mascara],
                                    _previstos(probabilidades[mascara]))
    return float(f1s.mean()), float(mascara.mean())


def curva_limiares(y_verdadeiro, proba_oof, proba_universo,
                   limiares=LIMIARES_CURVA) -> list[dict]:
    """Curva cobertura × Macro-F1 que sustenta a escolha do limiar.

    Para cada limiar (e para "sem limiar"): cobertura no OOF,
    Macro-F1 dos confiantes na régua fixa, nº de classes
    presentes entre os confiantes (verdadeiras ou previstas) e
    % de ``incerto`` no universo — este último das probabilidades
    do modelo final, sem retreinar nada.
    """
    y = np.asarray(y_verdadeiro)
    conf_oof = proba_oof.max(axis=1)
    pred_oof = _previstos(proba_oof)
    conf_univ = proba_universo.max(axis=1)

    def _linha(limiar, mascara):
        if mascara is None:  # sem limiar: todos entram
            f1s = _f1_por_classe_regua_fixa(y, pred_oof)
            return {"limiar": None, "cobertura_oof": 1.0,
                    "macro_f1_confiantes": float(f1s.mean()),
                    "classes_presentes": int(
                        len(set(y) | set(pred_oof))),
                    "pct_incerto_universo": 0.0}
        f1s = _f1_por_classe_regua_fixa(y[mascara], pred_oof[mascara])
        return {"limiar": float(limiar),
                "cobertura_oof": float(mascara.mean()),
                "macro_f1_confiantes": float(f1s.mean()),
                "classes_presentes": int(
                    len(set(y[mascara]) | set(pred_oof[mascara]))),
                "pct_incerto_universo": float(
                    (conf_univ < limiar).mean())}

    linhas = [_linha(None, None)]
    for limiar in limiares:
        linhas.append(_linha(limiar, conf_oof >= limiar))
    return linhas


def metricas_seletivas_por_classe(y_verdadeiro, probabilidades,
                                  limiar: float) -> dict:
    """Desempenho por classe COM abstenção, no limiar escolhido.

    - ``cobertura_classe``: % dos exemplos de ouro da classe que
      ficaram confiantes (o resto virou ``incerto``);
    - ``precisao_seletiva``: entre os previstos naquela classe E
      confiantes, % corretos — responde "quando o radar diz X,
      com que frequência acerta?";
    - ``f1_condicional``: F1 da classe restrito ao subconjunto
      confiante (régua da classe dentro do subconjunto).
    """
    y = np.asarray(y_verdadeiro)
    mascara = probabilidades.max(axis=1) >= limiar
    y_sub = y[mascara]
    pred_sub = _previstos(probabilidades[mascara])
    precs, recs, f1s, _ = precision_recall_fscore_support(
        y_sub, pred_sub, labels=TEMAS, zero_division=0)
    saida = {}
    for i, tema in enumerate(TEMAS):
        da_classe = y == tema
        n = int(da_classe.sum())
        saida[tema] = {
            "suporte": n,
            "cobertura_classe": float(
                (mascara & da_classe).sum() / n) if n else 0.0,
            "precisao_seletiva": float(precs[i]),
            "recall_condicional": float(recs[i]),
            "f1_condicional": float(f1s[i]),
        }
    return saida


# ------------------------------------------------------------------
# Agregados da aba "Voz do cliente"
# ------------------------------------------------------------------
def _cruzamento(df: pd.DataFrame, coluna: str,
                grade: list | None = None) -> pd.DataFrame:
    """Contagem tema × coluna (+ participação no total de confiantes)."""
    g = (df.groupby(["tema_final", coluna]).size()
         .rename("comentarios").reset_index()
         .rename(columns={"tema_final": "tema"}))
    if grade is not None:
        g = (g.set_index(["tema", coluna])
             .reindex(pd.MultiIndex.from_product(
                 [TEMAS, grade], names=["tema", coluna]), fill_value=0)
             .reset_index())
    g["participacao"] = g["comentarios"] / len(df)
    return g.sort_values(["tema", coluna]).reset_index(drop=True)


def gerar_agregados(con, universo_classificado: pd.DataFrame) -> dict:
    """Grava os CSVs/JSONs da aba e devolve as métricas da fase."""
    PROCESSED.mkdir(parents=True, exist_ok=True)
    conf = universo_classificado[
        universo_classificado["tema_final"] != INCERTO].copy()

    nota = _cruzamento(conf, "nota", grade=[1, 2, 3])
    nota.to_csv(PROCESSED / "voz_tema_nota.csv", index=False)

    atraso = _cruzamento(conf, "atrasado", grade=[0, 1])
    atraso.to_csv(PROCESSED / "voz_tema_atraso.csv", index=False)

    # Tema × cluster do vendedor principal (só vendedores
    # segmentados na Fase 4 — os 627 com >= 30 pedidos entregues).
    vend = pd.read_sql_query(SQL_VENDEDOR_PRINCIPAL, con)
    seg = pd.read_csv(PROCESSED / "vendedores_segmentados.csv")
    conf_cluster = conf.merge(vend[["order_id", "seller_id"]],
                              on="order_id", how="left")
    conf_cluster = conf_cluster.merge(
        seg[["seller_id", "nome_cluster"]], on="seller_id", how="inner")
    cluster = _cruzamento(conf_cluster, "nome_cluster")
    cluster.to_csv(PROCESSED / "voz_tema_cluster.csv", index=False)

    # Tema × categoria principal (só categorias com volume mínimo,
    # para a tabela não virar ruído de cauda longa).
    totais_cat = conf["categoria_principal"].value_counts()
    cats = sorted(totais_cat[totais_cat >= MIN_COMENTARIOS_CATEGORIA]
                  .index)
    categoria = _cruzamento(
        conf[conf["categoria_principal"].isin(cats)],
        "categoria_principal")
    categoria.to_csv(PROCESSED / "voz_tema_categoria.csv", index=False)

    exemplos = selecionar_exemplos(universo_classificado)
    (PROCESSED / "voz_exemplos.json").write_text(
        json.dumps(exemplos, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return {
        "confiantes": conf,
        "comentarios_com_cluster": int(len(conf_cluster)),
        "categorias_incluidas": cats,
    }


def selecionar_exemplos(classificados: pd.DataFrame, n: int = 3,
                        min_chars: int = 35,
                        max_chars: int = 260) -> dict:
    """2–3 exemplos por tema: maior confiança, texto já MASCARADO.

    O comprimento é medido DEPOIS da máscara (é o texto que vai ser
    exibido que precisa caber na faixa legível de 35–260 caracteres).
    """
    conf = classificados[classificados["tema_final"] != INCERTO]
    saida: dict[str, list[dict]] = {}
    for tema in TEMAS:
        cand = conf[conf["tema_final"] == tema].copy()
        cand["texto_exibicao"] = cand["texto"].map(mascarar_pii)
        cand = cand[cand["texto_exibicao"].str.len()
                    .between(min_chars, max_chars)]
        cand = cand.sort_values("confianca", ascending=False).head(n)
        saida[tema] = [
            {"texto": t, "confianca": round(float(c), 4),
             "nota": int(nt)}
            for t, c, nt in zip(cand["texto_exibicao"],
                                cand["confianca"], cand["nota"])]
    return saida


# ------------------------------------------------------------------
# Relatório em texto
# ------------------------------------------------------------------
def gerar_relatorio(metricas: dict, caminho: Path) -> None:
    m = metricas
    linhas = [
        "# Fase 8 — Radar de Insatisfação: resultados",
        "",
        "Gerado por `src/classificar_avaliacoes.py`. Comentários de "
        "insatisfação (nota <= 3, com texto) classificados em 6 "
        "temas por um modelo escolhido em duelo com conjunto de "
        "ouro rotulado à mão pelo autor (320 comentários).",
        "",
        "## O duelo (Macro-F1, CV agrupada 5-fold no conjunto de ouro)",
        "",
        "| Candidato | Macro-F1 (OOF) | Macro-F1 (folds, média ± dp) "
        "| F1 ponderado (OOF) |",
        "|---|---|---|---|",
    ]
    for nome, d in m["duelo"].items():
        marca = " ← **vencedor**" if nome == m["vencedor"] else ""
        linhas.append(
            f"| {nome}{marca} | {d['macro_f1_oof']:.3f} | "
            f"{d['macro_f1_folds_media']:.3f} ± "
            f"{d['macro_f1_folds_dp']:.3f} | "
            f"{d['weighted_f1_oof']:.3f} |")
    linhas += [
        "",
        f"## F1 por classe do vencedor (`{m['vencedor']}`, OOF no ouro)",
        "",
        "| Tema | F1 | Precisão | Recall | Suporte (ouro) |",
        "|---|---|---|---|---|",
    ]
    for tema, d in m["duelo"][m["vencedor"]]["por_classe"].items():
        linhas.append(
            f"| {tema} | {d['f1']:.3f} | {d['precisao']:.3f} | "
            f"{d['recall']:.3f} | {d['suporte']} |")
    if "curva_limiares" in m:
        linhas += [
            "",
            "## Limiar de confiança: a curva que decidiu",
            "",
            "Macro-F1 dos confiantes SEMPRE na régua fixa das 6 "
            "classes (classe ausente do subconjunto entra com "
            "F1 = 0). A primeira versão deste cálculo usou a "
            "convenção padrão do sklearn — média sobre as classes "
            "PRESENTES no subconjunto — e reportou **0,642** para "
            "o limiar 0,40. Era um artefato: em 0,40, "
            "`atendimento_vendedor` some por completo dos "
            "confiantes (0 dos 16 comentários de ouro da classe "
            "atingem 0,40), então o 0,642 era média sobre 5 "
            "classes; na régua fixa, 0,40 vale **0,535**. A "
            "correção está no código (`_f1_por_classe_regua_fixa`) "
            "e travada por teste unitário.",
            "",
            "| Limiar | Cobertura (OOF) | Macro-F1 confiantes "
            "(6 classes) | Classes presentes | Incerto no "
            "universo |",
            "|---|---|---|---|---|",
        ]
        for ponto in m["curva_limiares"]:
            rotulo = ("sem limiar" if ponto["limiar"] is None
                      else f"{ponto['limiar']:.2f}")
            marca = (" ← **escolhido**"
                     if ponto["limiar"] is not None
                     and abs(ponto["limiar"]
                             - m["limiar_confianca"]) < 1e-9 else "")
            linhas.append(
                f"| {rotulo}{marca} | "
                f"{ponto['cobertura_oof']:.1%} | "
                f"{ponto['macro_f1_confiantes']:.3f} | "
                f"{ponto['classes_presentes']} | "
                f"{ponto['pct_incerto_universo']:.1%} |")
        linhas += [
            "",
            f"O limiar escolhido é **{m['limiar_confianca']:.2f}**: "
            "pico da curva (maior Macro-F1 dos confiantes) com as "
            "6 classes presentes e cobertura de "
            f"{m['oof_confiantes_vencedor']['cobertura']:.1%} no "
            "ouro. Limiar maior não é \"mais rigor\": em 0,40 o "
            "radar apaga uma classe inteira e o desempenho real "
            "PIORA na régua honesta.",
        ]
    if "metricas_seletivas" in m:
        sel = m["metricas_seletivas"]
        linhas += [
            "",
            f"## Métricas seletivas por classe (limiar "
            f"{sel['limiar']:.2f}, OOF no ouro)",
            "",
            "Com abstenção, o desempenho por classe se lê em três "
            "números: quanto da classe o radar aceita opinar "
            "(cobertura), quando opina naquela classe, quanto "
            "acerta (precisão seletiva) e o F1 dentro do "
            "subconjunto confiante.",
            "",
            "| Tema | Suporte (ouro) | Cobertura da classe | "
            "Precisão seletiva | F1 condicional |",
            "|---|---|---|---|---|",
        ]
        for tema in TEMAS:
            d = sel["por_classe"][tema]
            linhas.append(
                f"| {tema} | {d['suporte']} | "
                f"{d['cobertura_classe']:.1%} | "
                f"{d['precisao_seletiva']:.3f} | "
                f"{d['f1_condicional']:.3f} |")
    dist = m["classificacao_universo"]["distribuicao_temas"]
    linhas += [
        "",
        "## O universo classificado",
        "",
        f"- Comentários classificados: "
        f"{m['universo']['comentarios_classificados']} "
        f"(cobertura de texto entre as avaliações únicas com "
        f"nota <= 3: {m['universo']['cobertura_texto_nota_ate_3']:.1%})",
        f"- Com tema (confiança >= {m['limiar_confianca']:.2f}): "
        f"{m['classificacao_universo']['confiantes']} · "
        f"incertos: {m['classificacao_universo']['incertos']} "
        f"({m['classificacao_universo']['pct_incertos']:.1%})",
        "",
        "| Tema | Comentários | Participação |",
        "|---|---|---|",
    ]
    for tema, d in dist.items():
        linhas.append(
            f"| {tema} | {d['comentarios']} | "
            f"{d['participacao']:.1%} |")
    linhas += [
        "",
        "## Limitações (leia antes de citar qualquer número)",
        "",
        "- **Viés de seleção:** só entra comentário de quem ESCREVEU "
        "texto (a cobertura acima) e deu nota <= 3. Quem avalia sem "
        "comentar pode reclamar de outras coisas.",
        "- **Duas classes são sinais direcionais, não medidas "
        "firmes:** " + m.get("aviso_fragilidade", (
            f"`preco_frete` tem só "
            f"{m['suporte_ouro_por_tema']['preco_frete']} exemplos "
            "no conjunto de ouro e `atendimento_vendedor` tem F1 "
            "baixo e pouco volume.")),
        "- **Consistência do rotulador (Kappa):** a re-rotulagem "
        "cega de 30 comentários está prevista para 2–3 dias após a "
        "rotulagem original; até lá, a concordância intra-rotulador "
        "ainda não foi medida.",
        "- Os temas são do MODELO vencedor aplicado ao universo; "
        "nos cruzamentos entram só os comentários com tema "
        "(incertos fora).",
        "",
    ]
    caminho.write_text("\n".join(linhas), encoding="utf-8")


# ------------------------------------------------------------------
# Pipeline principal
# ------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sem-embeddings", action="store_true",
        help="Diagnóstico: roda só os candidatos TF-IDF (sem o "
             "ambiente NLP). NÃO é o duelo completo da fase.")
    parser.add_argument("--limiar", type=float,
                        default=LIMIAR_CONFIANCA,
                        help="Limiar de confiança p/ tema (padrão 0,30)")
    args = parser.parse_args()

    with conectar(somente_leitura=True) as con:
        universo, base = carregar_base_comentarios(con)
        if len(universo) != UNIVERSO_ESPERADO:
            raise SystemExit(
                f"Universo inesperado: {len(universo)} comentários "
                f"(esperado {UNIVERSO_ESPERADO}). A base mudou desde "
                "a extração da amostra — pare e investigue antes "
                "de classificar.")
        rotulos = carregar_rotulos_com_texto(
            con, PROCESSED / "rotulos_avaliacoes.csv")
        if not set(rotulos["review_id"]) <= set(universo["review_id"]):
            raise SystemExit(
                "Há rótulos fora do universo — amostra inconsistente")
        universo["texto_limpo"] = universo["texto"].map(limpar_texto)

        ouro = rotulos[rotulos["conjunto"] == "ouro"].reset_index(drop=True)
        suplemento = rotulos[rotulos["conjunto"] == "suplemento"] \
            .reset_index(drop=True)
        logger.info(f"Ouro: {len(ouro)} | suplemento: {len(suplemento)} "
                    f"| universo: {len(universo)}")

        # ---------------- O duelo (só no ouro) ----------------
        candidatos: dict[str, tuple] = {
            "tfidf_palavras": (fabrica_tfidf_palavras,
                               ouro["texto_limpo"]),
            "tfidf_palavras_char": (fabrica_tfidf_palavras_char,
                                    ouro["texto_limpo"]),
        }
        emb_ouro = None
        if not args.sem_embeddings:
            emb_ouro = calcular_embeddings(list(ouro["texto_limpo"]))
            candidatos["embeddings_e5_small"] = (fabrica_embeddings,
                                                 emb_ouro)

        duelo: dict[str, dict] = {}
        probas_oof: dict[str, np.ndarray] = {}
        for nome, (fabrica, X) in candidatos.items():
            duelo[nome], probas_oof[nome] = avaliar_candidato(
                fabrica, X, ouro["tema"], ouro["grupo"])
            logger.info(
                f"[duelo] {nome}: Macro-F1 OOF = "
                f"{duelo[nome]['macro_f1_oof']:.3f} "
                f"(folds {duelo[nome]['macro_f1_folds_media']:.3f} "
                f"± {duelo[nome]['macro_f1_folds_dp']:.3f})")

        vencedor = max(duelo, key=lambda n: (
            duelo[n]["macro_f1_oof"], duelo[n]["weighted_f1_oof"]))
        logger.info(f"Vencedor do duelo: {vencedor}")

        # Macro-F1 do vencedor só nos OOF confiantes — régua FIXA
        # de 6 classes (classe ausente do subconjunto = F1 0).
        # A convenção padrão do sklearn inflou esta medição para
        # 0,642 em 0,40 (média sobre 5 classes); ver o relatório.
        proba_v = probas_oof[vencedor]
        macro_conf, cobertura_conf = macro_f1_confiantes(
            ouro["tema"], proba_v, args.limiar)
        seletivas = metricas_seletivas_por_classe(
            ouro["tema"], proba_v, args.limiar)

        # ---------------- Treino final (ouro + suplemento) ----------------
        treino = pd.concat([ouro, suplemento], ignore_index=True)
        if vencedor == "embeddings_e5_small":
            emb_sup = calcular_embeddings(list(suplemento["texto_limpo"]))
            X_treino = np.vstack([emb_ouro, emb_sup])
            modelo_final = fabrica_embeddings().fit(
                X_treino, treino["tema"])
        else:
            fabrica = candidatos[vencedor][0]
            modelo_final = fabrica().fit(treino["texto_limpo"],
                                         treino["tema"])

        # ---------------- Classificação do universo ----------------
        if vencedor == "embeddings_e5_small":
            X_univ = calcular_embeddings(list(universo["texto_limpo"]))
            proba_univ = modelo_final.predict_proba(X_univ)
        else:
            proba_univ = modelo_final.predict_proba(
                universo["texto_limpo"])
        classes_final = list(modelo_final.classes_)
        proba_alinhada = np.zeros((len(universo), len(TEMAS)))
        for j, classe in enumerate(classes_final):
            proba_alinhada[:, TEMAS.index(classe)] = proba_univ[:, j]

        rotulos_finais = [rotulo_com_limiar(p, args.limiar)
                          for p in proba_alinhada]
        universo["tema_final"] = [r[0] for r in rotulos_finais]
        universo["confianca"] = [r[1] for r in rotulos_finais]

        # Curva de limiares: OOF do vencedor × probabilidades do
        # modelo final no universo (sem retreinar nada).
        curva = curva_limiares(ouro["tema"], proba_v, proba_alinhada)

        SAIDA_CLASSIFICADAS.parent.mkdir(parents=True, exist_ok=True)
        universo[["review_id", "order_id", "tema_final", "confianca"]] \
            .rename(columns={"tema_final": "tema"}) \
            .to_csv(SAIDA_CLASSIFICADAS, index=False)

        agregados = gerar_agregados(con, universo)

    # ---------------- Métricas e checagens de risco ----------------
    dist = (universo["tema_final"].value_counts()
            .reindex(TEMAS + [INCERTO], fill_value=0))
    n_total = len(universo)
    pct_incertos = float(dist[INCERTO] / n_total)
    pct_preco = float(dist["preco_frete"] / n_total)
    if pct_preco > 0.10:
        logger.warning(
            f"RISCO: preco_frete com {pct_preco:.1%} do universo "
            "(> 10%) — possível super-disparo do suplemento; "
            "reportar, não ajustar por conta própria")
    if not 0.05 <= pct_incertos <= 0.35:
        logger.warning(
            f"RISCO: incertos em {pct_incertos:.1%} do universo "
            "(fora da faixa saudável de 5–35%); reportar")

    suporte_ouro = (ouro["tema"].value_counts()
                    .reindex(TEMAS, fill_value=0).astype(int))
    f1_vencedor = duelo[vencedor]["por_classe"]
    aviso_fragilidade = (
        f"preco_frete tem só {int(suporte_ouro['preco_frete'])} "
        f"exemplos no conjunto de ouro (F1 OOF "
        f"{f1_vencedor['preco_frete']['f1']:.3f}) e "
        f"atendimento_vendedor tem F1 OOF "
        f"{f1_vencedor['atendimento_vendedor']['f1']:.3f} com "
        f"suporte de {int(suporte_ouro['atendimento_vendedor'])} "
        "(fronteira difusa, baixo volume). Os cruzamentos dessas "
        "duas classes são sinais DIRECIONAIS — indicativos, não "
        "medidos com precisão. O suplemento só-de-treino elevou "
        "o treino final de preco_frete, mas a régua de avaliação "
        "continua fina nas duas classes.")

    nota_ate3 = base[base["nota"] <= 3]
    metricas = {
        "fase": 8,
        "universo": {
            "comentarios_classificados": int(n_total),
            "avaliacoes_unicas_pedidos_entregues": int(len(base)),
            "comentarios_nota_ate_3": int(len(nota_ate3)),
            "comentarios_nota_ate_3_com_texto": int(n_total),
            "cobertura_texto_nota_ate_3":
                float(n_total / len(nota_ate3)),
        },
        "limiar_confianca": float(args.limiar),
        "modelo_embeddings": MODELO_EMBEDDINGS,
        "duelo_completo": not args.sem_embeddings,
        "duelo": duelo,
        "vencedor": vencedor,
        "oof_confiantes_vencedor": {
            "macro_f1": macro_conf,
            "cobertura": cobertura_conf,
            "regua": "fixa — 6 classes sempre no denominador "
                     "(ausente no subconjunto = F1 0)",
        },
        "curva_limiares": curva,
        "metricas_seletivas": {
            "limiar": float(args.limiar),
            "por_classe": seletivas,
        },
        "aviso_fragilidade": aviso_fragilidade,
        "classificacao_universo": {
            "confiantes": int(n_total - dist[INCERTO]),
            "incertos": int(dist[INCERTO]),
            "pct_incertos": pct_incertos,
            "distribuicao_temas": {
                tema: {"comentarios": int(dist[tema]),
                       "participacao": float(dist[tema] / n_total)}
                for tema in TEMAS + [INCERTO]},
        },
        "suporte_ouro_por_tema":
            ouro["tema"].value_counts().reindex(TEMAS, fill_value=0)
            .astype(int).to_dict(),
        "suporte_treino_final_por_tema":
            treino["tema"].value_counts().reindex(TEMAS, fill_value=0)
            .astype(int).to_dict(),
        "cruzamentos": {
            "comentarios_com_cluster":
                agregados["comentarios_com_cluster"],
            "categorias_incluidas": agregados["categorias_incluidas"],
            "min_comentarios_categoria": MIN_COMENTARIOS_CATEGORIA,
        },
        "kappa_status": "pendente — re-rotulagem cega de 30 "
                        "comentários prevista para 2–3 dias após a "
                        "rotulagem original",
    }
    (PROCESSED / "voz_metricas.json").write_text(
        json.dumps(metricas, ensure_ascii=False, indent=2),
        encoding="utf-8")
    gerar_relatorio(metricas, SAIDA_RELATORIO)
    logger.info(
        f"Universo classificado: {n_total} comentários | "
        f"incertos {pct_incertos:.1%} | preco_frete {pct_preco:.1%} | "
        f"Macro-F1 OOF do vencedor {duelo[vencedor]['macro_f1_oof']:.3f} "
        f"(confiantes: {macro_conf:.3f})")
    logger.info("Agregados e relatório gerados (data/processed/ + "
                "output/voz_cliente_resultados.md)")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
