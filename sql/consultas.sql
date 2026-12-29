-- ============================================================
-- Consultas analiticas - E-commerce Brasileiro (Olist)
-- Banco: SQLite gerado por src/etl.py a partir de sql/schema.sql
-- Convencao: "receita" = soma do valor dos itens (preco), sem frete,
-- considerando apenas pedidos com status 'delivered' quando indicado.
-- ============================================================

-- Q1: Receita mensal e volume de pedidos entregues
SELECT
    strftime('%Y-%m', p.data_compra)        AS mes,
    COUNT(DISTINCT p.order_id)              AS pedidos,
    ROUND(SUM(i.preco), 2)                  AS receita
FROM pedidos p
JOIN itens_pedido i ON i.order_id = p.order_id
WHERE p.status = 'delivered'
GROUP BY mes
ORDER BY mes;

-- Q2: Ticket medio mensal (receita / pedidos entregues)
SELECT
    strftime('%Y-%m', p.data_compra)                    AS mes,
    ROUND(SUM(i.preco) / COUNT(DISTINCT p.order_id), 2) AS ticket_medio
FROM pedidos p
JOIN itens_pedido i ON i.order_id = p.order_id
WHERE p.status = 'delivered'
GROUP BY mes
ORDER BY mes;

-- Q3: Top 10 categorias por receita
SELECT
    COALESCE(pr.categoria, 'sem_categoria') AS categoria,
    COUNT(DISTINCT i.order_id)              AS pedidos,
    ROUND(SUM(i.preco), 2)                  AS receita
FROM itens_pedido i
JOIN pedidos p   ON p.order_id = i.order_id
LEFT JOIN produtos pr ON pr.product_id = i.product_id
WHERE p.status = 'delivered'
GROUP BY categoria
ORDER BY receita DESC
LIMIT 10;

-- Q4: Receita por estado do cliente (top 10)
SELECT
    c.estado,
    COUNT(DISTINCT p.order_id)  AS pedidos,
    ROUND(SUM(i.preco), 2)      AS receita
FROM pedidos p
JOIN clientes c     ON c.customer_id = p.customer_id
JOIN itens_pedido i ON i.order_id = p.order_id
WHERE p.status = 'delivered'
GROUP BY c.estado
ORDER BY receita DESC
LIMIT 10;

-- Q5: Formas de pagamento - participacao, valor total e valor medio por pedido
-- Apenas pedidos entregues. Um pedido pode combinar mais de um meio
-- (ex.: cartao + voucher), entao "valor_medio_por_pedido" e o valor
-- medio daquele meio NOS PEDIDOS EM QUE ELE FOI USADO
-- (SUM(valor) / pedidos distintos com o meio) - nao e o ticket
-- medio do pedido, nem a media por lancamento (AVG(valor)).
SELECT
    pg.tipo,
    COUNT(DISTINCT pg.order_id)                 AS pedidos,
    ROUND(SUM(pg.valor), 2)                     AS valor_total,
    ROUND(SUM(pg.valor) / COUNT(DISTINCT pg.order_id), 2)
                                                AS valor_medio_por_pedido,
    ROUND(AVG(pg.parcelas), 1)                  AS parcelas_medias
FROM pagamentos pg
JOIN pedidos p ON p.order_id = pg.order_id
WHERE p.status = 'delivered'
GROUP BY pg.tipo
ORDER BY valor_total DESC;

-- Q6: Nota media das avaliacoes - entrega no prazo x entrega atrasada
-- 1 avaliacao por pedido (a mais recente): mesma regra de
-- src/db.py::carregar_avaliacoes_unicas, aqui via ROW_NUMBER com o
-- mesmo desempate deterministico (data_criacao, data_resposta,
-- review_id; nulos por ultimo na ordenacao desc). Atraso pela
-- regua de data: date(entrega) > date(estimada), com estimada
-- preenchida - a mesma de src/features.py desde a Correcao C1.
WITH avaliacao_unica AS (
    SELECT
        a.order_id,
        a.nota,
        ROW_NUMBER() OVER (
            PARTITION BY a.order_id
            ORDER BY a.data_criacao DESC NULLS LAST,
                     a.data_resposta DESC NULLS LAST,
                     a.review_id DESC NULLS LAST
        ) AS rn
    FROM avaliacoes a
)
SELECT
    CASE
        WHEN date(p.data_entrega_cliente) > date(p.data_entrega_estimada)
            THEN 'atrasado'
        ELSE 'no_prazo'
    END                                     AS situacao_entrega,
    COUNT(*)                                AS pedidos_avaliados,
    ROUND(AVG(u.nota), 2)                   AS nota_media
