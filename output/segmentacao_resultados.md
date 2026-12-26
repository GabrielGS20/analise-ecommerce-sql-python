# Segmentação de vendedores — resultados (Fase 4, Frente B)

Notebook: `notebooks/04_segmentacao_vendedores.ipynb` (executado
do zero, outputs salvos). Artefato: `data/processed/vendedores_segmentados.csv`
(627 linhas: `seller_id`, `cluster`, `nome_cluster` e as 8
features usadas).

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
- **Nota:** avaliação mais recente por pedido (critério da
  Fase 2), restrita a pedidos de **vendedor único** — pedidos
  multi-vendedor são só 1,3% dos que têm itens (1.278 de
  98.666), e todos os elegíveis têm nota calculável.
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
| 3 | 0,178 | 3.584 | 151 |
| 4 | 0,184 | 3.189 | 77 |
| **5** | **0,200** | 2.823 | 23 |
| 6 | 0,193 | 2.540 | 23 |

- **k final = 5**: maior silhueta do intervalo e inércia ainda
  caindo de forma relevante até ele. **Silhueta de 0,200 é
  baixa** — comportamento de vendedor é um contínuo; os clusters
  são segmentos úteis para priorizar ação, não "tipos puros".

## Os 5 clusters (médias reais por grupo)

| Cluster | n | Pedidos | Receita (R$) | Atraso | Nota | Ticket (R$) | Frete/preço | Frete médio (R$) | Mesmo estado | Distância (km) |
|---|---|---|---|---|---|---|---|---|---|---|
| Locais de ticket baixo e frete pesado | 203 | 70,3 | 4.973,79 | 6,2% | 4,25 | 80,55 | 31,2% | 17,06 | 48,4% | 474 |
| Alto atraso e pior nota | 69 | 71,8 | 7.827,89 | 17,7% | 3,65 | 117,71 | 23,6% | 19,82 | 40,4% | 543 |
| Interestaduais eficientes | 208 | 73,3 | 10.067,33 | 5,5% | 4,22 | 149,09 | 20,6% | 22,81 | 15,7% | 753 |
| Grandes vendedores | 124 | 363,7 | 42.655,86 | 8,2% | 4,14 | 136,32 | 20,5% | 19,26 | 40,2% | 550 |
| Premium de ticket alto | 23 | 91,0 | 55.028,08 | 7,1% | 4,27 | 707,35 | 7,0% | 43,62 | 26,2% | 750 |

Leitura em uma linha por cluster:

- **Locais de ticket baixo e frete pesado (203):** vendem perto
  e barato, atrasam pouco (6,2%) e são bem avaliados — o
  problema é o frete comer 31,2% do preço. Questão de margem,
  não de entrega.
- **Alto atraso e pior nota (69):** o cluster-problema — atraso
  de 17,7% (2,3x a média dos elegíveis, 7,7%) e a pior nota
  (3,65). Volume comum (~72 pedidos): é operação, não tamanho.
  Onde SLA/capacitação rende mais.
- **Interestaduais eficientes (208):** o maior grupo vende
  longe (753 km, 15,7% no mesmo estado) e tem o **menor atraso
  (5,5%)** — distância sozinha não condena ninguém (conversa
  com a Fase 2: correlação distância × atraso fraca).
- **Grandes vendedores (124):** a espinha dorsal (média de 364
  pedidos, R$ 42,7 mil de receita). Atraso de 8,2%: em volume
  absoluto, é deles que sai a maior quantidade de atrasos.
- **Premium de ticket alto (23):** poucos e ricos — ticket de
  R$ 707,35 e a maior receita média (R$ 55,0 mil) com ~91
  pedidos. Frete alto em reais (R$ 43,62/item), mas só 7,0% do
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
