"""
etl.py - Carga dos CSVs da Olist para um banco SQLite.

Le os arquivos CSV brutos da pasta data/, renomeia as colunas para
portugues, cruza os produtos com a tabela de traducao de categorias
e grava tudo no banco data/olist.db seguindo o sql/schema.sql.

Uso:  python src/etl.py
"""

import sqlite3
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "olist.db"
SCHEMA_PATH = BASE_DIR / "sql" / "schema.sql"


def carregar_csv(nome: str) -> pd.DataFrame:
    """Le um CSV da pasta data/ e devolve um DataFrame."""
    caminho = DATA_DIR / nome
    if not caminho.exists():
        raise FileNotFoundError(f"CSV nao encontrado: {caminho}")
    return pd.read_csv(caminho)


def preparar_tabelas() -> dict[str, pd.DataFrame]:
    """Le os CSVs e devolve um dicionario {nome_tabela: DataFrame pronto}."""

    # --- Clientes -------------------------------------------------
    clientes = carregar_csv("olist_customers_dataset.csv").rename(columns={
        "customer_id": "customer_id",
        "customer_unique_id": "customer_unique_id",
        "customer_zip_code_prefix": "cep_prefixo",
        "customer_city": "cidade",
        "customer_state": "estado",
    })

    # --- Vendedores -----------------------------------------------
    vendedores = carregar_csv("olist_sellers_dataset.csv").rename(columns={
        "seller_zip_code_prefix": "cep_prefixo",
        "seller_city": "cidade",
        "seller_state": "estado",
    })

    # --- Produtos (com traducao da categoria) ----------------------
    produtos_bruto = carregar_csv("olist_products_dataset.csv")
    traducao = carregar_csv("product_category_name_translation.csv")
    produtos = produtos_bruto.merge(
        traducao, on="product_category_name", how="left"
    ).rename(columns={
        "product_category_name": "categoria",
        "product_category_name_english": "categoria_en",
        "product_weight_g": "peso_g",
        "product_length_cm": "comprimento_cm",
        "product_height_cm": "altura_cm",
        "product_width_cm": "largura_cm",
        "product_photos_qty": "qtd_fotos",
    })[["product_id", "categoria", "categoria_en", "peso_g",
        "comprimento_cm", "altura_cm", "largura_cm", "qtd_fotos"]]

    # --- Pedidos ----------------------------------------------------
    pedidos = carregar_csv("olist_orders_dataset.csv").rename(columns={
        "order_status": "status",
        "order_purchase_timestamp": "data_compra",
        "order_approved_at": "data_aprovacao",
        "order_delivered_carrier_date": "data_entrega_transportadora",
        "order_delivered_customer_date": "data_entrega_cliente",
        "order_estimated_delivery_date": "data_entrega_estimada",
    })

    # --- Itens do pedido -------------------------------------------
    itens = carregar_csv("olist_order_items_dataset.csv").rename(columns={
        "shipping_limit_date": "data_limite_envio",
        "price": "preco",
        "freight_value": "frete",
    })

    # --- Pagamentos --------------------------------------------------
    pagamentos = carregar_csv("olist_order_payments_dataset.csv").rename(columns={
        "payment_sequential": "sequencial",
        "payment_type": "tipo",
        "payment_installments": "parcelas",
        "payment_value": "valor",
    })

    # --- Avaliacoes (so as colunas usadas na analise) ----------------
    avaliacoes = carregar_csv("olist_order_reviews_dataset.csv").rename(columns={
        "review_score": "nota",
        "review_creation_date": "data_criacao",
        "review_answer_timestamp": "data_resposta",
    })[["review_id", "order_id", "nota", "data_criacao", "data_resposta"]]

    return {
        "clientes": clientes,
        "vendedores": vendedores,
        "produtos": produtos,
        "pedidos": pedidos,
        "itens_pedido": itens,
        "pagamentos": pagamentos,
        "avaliacoes": avaliacoes,
    }


def main() -> None:
    tabelas = preparar_tabelas()

    # Recria o banco do zero a partir do schema versionado em sql/
    if DB_PATH.exists():
        DB_PATH.unlink()
    conexao = sqlite3.connect(DB_PATH)
    conexao.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

    # Ordem importa: dimensoes antes das fatos (chaves estrangeiras)
    ordem = ["clientes", "vendedores", "produtos", "pedidos",
             "itens_pedido", "pagamentos", "avaliacoes"]
    for nome in ordem:
        df = tabelas[nome]
        df.to_sql(nome, conexao, if_exists="append", index=False)
        print(f"Tabela {nome:<14} {len(df):>8,} linhas carregadas")

    conexao.commit()
    conexao.close()
    print(f"\nBanco criado em: {DB_PATH}")


if __name__ == "__main__":
    main()
