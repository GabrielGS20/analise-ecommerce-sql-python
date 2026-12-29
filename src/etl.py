"""
etl.py - Carga dos CSVs da Olist para um banco SQLite.

Le os arquivos CSV brutos da pasta data/, renomeia as colunas para
portugues, cruza os produtos com a tabela de traducao de categorias
e grava tudo no banco data/olist.db seguindo o sql/schema.sql.

Uso:  python src/etl.py
"""

import logging
import sqlite3

import pandas as pd

# Caminhos e conexao centralizados em src/db.py (camada de dados)
from db import BASE_DIR, DATA_DIR, DB_PATH

SCHEMA_PATH = BASE_DIR / "sql" / "schema.sql"

logger = logging.getLogger(__name__)


def carregar_csv(nome: str, **kwargs) -> pd.DataFrame:
    """Le um CSV da pasta data/ e devolve um DataFrame."""
    caminho = DATA_DIR / nome
    if not caminho.exists():
        raise FileNotFoundError(f"CSV nao encontrado: {caminho}")
    return pd.read_csv(caminho, **kwargs)


def _normalizar_cep(serie: pd.Series) -> pd.Series:
    """Prefixo de CEP sempre como texto de 5 digitos, com zero a esquerda.

    Sem isso, o pandas le a coluna como numero e o prefixo '09790'
    vira 9790 - e a juncao com a tabela geo_prefixo (Fase 1) falha
    para todos os CEPs iniciados em 0 (ex.: interior de SP).
    Vetorizado (Correcao C1): converte para texto, remove o sufixo
    '.0' de valores lidos como float e trata vazio como ausente.
    """
    texto = serie.astype("string").str.strip()
    texto = texto.str.removesuffix(".0")
    texto = texto.replace("", pd.NA)
    return texto.str.zfill(5)


def _limpar_texto(serie: pd.Series) -> pd.Series:
    """Texto livre limpo: strip nas pontas e string vazia vira NA.

    Usado nas colunas de comentario das avaliacoes (Correcao C1):
    sem isso, comentario em branco ('') contaria como texto
    preenchido nas estatisticas de cobertura da Fase 8.
    """
    texto = serie.astype("string").str.strip()
    return texto.replace("", pd.NA)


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
    clientes["cep_prefixo"] = _normalizar_cep(clientes["cep_prefixo"])

    # --- Vendedores -----------------------------------------------
    vendedores = carregar_csv("olist_sellers_dataset.csv").rename(columns={
        "seller_zip_code_prefix": "cep_prefixo",
        "seller_city": "cidade",
        "seller_state": "estado",
    })
    vendedores["cep_prefixo"] = _normalizar_cep(vendedores["cep_prefixo"])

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

    # --- Avaliacoes (com os comentarios, base da Fase 8) -------------
    # Correcao C1: titulo/mensagem do comentario entram no banco com
    # nomes em portugues (convencao do schema) e higienizados -
    # texto em branco vira NULL, senao a cobertura de comentarios
    # da Fase 8 contaria string vazia como texto preenchido.
    avaliacoes = carregar_csv(
        "olist_order_reviews_dataset.csv",
        dtype={"review_comment_title": str,
               "review_comment_message": str},
    ).rename(columns={
        "review_score": "nota",
        "review_comment_title": "titulo_comentario",
        "review_comment_message": "mensagem_comentario",
        "review_creation_date": "data_criacao",
        "review_answer_timestamp": "data_resposta",
    })
    avaliacoes["titulo_comentario"] = _limpar_texto(
        avaliacoes["titulo_comentario"])
    avaliacoes["mensagem_comentario"] = _limpar_texto(
        avaliacoes["mensagem_comentario"])
    avaliacoes = avaliacoes[[
        "review_id", "order_id", "nota", "titulo_comentario",
        "mensagem_comentario", "data_criacao", "data_resposta"]]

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
        logger.info(f"Tabela {nome:<14} {len(df):>8,} linhas carregadas")

    conexao.commit()

    # Fase 1: geolocalizacao agregada por prefixo de CEP (src/geo.py).
    # Se o CSV bruto nao estiver na pasta, avisa e segue - as tabelas
    # principais ja foram carregadas e o pipeline nao quebra.
    import geo
    if geo.GEO_CSV.exists():
        geo_df = geo.carregar_geo(conexao)
        logger.info(f"Tabela {'geo_prefixo':<14} {len(geo_df):>8,} linhas carregadas")
    else:
        logger.warning("CSV de geolocalizacao nao encontrado; "
                       "tabela geo_prefixo nao criada.")

    conexao.close()
    logger.info(f"Banco criado em: {DB_PATH}")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