FROM avaliacao_unica u
JOIN pedidos p ON p.order_id = u.order_id
WHERE u.rn = 1
  AND p.status = 'delivered'
  AND p.data_entrega_cliente IS NOT NULL
  AND p.data_entrega_estimada IS NOT NULL
GROUP BY situacao_entrega
ORDER BY nota_media DESC;

-- Q7: Tempo medio de entrega (dias) por estado do cliente
SELECT
    c.estado,
    COUNT(*)                                                        AS pedidos,
    ROUND(AVG(julianday(p.data_entrega_cliente)
            - julianday(p.data_compra)), 1)                         AS dias_medios_entrega
FROM pedidos p
JOIN clientes c ON c.customer_id = p.customer_id
WHERE p.status = 'delivered'
  AND p.data_entrega_cliente IS NOT NULL
GROUP BY c.estado
HAVING pedidos >= 100
ORDER BY dias_medios_entrega DESC;

-- Q8: Clientes recorrentes (mais de um pedido) por pessoa
SELECT
    COUNT(*)                                            AS pessoas_com_mais_de_um_pedido,
    (SELECT COUNT(DISTINCT customer_unique_id)
       FROM clientes)                                   AS total_pessoas,
    ROUND(100.0 * COUNT(*) /
          (SELECT COUNT(DISTINCT customer_unique_id)
             FROM clientes), 2)                         AS pct_recorrentes
FROM (
    SELECT c.customer_unique_id
    FROM pedidos p
    JOIN clientes c ON c.customer_id = p.customer_id
    GROUP BY c.customer_unique_id
    HAVING COUNT(*) > 1
);

-- Q9: Top 10 vendedores por receita
SELECT
    i.seller_id,
    v.estado                            AS estado_vendedor,
    COUNT(DISTINCT i.order_id)          AS pedidos,
    ROUND(SUM(i.preco), 2)              AS receita
FROM itens_pedido i
JOIN pedidos p    ON p.order_id = i.order_id
LEFT JOIN vendedores v ON v.seller_id = i.seller_id
WHERE p.status = 'delivered'
GROUP BY i.seller_id, v.estado
ORDER BY receita DESC
LIMIT 10;

-- Q10: Distribuicao de pedidos por status
SELECT
    status,
    COUNT(*)                                            AS pedidos,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM pedidos), 2) AS pct
FROM pedidos
GROUP BY status
ORDER BY pedidos DESC;

-- Q11: Peso do frete por categoria - frete total, % sobre a receita e frete medio por item
-- (apenas categorias com volume minimo de 100 pedidos, para o ranking nao
-- ser distorcido por categorias com pouquissimas vendas)
SELECT
    COALESCE(pr.categoria, 'sem_categoria') AS categoria,
    COUNT(DISTINCT i.order_id)              AS pedidos,
    ROUND(SUM(i.preco), 2)                  AS receita,
    ROUND(SUM(i.frete), 2)                  AS frete_total,
    ROUND(100.0 * SUM(i.frete) / SUM(i.preco), 2) AS pct_frete_sobre_receita,
    ROUND(AVG(i.frete), 2)                  AS frete_medio_item
FROM itens_pedido i
JOIN pedidos p   ON p.order_id = i.order_id
LEFT JOIN produtos pr ON pr.product_id = i.product_id
WHERE p.status = 'delivered'
GROUP BY categoria
HAVING pedidos >= 100
ORDER BY pct_frete_sobre_receita DESC
LIMIT 10;
