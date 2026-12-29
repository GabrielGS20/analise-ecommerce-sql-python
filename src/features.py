"""
features.py - Gera a tabela features_pedido (base dos modelos da Fase 3).

Uma linha por pedido ENTREGUE, com a coluna-alvo `atrasado` e as
features que um modelo pode usar para prever o atraso ANTES de ele
acontecer.

Pedido entregue, aqui, = pedido com data_entrega_cliente preenchida
(96.476 pedidos; ver nota de divergencia no fim deste docstring).

REGRA ANTI-VAZAMENTO (inegociavel)
----------------------------------
So entram features conhecidas no momento da compra/aprovacao:
valor, frete, itens, peso, distancia, prazo PROMETIDO, estado,
categoria, pagamento. A data_entrega_cliente e usada APENAS para
construir o alvo (atrasado = DIA da entrega real depois do DIA da
estimada - regua por data, Correcao C1; antes a comparacao era por
timestamp e contava como atraso quem recebeu no dia prometido,
mas depois do horario estimado).
PROIBIDO como feature: data_entrega_cliente, duracao real da
entrega, nota/avaliacao e data_resposta - tudo isso so existe
depois do fato e faria o modelo "colar" da resposta (leakage).
A tabela `avaliacoes` nem e lida por este script.

REGRAS DE AGREGACAO (pedido -> 1 linha)
---------------------------------------
- Pedido pode ter varios itens e varios vendedores (9.803 pedidos
  tem >1 item; 1.278 tem >1 vendedor).
- distancia_km_media / distancia_km_max: distancia haversine de
  cada vendedor DISTINTO do pedido ate o cliente; a media e a
  media simples entre os vendedores distintos (peso igual por
  vendedor) e o max e a maior delas.
- vendedor principal: o de maior soma de preco de itens no pedido
  (desempate: menor seller_id). Dele sai o `mesmo_estado`.
- categoria principal: a de maior soma de preco de itens no
  pedido (desempate: ordem alfabetica); item sem categoria conta
  como 'sem_categoria'.
- pagamento principal: o REGISTRO de pagamento de maior valor do
  pedido (desempate: menor sequencial). Dele saem tipo e parcelas.

TRATAMENTO DE NULOS (nenhuma feature fica nula sem regra)
---------------------------------------------------------
- distancia (media/max) e mesmo_estado: NULL quando o CEP do
  cliente ou de algum vendedor nao esta na geo_prefixo (~1% dos
  prefixos) ou quando o pedido nao tem vendedor com geo. Atencao:
  bancos gerados pelo ETL antigo guardam cep_prefixo SEM o zero a
  esquerda ('9790' em vez de '09790', porque o pandas leu a coluna
  como numero); a juncao com a geo normaliza os dois lados para
  5 digitos com printf('%05d', ...). Sem isso, metade dos pedidos
  ficava sem distancia. Nulo aqui
  e INFORMACAO (distancia desconhecida), nao erro; a Fase 3 decide
  a imputacao. Contagem registrada na validacao.
- tempo_aprovacao_horas: 14 pedidos entregues nao tem
  data_aprovacao -> o NaN e MANTIDO na tabela (Correcao C1);
  a imputacao acontece dentro do Pipeline do modelo, ajustada
  apenas no treino.
- peso/dimensoes de produto faltantes (2 produtos): usa a mediana
  dos produtos no calculo de peso_total_g e volume_total_cm3.
- pedido sem pagamento (1 caso): pagamento_principal =
  'sem_pagamento' e num_parcelas = 0.

NOTA DE DIVERGENCIA (96.476 x 96.478)
-------------------------------------
O dashboard/README contam pedidos por status = 'delivered'
(96.478). Mas 8 pedidos 'delivered' nao tem data_entrega_cliente
(alvo indefinido) e 6 pedidos 'canceled' tem data de entrega.
Definicao adotada (tem data de entrega real): 96.478 - 8 + 6 =
96.476 linhas, com 6.535 atrasados (6,77%) pela regua por data da
Correcao C1. Pela regua antiga (timestamp) eram 7.827 (8,11%):
1.292 pedidos entregues NO DIA prometido contavam como atraso
so por causa do horario.

NOTA DE IMPLEMENTACAO
---------------------
As agregacoes rodam como consultas SQL separadas e sao juntadas
(merge) em pandas. Uma unica mega-consulta com todas as CTEs de
window function aninhadas ficou inviavel no SQLite (o otimizador
reavaliava as CTEs dentro do JOIN principal); separadas, cada
consulta roda em menos de 1 segundo.

Saidas: tabela features_pedido no banco + data/processed/
features_pedido.csv (CSV por ser universal e nao exigir
dependencia nova - pyarrow/parquet seria alternativa futura).

Uso:  python src/features.py   (rode src/etl.py antes)
"""

