"""
db.py - Camada de acesso a dados do projeto.

Centraliza o caminho do banco e a criacao de conexoes. Todos os
modulos (etl, analise, geo, features) devem obter a conexao daqui,
em vez de montar o caminho do SQLite por conta propria.

Motivo: se um dia o projeto migrar de SQLite para DuckDB ou
PostgreSQL, a troca fica localizada neste arquivo (e nas poucas
consultas com funcoes especificas do SQLite, como strftime e
julianday), em vez de espalhada por todos os scripts.

Uso:
    from db import conectar, DB_PATH
    conexao = conectar()                 # leitura e escrita
    conexao = conectar(somente_leitura=True)  # nao altera o banco

Tambem mora aqui a regra unica de deduplicacao de avaliacoes
(``carregar_avaliacoes_unicas``): antes ela vivia copiada em
``gerar_agregados_app.py`` e no notebook de segmentacao, com
desempates diferentes; desde a Correcao C3 ha uma so
implementacao, reutilizada tambem pela futura Fase 8.
"""

import sqlite3
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "olist.db"
SQL_DIR = BASE_DIR / "sql"


def conectar(somente_leitura: bool = False) -> sqlite3.Connection:
    """Abre uma conexao com o banco principal do projeto."""
    if somente_leitura:
        uri = f"{DB_PATH.resolve().as_uri()}?mode=ro"
        return sqlite3.connect(uri, uri=True)
    return sqlite3.connect(DB_PATH)


def caminho_banco() -> Path:
    """Devolve o caminho do arquivo do banco (util em mensagens)."""
    return DB_PATH


def carregar_avaliacoes_unicas(conexao, incluir_comentarios: bool = False):
    """Uma avaliacao por pedido: a mais recente (regra unica).

    A base tem pedidos com mais de uma avaliacao; o projeto usa
    sempre a mais recente. O desempate e deterministico: ordena
    por (``data_criacao``, ``data_resposta``, ``review_id``) com
    nulos primeiro (ordenacao estavel, ``mergesort``) e fica com
    a ULTIMA linha de cada ``order_id``.

    Colunas devolvidas: ``review_id``, ``order_id``, ``nota``,
    ``data_criacao``, ``data_resposta`` — mais ``titulo_comentario``
    e ``mensagem_comentario`` se ``incluir_comentarios`` (o texto
    so e carregado por quem precisa dele, ex.: a Fase 8).
    """
    colunas = ["review_id", "order_id", "nota", "data_criacao",
               "data_resposta"]
    if incluir_comentarios:
        colunas += ["titulo_comentario", "mensagem_comentario"]
    av = pd.read_sql_query(
        f"SELECT {', '.join(colunas)} FROM avaliacoes", conexao)
    av = (av.sort_values(["data_criacao", "data_resposta", "review_id"],
                         na_position="first", kind="mergesort")
            .drop_duplicates("order_id", keep="last"))
    return av
