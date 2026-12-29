-- ============================================================
-- Consultas avancadas - E-commerce Brasileiro (Olist) - Fase 1
-- Banco: SQLite gerado por src/etl.py (+ tabela geo_prefixo de src/geo.py)
-- Tecnicas: CTEs (WITH) e window functions (RANK, AVG/LAG OVER,
-- ROW_NUMBER/COUNT OVER) - um passo alem das consultas de
-- sql/consultas.sql, que usam JOIN/GROUP BY classicos.
-- Convencao: "entregue" = data_entrega_cliente preenchida;
-- "atrasado" = date(data_entrega_cliente) > date(data_entrega_estimada),
-- com data_entrega_estimada preenchida (regua de data, a mesma de
-- src/features.py desde a Correcao C1).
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
            WHEN date(p.data_entrega_cliente) > date(p.data_entrega_estimada)
            THEN i.order_id END) AS pedidos_atrasados
    FROM itens_pedido i
    JOIN pedidos p ON p.order_id = i.order_id
    WHERE p.data_entrega_cliente IS NOT NULL
      AND p.data_entrega_estimada IS NOT NULL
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
-- Ordena pelo RANK (calculado sobre a taxa sem arredondar), nao pela
-- taxa arredondada exibida: ordenar pelo valor arredondado podia
-- inverter vendedores cuja taxa real era maior (Correcao C4).
-- Desempates deterministicos: mais pedidos, depois seller_id.
ORDER BY ranking, e.pedidos_entregues DESC, e.seller_id
LIMIT 20;

-- QA2: Receita mensal com media movel de 3 meses e variacao mensal
-- A media movel (AVG OVER com janela ROWS BETWEEN) suaviza picos
-- pontuais como a Black Friday e mostra a tendencia; o LAG traz o
-- mes anterior para calcular a variacao percentual.
-- A serie e CONTINUA (CTE recursiva de meses): mes sem nenhum
-- pedido entregue entra com receita 0 ANTES da media movel e do
-- LAG. Sem isso, 2016-11 (sem entregas) sumia da serie e a
-- variacao de 2016-12 era calculada contra 2016-10. A variacao
-- usa NULLIF(..., 0): mes anterior com receita 0 devolve NULL
-- em vez de divisao por zero (Correcao C4).
WITH RECURSIVE receita_mensal AS (
    SELECT
        strftime('%Y-%m', p.data_compra) AS mes,
        ROUND(SUM(i.preco), 2) AS receita
    FROM pedidos p
    JOIN itens_pedido i ON i.order_id = p.order_id
    WHERE p.status = 'delivered'
    GROUP BY mes
),
limites AS (
    SELECT MIN(mes) AS mes_inicial, MAX(mes) AS mes_final
    FROM receita_mensal
),
meses (mes) AS (
    SELECT mes_inicial FROM limites
    UNION ALL
    SELECT strftime('%Y-%m', date(m.mes || '-01', '+1 month'))
    FROM meses m
    CROSS JOIN limites l
    WHERE m.mes < l.mes_final
),
serie_continua AS (
    SELECT m.mes, COALESCE(r.receita, 0.0) AS receita
    FROM meses m
    LEFT JOIN receita_mensal r ON r.mes = m.mes
),
com_anterior AS (
    SELECT
        mes,
        receita,
        LAG(receita) OVER (ORDER BY mes) AS receita_mes_anterior,
        ROUND(AVG(receita) OVER (
            ORDER BY mes ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ), 2) AS media_movel_3m
    FROM serie_continua
)
SELECT
    mes,
    receita,
    media_movel_3m,
    ROUND(100.0 * (receita - receita_mes_anterior)
          / NULLIF(receita_mes_anterior, 0), 1) AS variacao_pct_mes_anterior
FROM com_anterior
ORDER BY mes;

-- QA3: Prazo real de entrega por estado do cliente (media, p50 e p90)
-- O SQLite nao tem funcao de percentil pronta: o truque e numerar
-- os pedidos de cada estado em ordem de prazo (ROW_NUMBER) e
-- contar o total (COUNT OVER); o percentil usa o metodo
-- nearest-rank: e o prazo da PRIMEIRA linha cuja posicao (rn)
-- atinge p% do total (rn >= p * total). A versao anterior usava
-- MAX(rn <= p * total), que devolve a linha anterior ao corte e
-- subestima o percentil (Correcao C4).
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
    ROUND(MIN(CASE WHEN rn >= 0.50 * total THEN prazo_dias END), 1) AS p50_dias,
    ROUND(MIN(CASE WHEN rn >= 0.90 * total THEN prazo_dias END), 1) AS p90_dias,
    ROUND(MAX(prazo_dias), 1) AS prazo_max_dias
FROM numerados
GROUP BY estado
HAVING total >= 100
ORDER BY prazo_medio_dias DESC;