import logging

import numpy as np
import pandas as pd

from db import DATA_DIR, conectar
import geo as geo_mod

PROCESSADO_DIR = DATA_DIR / "processed"
SAIDA_CSV = PROCESSADO_DIR / "features_pedido.csv"

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Consultas SQL (uma agregacao por vez; merges em pandas)
# ------------------------------------------------------------------

# Base: 1 linha por pedido entregue, com agregados dos itens
SQL_BASE = """
SELECT
    p.order_id,
    CASE WHEN date(p.data_entrega_cliente) > date(p.data_entrega_estimada)
         THEN 1 ELSE 0 END                                   AS atrasado,
    ROUND(SUM(i.preco), 2)                                   AS valor_total,
    ROUND(SUM(i.frete), 2)                                   AS frete_total,
    COUNT(*)                                                 AS qtd_itens,
    COUNT(DISTINCT i.seller_id)                              AS qtd_vendedores,
    SUM(COALESCE(pr.peso_g, 0))                              AS peso_total_g_bruto,
    SUM(CASE WHEN pr.peso_g IS NULL THEN 1 ELSE 0 END)       AS qtd_itens_sem_peso,
    SUM(COALESCE(pr.comprimento_cm, 0) * COALESCE(pr.altura_cm, 0)
        * COALESCE(pr.largura_cm, 0))                        AS volume_bruto,
    SUM(CASE WHEN pr.comprimento_cm IS NULL OR pr.altura_cm IS NULL
              OR pr.largura_cm IS NULL THEN 1 ELSE 0 END)    AS qtd_sem_dimensao,
    c.estado                                                 AS estado_cliente,
    CAST(strftime('%Y', p.data_compra) AS INTEGER)           AS ano_compra,
    CAST(strftime('%m', p.data_compra) AS INTEGER)           AS mes_compra,
    (CAST(strftime('%w', p.data_compra) AS INTEGER) + 6) % 7 AS dia_semana_compra,
    ROUND(julianday(p.data_entrega_estimada)
          - julianday(p.data_compra), 2)                     AS prazo_prometido_dias,
    ROUND((julianday(p.data_aprovacao)
           - julianday(p.data_compra)) * 24, 2)              AS tempo_aprovacao_horas
FROM pedidos p
JOIN itens_pedido i   ON i.order_id = p.order_id
LEFT JOIN produtos pr ON pr.product_id = i.product_id
JOIN clientes c       ON c.customer_id = p.customer_id
WHERE p.data_entrega_cliente IS NOT NULL
  AND p.data_entrega_estimada IS NOT NULL
GROUP BY p.order_id
ORDER BY p.order_id;
"""

# Vendedor principal: maior soma de preco de itens (desempate: menor id)
SQL_VENDEDOR_PRINCIPAL = """
SELECT order_id, seller_id, estado_vendedor
FROM (
    SELECT i.order_id, i.seller_id, v.estado AS estado_vendedor,
           ROW_NUMBER() OVER (
               PARTITION BY i.order_id
               ORDER BY SUM(i.preco) DESC, i.seller_id
           ) AS rn
    FROM itens_pedido i
    LEFT JOIN vendedores v ON v.seller_id = i.seller_id
    GROUP BY i.order_id, i.seller_id
)
WHERE rn = 1;
"""

# Categoria principal: maior soma de preco de itens (desempate: alfabetica)
SQL_CATEGORIA_PRINCIPAL = """
SELECT order_id, categoria AS categoria_principal
FROM (
    SELECT i.order_id,
           COALESCE(pr.categoria, 'sem_categoria') AS categoria,
           ROW_NUMBER() OVER (
               PARTITION BY i.order_id
               ORDER BY SUM(i.preco) DESC,
                        COALESCE(pr.categoria, 'sem_categoria')
           ) AS rn
    FROM itens_pedido i
    LEFT JOIN produtos pr ON pr.product_id = i.product_id
    GROUP BY i.order_id, categoria
)
WHERE rn = 1;
"""

