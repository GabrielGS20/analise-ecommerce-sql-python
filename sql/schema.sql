-- ============================================================
-- Schema do banco SQLite - Analise de E-commerce Brasileiro (Olist)
-- Tabelas modeladas a partir dos CSVs publicos da Olist.
-- Tipos e chaves pensados para consultas analiticas (OLAP simples).
-- ============================================================

DROP TABLE IF EXISTS avaliacoes;
DROP TABLE IF EXISTS pagamentos;
DROP TABLE IF EXISTS itens_pedido;
DROP TABLE IF EXISTS pedidos;
DROP TABLE IF EXISTS produtos;
DROP TABLE IF EXISTS vendedores;
DROP TABLE IF EXISTS clientes;

-- Dimensao: clientes (um registro por customer_id de pedido)
CREATE TABLE clientes (
    customer_id         TEXT PRIMARY KEY,
    customer_unique_id  TEXT NOT NULL,          -- identifica a pessoa (pode ter varios customer_id)
    cep_prefixo         TEXT,
    cidade              TEXT,
    estado              TEXT
);

-- Dimensao: vendedores
CREATE TABLE vendedores (
    seller_id     TEXT PRIMARY KEY,
    cep_prefixo   TEXT,
    cidade        TEXT,
    estado        TEXT
);

-- Dimensao: produtos (categoria ja traduzida para portugues em categoria_pt)
CREATE TABLE produtos (
    product_id          TEXT PRIMARY KEY,
    categoria           TEXT,                   -- nome original (portugues, como vem da base)
    categoria_en        TEXT,                   -- traducao para ingles (arquivo de traducao da Olist)
    peso_g              INTEGER,
    comprimento_cm      INTEGER,
    altura_cm           INTEGER,
    largura_cm          INTEGER,
    qtd_fotos           INTEGER
);

-- Fato principal: pedidos
CREATE TABLE pedidos (
    order_id                    TEXT PRIMARY KEY,
    customer_id                 TEXT NOT NULL REFERENCES clientes (customer_id),
    status                      TEXT NOT NULL,  -- delivered, shipped, canceled, etc.
    data_compra                 TEXT NOT NULL,  -- ISO 8601 (YYYY-MM-DD HH:MM:SS)
    data_aprovacao              TEXT,
    data_entrega_transportadora TEXT,
    data_entrega_cliente        TEXT,           -- NULL quando nao entregue
    data_entrega_estimada       TEXT
);

-- Fato: itens de cada pedido (preco e frete por item)
CREATE TABLE itens_pedido (
    order_id        TEXT NOT NULL REFERENCES pedidos (order_id),
    order_item_id   INTEGER NOT NULL,
    product_id      TEXT REFERENCES produtos (product_id),
    seller_id       TEXT REFERENCES vendedores (seller_id),
    data_limite_envio TEXT,
    preco           REAL NOT NULL,
    frete           REAL NOT NULL,
    PRIMARY KEY (order_id, order_item_id)
);

-- Fato: pagamentos (um pedido pode ter mais de uma forma de pagamento)
CREATE TABLE pagamentos (
    order_id        TEXT NOT NULL REFERENCES pedidos (order_id),
    sequencial      INTEGER NOT NULL,
    tipo            TEXT NOT NULL,              -- credit_card, boleto, voucher, debit_card
    parcelas        INTEGER,
    valor           REAL NOT NULL,
    PRIMARY KEY (order_id, sequencial)
);

-- Fato: avaliacoes dos pedidos (nota de 1 a 5)
CREATE TABLE avaliacoes (
    review_id       TEXT NOT NULL,
    order_id        TEXT NOT NULL REFERENCES pedidos (order_id),
    nota            INTEGER,                    -- 1 a 5
    titulo_comentario   TEXT,                   -- NULL quando vazio (Correcao C1)
    mensagem_comentario TEXT,                   -- NULL quando vazio (Correcao C1)
    data_criacao    TEXT,
    data_resposta   TEXT,
    PRIMARY KEY (review_id, order_id)
);

-- Indices para acelerar as consultas analiticas
CREATE INDEX idx_pedidos_cliente   ON pedidos (customer_id);
CREATE INDEX idx_pedidos_compra    ON pedidos (data_compra);
CREATE INDEX idx_itens_produto     ON itens_pedido (product_id);
CREATE INDEX idx_itens_vendedor    ON itens_pedido (seller_id);
CREATE INDEX idx_pagamentos_tipo   ON pagamentos (tipo);
CREATE INDEX idx_avaliacoes_pedido ON avaliacoes (order_id);
