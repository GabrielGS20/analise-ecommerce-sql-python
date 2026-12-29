"""Fase 8 — Consolida os rótulos manuais do Radar de Insatisfação.

O Gabriel rotulou os comentários em planilhas LOCAIS (o texto cru
dos comentários NUNCA é versionado — privacidade e tamanho). Este
script lê esses dois arquivos locais, valida e grava no repo só o
essencial:

    data/processed/rotulos_avaliacoes.csv
    colunas: review_id, order_id, tema, conjunto   (350 linhas)

- ``ouro`` (320): amostra estratificada do universo (nota <= 3,
  com texto), rotulada pelo autor — é o conjunto de AVALIAÇÃO
  (validação cruzada agrupada) e a maior parte do treino final.
- ``suplemento`` (30): comentários pré-filtrados por palavras de
  preço/frete para reforçar a classe rara ``preco_frete`` (só 5
  exemplos no ouro). Uso SOMENTE no treino final — avaliar com ele
  viciaria a régua, porque a seleção dele não foi aleatória.

Validações (falha alta e clara, sem gravar nada):
- todo ``tema`` pertence às 6 classes canônicas;
- nenhum ``review_id`` repetido (dentro de um arquivo ou entre os
  dois);
- nenhum ``order_id`` aparece nos dois conjuntos (o suplemento não
  pode contaminar a avaliação do ouro).

Uso:
    python src/exportar_rotulos.py \
        --ouro CAMINHO/rotulos_ouro_fase8.csv \
        --suplemento CAMINHO/rotulos_extras_treino_fase8.csv

Sem argumentos, usa os caminhos locais padrão da máquina do autor
(pasta de trabalho da Fase 8, fora do repositório).
"""

import argparse
import logging
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
SAIDA_PADRAO = RAIZ / "data" / "processed" / "rotulos_avaliacoes.csv"
PASTA_LOCAL = (Path.home() / "workspace" / "goals"
               / "evolu-o-do-projeto-olist-para-ci-ncia-de-dados"
               / "hidden_files")
OURO_PADRAO = PASTA_LOCAL / "rotulos_ouro_fase8.csv"
SUPLEMENTO_PADRAO = PASTA_LOCAL / "rotulos_extras_treino_fase8.csv"

CLASSES_CANONICAS = [
    "entrega_atraso",
    "produto_errado_ou_faltando",
    "defeito_qualidade",
    "atendimento_vendedor",
    "preco_frete",
    "outros_sem_causa",
]

logger = logging.getLogger(__name__)


def carregar_rotulos_locais(caminho, conjunto: str) -> pd.DataFrame:
    """Lê um arquivo local de rótulos e devolve só id/tema/conjunto."""
    df = pd.read_csv(caminho)
    faltando = {"review_id", "order_id", "tema"} - set(df.columns)
    if faltando:
        raise ValueError(
            f"{caminho}: colunas faltando: {sorted(faltando)}")
    invalidos = sorted(set(df["tema"]) - set(CLASSES_CANONICAS))
    if invalidos:
        raise ValueError(
            f"{caminho}: temas fora das classes canônicas: {invalidos}")
    if df["review_id"].duplicated().any():
        raise ValueError(f"{caminho}: review_id repetido")
    saida = df[["review_id", "order_id", "tema"]].copy()
    saida["conjunto"] = conjunto
    return saida


def consolidar(ouro: pd.DataFrame,
               suplemento: pd.DataFrame) -> pd.DataFrame:
    """Junta ouro + suplemento validando as fronteiras dos conjuntos."""
    reviews = set(ouro["review_id"]) & set(suplemento["review_id"])
    if reviews:
        raise ValueError(
            f"review_id nos dois conjuntos: {sorted(reviews)[:5]}")
    pedidos = set(ouro["order_id"]) & set(suplemento["order_id"])
    if pedidos:
        raise ValueError(
            "order_id do suplemento também está no ouro "
            f"(contaminaria a avaliação): {sorted(pedidos)[:5]}")
    tudo = pd.concat([ouro, suplemento], ignore_index=True)
    ordem = {"ouro": 0, "suplemento": 1}
    tudo["_ordem"] = tudo["conjunto"].map(ordem)
    tudo = (tudo.sort_values(["_ordem", "tema", "review_id"])
            .drop(columns="_ordem")
            .reset_index(drop=True))
    return tudo[["review_id", "order_id", "tema", "conjunto"]]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ouro", default=str(OURO_PADRAO))
    parser.add_argument("--suplemento", default=str(SUPLEMENTO_PADRAO))
    parser.add_argument("--saida", default=str(SAIDA_PADRAO))
    args = parser.parse_args()

    ouro = carregar_rotulos_locais(args.ouro, "ouro")
    suplemento = carregar_rotulos_locais(args.suplemento, "suplemento")
    tudo = consolidar(ouro, suplemento)

    saida = Path(args.saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    tudo.to_csv(saida, index=False)
    logger.info(f"Rótulos gravados em {saida}: {len(tudo)} linhas "
                f"({len(ouro)} ouro + {len(suplemento)} suplemento), "
                "sem nenhuma coluna de texto")
    for tema, n in tudo["tema"].value_counts().items():
        logger.info(f"  {tema}: {n}")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
