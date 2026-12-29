# Segmentação de vendedores — resultados (Fase 4, Frente B)

Notebook: `notebooks/04_segmentacao_vendedores.ipynb` (executado
do zero, outputs salvos). Artefato: `data/processed/vendedores_segmentados.csv`
(627 linhas: `seller_id`, `cluster`, `nome_cluster` e as 8
features usadas).

> **Regenerado na Correção C3 (2026-12-29):** `taxa_atraso` agora
> vem da régua por data da C1 (a `features_pedido` regenerada) e a
> nota usa a deduplicação única de avaliações
> (`db.carregar_avaliacoes_unicas`). Os números abaixo são os
> novos; os da rodada original (régua por timestamp) estão no
> histórico do Git.

## Por que vendedores, e não clientes

Recorrência de clientes na base: **3,12%** (2.997 de 96.096
clientes únicos compraram mais de uma vez). Sem frequência de
compra, RFM/churn de clientes não se sustenta. Quem tem
comportamento repetido e mensurável é o vendedor.

## Base e elegibilidade

- Universo: itens de pedidos **entregues** (`features_pedido`,
  Fase 1) — 2.970 vendedores com ao menos 1 pedido entregue.
  Atribuição por item (cada item tem seu `seller_id`).
- Features por vendedor: `pedidos` (distintos entregues),
  `receita`, `ticket_medio`, `taxa_atraso`, `nota_media`,
  `frete_medio`, `frete_sobre_preco`, `mesmo_estado`,
  `distancia_media_km`.
- **Nota:** avaliação mais recente por pedido (regra única de
  `db.carregar_avaliacoes_unicas`, com desempate
  determinístico), restrita a pedidos de **vendedor único** —
  pedidos multi-vendedor são só 1,3% dos que têm itens (1.278
  de 98.666), e todos os elegíveis têm nota calculável.
- **Corte de volume: ≥ 30 pedidos entregues → 627 vendedores
  elegíveis** (21,1% dos 2.970), cobrindo **84,6% dos pedidos
  entregues e 77,1% da receita de itens entregue**. A cauda
  (mediana de 7 pedidos por vendedor) é ruído para fins de
  taxa/cluster e fica fora de propósito.
- 1 vendedor sem `distancia_media_km` (CEPs sem geolocalização,
  Fase 1): distância imputada pela **mediana dos elegíveis**.

## Método

- `pedidos` e `receita` em **log1p** (distribuições muito
  assimétricas), todas as 8 features com **StandardScaler**.
- K-Means (seed 42, `n_init=10`), k testado de 3 a 6:

| k | silhueta | inércia | menor cluster |
|---|---|---|---|
| 3 | 0,178 | 3.592 | 155 |
| 4 | 0,184 | 3.180 | 99 |
| **5** | **0,201** | 2.815 | 22 |
| 6 | 0,196 | 2.535 | 22 |

- **k final = 5**: maior silhueta do intervalo e inércia ainda
  caindo de forma relevante até ele. **Silhueta de 0,201 é
  baixa** — comportamento de vendedor é um contínuo; os clusters
  são segmentos úteis para priorizar ação, não "tipos puros".

## Os 5 clusters (médias reais por grupo)

| Cluster | n | Pedidos | Receita (R$) | Atraso | Nota | Ticket (R$) | Frete/preço | Frete médio (R$) | Mesmo estado | Distância (km) |
|---|---|---|---|---|---|---|---|---|---|---|
| Locais de ticket baixo e frete pesado | 203 | 70,2 | 4.874,99 | 5,0% | 4,23 | 78,70 | 31,5% | 16,98 | 48,5% | 473 |
| Alto atraso e pior nota | 83 | 67,1 | 8.537,11 | 15,2% | 3,72 | 136,32 | 22,2% | 21,44 | 36,0% | 587 |
| Interestaduais eficientes | 189 | 71,8 | 10.035,94 | 4,1% | 4,25 | 149,28 | 20,5% | 22,90 | 15,3% | 756 |
| Grandes vendedores | 130 | 355,8 | 41.365,57 | 6,8% | 4,14 | 133,80 | 20,8% | 19,15 | 39,6% | 553 |
| Premium de ticket alto | 22 | 91,6 | 55.739,13 | 5,3% | 4,31 | 716,26 | 6,6% | 41,98 | 27,2% | 735 |

Leitura em uma linha por cluster:

- **Locais de ticket baixo e frete pesado (203):** vendem perto
  e barato, atrasam pouco (5,0%) e são bem avaliados — o
  problema é o frete comer 31,5% do preço. Questão de margem,
  não de entrega.
- **Alto atraso e pior nota (83):** o cluster-problema — atraso
  de 15,2% (2,4x a média dos elegíveis, 6,5%) e a pior nota
  (3,72). Volume comum (~67 pedidos): é operação, não tamanho.
  Onde SLA/capacitação rende mais. Cresceu em relação à rodada
  antiga (69 vendedores, 17,7%): com a régua por data, parte
  dos "atrasos" de outros clusters era entrega no dia prometido
  e o grupo-problema se redesenhou — a leitura não muda.
- **Interestaduais eficientes (189):** vendem longe (756 km,
  15,3% no mesmo estado) e têm o **menor atraso (4,1%)** —
  distância sozinha não condena ninguém (conversa com a
  Fase 2: correlação distância × atraso fraca).
- **Grandes vendedores (130):** a espinha dorsal (média de 356
  pedidos, R$ 41,4 mil de receita). Atraso de 6,8%: em volume
  absoluto, é deles que sai a maior quantidade de atrasos.
- **Premium de ticket alto (22):** poucos e ricos — ticket de
  R$ 716,26 e a maior receita média (R$ 55,7 mil) com ~92
  pedidos. Frete alto em reais (R$ 41,98/item), mas só 6,6% do
  preço. Conta-chave, não prateleira.

## Limitações

- Segmentação **dos vendedores relevantes** (≥ 30 pedidos
  entregues), não dos 3.095: a cauda ocasional pediria regras
  simples, não clusterização.
- Fotografia agregada de 2016–2018: quem piorou em 2018 aparece
  diluído na própria média. Segmentação por janela temporal é
  a evolução natural.
- Fronteiras de cluster se movem com seed/features; os perfis
  extremos (alto atraso, premium) são os mais estáveis.
- A nota entra como **retrato** do cluster (desfecho), não como
  causa — mesma disciplina anti-vazamento das fases anteriores.