# Pagamento principal: registro de pagamento de maior valor
SQL_PAGAMENTO_PRINCIPAL = """
SELECT order_id, tipo AS pagamento_principal, parcelas AS num_parcelas
FROM (
    SELECT order_id, tipo, parcelas,
           ROW_NUMBER() OVER (
               PARTITION BY order_id ORDER BY valor DESC, sequencial
           ) AS rn
    FROM pagamentos
)
WHERE rn = 1;
"""

# Pares distintos (pedido, vendedor) com coordenadas de cliente e vendedor
SQL_DISTANCIAS = """
SELECT DISTINCT i.order_id, i.seller_id,
       gc.lat_mediana AS lat_cliente, gc.lng_mediana AS lng_cliente,
       gv.lat_mediana AS lat_vendedor, gv.lng_mediana AS lng_vendedor
FROM itens_pedido i
JOIN pedidos p    ON p.order_id = i.order_id
JOIN clientes c   ON c.customer_id = p.customer_id
JOIN vendedores v ON v.seller_id = i.seller_id
LEFT JOIN geo_prefixo gc
       ON gc.cep_prefixo = printf('%05d', CAST(c.cep_prefixo AS INTEGER))
LEFT JOIN geo_prefixo gv
       ON gv.cep_prefixo = printf('%05d', CAST(v.cep_prefixo AS INTEGER))
WHERE p.data_entrega_cliente IS NOT NULL
  AND p.data_entrega_estimada IS NOT NULL
  AND c.cep_prefixo IS NOT NULL
  AND v.cep_prefixo IS NOT NULL;
"""


def haversine_vetorizado(lat1, lon1, lat2, lon2):
    """Haversine vetorizado (numpy) - mesma formula de geo.haversine_km."""
    raio = geo_mod.RAIO_TERRA_KM
    phi1, phi2 = np.radians(lat1), np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlamb = np.radians(lon2 - lon1)
    a = (np.sin(dphi / 2) ** 2
         + np.cos(phi1) * np.cos(phi2) * np.sin(dlamb / 2) ** 2)
    return 2 * raio * np.arcsin(np.sqrt(a))


def calcular_distancias(conexao) -> pd.DataFrame:
    """Distancia (media e max) por pedido, entre vendedores distintos e cliente."""
    pares = pd.read_sql_query(SQL_DISTANCIAS, conexao)
    pares["distancia_km"] = haversine_vetorizado(
        pares["lat_cliente"], pares["lng_cliente"],
        pares["lat_vendedor"], pares["lng_vendedor"])
    # Par sem geo (lat/lng nula) -> distancia NaN; media/max ignoram NaN.
    # Pedido so fica sem distancia se NENHUM vendedor tiver geo.
    return pares.groupby("order_id")["distancia_km"].agg(
        distancia_km_media="mean", distancia_km_max="max").reset_index()


def _medianas_produtos(conexao) -> tuple[float, float]:
    """Medianas de peso e de volume dos produtos, em UMA leitura.

    Correcao C1: o volume mediano agora e a mediana do volume REAL
    de cada produto (comprimento x altura x largura), e nao o
    produto das medianas das tres dimensoes, como era antes.
    Linhas com alguma dimensao nula tem volume NaN e sao ignoradas
    pela mediana.
    """
    produtos = pd.read_sql_query(
        "SELECT peso_g, comprimento_cm, altura_cm, largura_cm "
        "FROM produtos", conexao)
    volume = (produtos["comprimento_cm"] * produtos["altura_cm"]
              * produtos["largura_cm"])
    return float(produtos["peso_g"].median()), float(volume.median())


