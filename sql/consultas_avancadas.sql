-- ============================================================
-- Consultas avancadas - E-commerce Brasileiro (Olist) - Fase 1
-- Banco: SQLite gerado por src/etl.py (+ tabela geo_prefixo de src/geo.py)
-- Tecnicas: CTEs (WITH) e window functions (RANK, AVG/LAG OVER,
-- ROW_NUMBER/COUNT OVER) - um passo alem das consultas de
-- sql/consultas.sql, que usam JOIN/GROUP BY classicos.
-- Convencao: "entregue" = data_entrega_cliente preenchida;
-- "atrasado" = data_entrega_cliente > data_entrega_estimada.
-- ============================================================

-- QA1: Ranking de vendedores por taxa de atraso
-- Um pedido com varios vendedores conta 1x para CADA vendedor
-- distinto dele (o atraso da entrega e responsabilidade
-- compartilhada da logistica de todos os itens).
-- Minimo de 50 pedidos entregues para o ranking nao ser dominado
-- por vendedor com 2 pedidos e 1 atraso (50% de "taxa").
WITH entregas_vendedor AS (
    SELECT
        i.seller_id,
        COUNT(DISTINCT i.order_id) AS pedidos_entregues,
        COUNT(DISTINCT CASE
            WHEN p.data_entrega_cliente > p.data_entrega_estimada
            THEN i.order_id END) AS pedidos_atrasados
    FROM itens_pedido i
    JOIN pedidos p ON p.order_id = i.order_id
    WHERE p.data_entrega_cliente IS NOT NULL
    GROUP BY i.seller_id
    HAVING pedidos_entregues >= 50
)
SELECT
    RANK() OVER (ORDER BY 1.0 * pedidos_atrasados / pedidos_entregues DESC)
        AS ranking,
    e.seller_id,
    v.estado AS estado_vendedor,
    e.pedidos_entregues,
    e.pedidos_atrasados,
    ROUND(100.0 * e.pedidos_atrasados / e.pedidos_entregues, 2) AS taxa_atraso_pct
FROM entregas_vendedor e
LEFT JOIN vendedores v ON v.seller_id = e.seller_id
ORDER BY taxa_atraso_pct DESC
LIMIT 20;

-- QA2: Receita mensal com media movel de 3 meses e variacao mensal
-- A media movel (AVG OVER com janela ROWS BETWEEN) suaviza picos
-- pontuais como a Black Friday e mostra a tendencia; o LAG traz o
-- mes anterior para calcular a variacao percentual.
WITH receita_mensal AS (
    SELECT
        strftime('%Y-%m', p.data_compra) AS mes,
        ROUND(SUM(i.preco), 2) AS receita
    FROM pedidos p
    JOIN itens_pedido i ON i.order_id = p.order_id
    WHERE p.status = 'delivered'
    GROUP BY mes
)
SELECT
    mes,
    receita,
    ROUND(AVG(receita) OVER (
        ORDER BY mes ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ), 2) AS media_movel_3m,
    ROUND(100.0 * (receita - LAG(receita) OVER (ORDER BY mes))
          / LAG(receita) OVER (ORDER BY mes), 1) AS variacao_pct_mes_anterior
FROM receita_mensal
ORDER BY mes;

-- QA3: Prazo real de entrega por estado do cliente (media, p50 e p90)
-- O SQLite nao tem funcao de percentil pronta: o truque e numerar
-- os pedidos de cada estado em ordem de prazo (ROW_NUMBER) e
-- contar o total (COUNT OVER); o p50 e a linha em que a posicao
-- cruza 50% do total, e o p90 a de 90%.
-- Minimo de 100 pedidos entregues por estado para a estatistica
-- nao depender de meia duzia de entregas.
WITH prazos AS (
    SELECT
        c.estado,
        julianday(p.data_entrega_cliente) - julianday(p.data_compra)
            AS prazo_dias
    FROM pedidos p
    JOIN clientes c ON c.customer_id = p.customer_id
    WHERE p.data_entrega_cliente IS NOT NULL
),
numerados AS (
    SELECT
        estado,
        prazo_dias,
        ROW_NUMBER() OVER (PARTITION BY estado ORDER BY prazo_dias) AS rn,
        COUNT(*) OVER (PARTITION BY estado) AS total
    FROM prazos
)
SELECT
    estado,
    total AS pedidos_entregues,
    ROUND(AVG(prazo_dias), 1) AS prazo_medio_dias,
    ROUND(MIN(prazo_dias), 1) AS prazo_min_dias,
    ROUND(MAX(CASE WHEN rn <= 0.50 * total THEN prazo_dias END), 1) AS p50_dias,
    ROUND(MAX(CASE WHEN rn <= 0.90 * total THEN prazo_dias END), 1) AS p90_dias,
    ROUND(MAX(prazo_dias), 1) AS prazo_max_dias
FROM numerados
GROUP BY estado
HAVING total >= 100
ORDER BY prazo_medio_dias DESC;
