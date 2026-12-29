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
"""

import sqlite3
from pathlib import Path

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