def montar_features(conexao) -> pd.DataFrame:
    df = pd.read_sql_query(SQL_BASE, conexao)

    # --- Principais (vendedor, categoria, pagamento) ----------------
    vend = pd.read_sql_query(SQL_VENDEDOR_PRINCIPAL, conexao)
    df = df.merge(vend[["order_id", "estado_vendedor"]],
                  on="order_id", how="left")
    df["mesmo_estado"] = np.where(
        df["estado_vendedor"].isna(), np.nan,
        (df["estado_vendedor"] == df["estado_cliente"]).astype(float))

    cat = pd.read_sql_query(SQL_CATEGORIA_PRINCIPAL, conexao)
    df = df.merge(cat, on="order_id", how="left")

    pag = pd.read_sql_query(SQL_PAGAMENTO_PRINCIPAL, conexao)
    df = df.merge(pag, on="order_id", how="left")
    df["pagamento_principal"] = df["pagamento_principal"].fillna("sem_pagamento")
    df["num_parcelas"] = df["num_parcelas"].fillna(0).astype(int)

    # --- Peso e volume com imputacao pela mediana de produtos -------
    peso_med, volume_med = _medianas_produtos(conexao)
    df["peso_total_g"] = (df["peso_total_g_bruto"]
                          + df["qtd_itens_sem_peso"] * peso_med).round(0)
    df["volume_total_cm3"] = df["volume_bruto"] + df["qtd_sem_dimensao"] * volume_med

    # --- Distancias vendedor -> cliente ------------------------------
    dist = calcular_distancias(conexao)
    df = df.merge(dist, on="order_id", how="left")
    df["distancia_km_media"] = df["distancia_km_media"].round(2)
    df["distancia_km_max"] = df["distancia_km_max"].round(2)

    # --- Tempo de aprovacao: nulos MANTIDOS (Correcao C1) ------------
    # Antes a mediana era imputada aqui; agora o NaN fica na tabela e
    # a imputacao acontece dentro do Pipeline do modelo, ajustada so
    # no treino (sem vazamento de estatistica do teste).
    qtd_nulos_aprov = int(df["tempo_aprovacao_horas"].isna().sum())
    logger.info(f"tempo_aprovacao_horas: {qtd_nulos_aprov} nulos mantidos "
                f"(imputacao fica no Pipeline do modelo)")

    # --- Derivadas ----------------------------------------------------
    df["frete_sobre_preco"] = (df["frete_total"] / df["valor_total"]).round(4)
    df["preco_medio_item"] = (df["valor_total"] / df["qtd_itens"]).round(2)

    colunas = [
        "order_id", "atrasado", "valor_total", "frete_total",
        "frete_sobre_preco", "qtd_itens", "qtd_vendedores",
        "peso_total_g", "volume_total_cm3", "preco_medio_item",
        "prazo_prometido_dias", "tempo_aprovacao_horas",
        "distancia_km_media", "distancia_km_max", "mesmo_estado",
        "estado_cliente", "categoria_principal",
        "ano_compra", "mes_compra", "dia_semana_compra",
        "pagamento_principal", "num_parcelas",
    ]
    return df[colunas]


def main() -> None:
    conexao = conectar()

    # Garante a geo_prefixo (cria a partir do CSV se ainda nao existir)
    existe_geo = conexao.execute(
        "SELECT COUNT(*) FROM sqlite_master "
        "WHERE type='table' AND name='geo_prefixo'").fetchone()[0]
    if not existe_geo:
        logger.info("Tabela geo_prefixo nao encontrada; "
                    "gerando a partir do CSV...")
        geo_mod.carregar_geo(conexao)

    df = montar_features(conexao)

    conexao.execute("DROP TABLE IF EXISTS features_pedido")
    df.to_sql("features_pedido", conexao, if_exists="append", index=False)
    conexao.execute(
        "CREATE INDEX idx_features_atrasado ON features_pedido (atrasado)")
    conexao.commit()

    PROCESSADO_DIR.mkdir(exist_ok=True)
    df.to_csv(SAIDA_CSV, index=False)
    conexao.close()

    logger.info(f"features_pedido: {len(df):,} linhas x "
                f"{len(df.columns)} colunas")
    logger.info(f"Positivos (atrasado=1): {int(df['atrasado'].sum()):,} "
                f"({df['atrasado'].mean() * 100:.1f}%)")
    sem_dist = int(df["distancia_km_media"].isna().sum())
    logger.info(f"Sem distancia (CEP fora da geo): {sem_dist:,} pedidos "
                f"({sem_dist / len(df) * 100:.2f}%)")
    logger.info(f"Tabela salva no banco e CSV em: {SAIDA_CSV}")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
