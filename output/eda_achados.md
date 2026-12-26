# Fase 2 — EDA: achados (resumo em texto)

Notebook completo: `notebooks/01_eda.ipynb` (hipótese → resultado →
conclusão, executado do zero). Base: `features_pedido` — 96.476
pedidos entregues, 7.827 atrasados (8,11%). Método: cada análise
começa com a hipótese escrita antes do gráfico.

## Achados principais

1. **O atraso é geográfico (cliente).** Com mínimo de 100 pedidos
   por estado: AL atrasa 23,93%, MA 19,67%, PI 15,97%, CE 15,32% e
   SE 15,22% — contra SP 5,89%, MG 5,62% e PR 5,00%. Pedido para
   Alagoas atrasa ~4x mais que pedido para São Paulo.
2. **A origem também importa — e o maior polo não é exceção.**
   Vendedores do MA: 23,20% de atraso. SP concentra 68.393 pedidos
   (71% da base) e atrasa 8,77%, acima da média. Origens mais
   pontuais: GO 4,02%, RS 4,32%, MT 4,44%. Pedidos no mesmo estado
   (vendedor = cliente) atrasam 6,06%, contra 9,27% interestaduais.
3. **O atraso derruba a nota; o frete, não.** Nota média: 4,29
   (no prazo) x 2,57 (atrasado) — queda de 1,73 ponto em escala
   1–5, com a avaliação mais recente de cada pedido (95.830
   pedidos avaliados). Já a nota por faixa de frete/preço é
   praticamente plana (4,20 → 4,11; Spearman −0,031): o cliente
   tolera frete caro, não tolera atraso. Prever atraso é prever
   insatisfação — é a justificativa de negócio do modelo.

## Achados secundários

4. **Distância: padrão claro, força individual fraca.** A taxa
   sobe de forma monotônica por faixa: 6,43% (até 100 km) →
   13,65% (2.000–3.000 km), mais que o dobro. Mas o Spearman
   distância x atraso é só 0,059. Base da análise: 95.996 pedidos
   (excluídos 476 sem distância e 4 com distância > 4.500 km,
   vindos de coordenadas erradas do arquivo original).
5. **Prazo prometido tem relação INVERSA com o atraso.** Prazo
   até 10 dias: 17,30% de atraso — a maior taxa. Prazo > 40 dias:
   2,46%. Spearman −0,047. O prazo já embute a dificuldade da
   rota: prazo folgado raramente estoura; prazo curto é promessa
   agressiva. A feature continua útil para o modelo, pelo sinal
   que carrega.
6. **Tempo de aprovação: sinal fraco.** Até 1h: 7,49% de atraso;
   faixas de 1–6h e 24–72h: ~9,8%. Spearman 0,036.
7. **Categoria quase não separa.** Com mínimo de 500 pedidos
   (26 das 74 categorias), a taxa vai só de 5,43%
   (malas_acessorios) a 9,87% (eletronicos). A hipótese "categoria
   pesada atrasa mais" foi refutada: beleza_saude (leve) tem
   9,00% e moveis_escritorio 9,19% — diferença irrelevante perto
   do efeito geográfico.

## Ponte para a Fase 3 (modelo)

Correlações individuais com o alvo (Spearman): distancia_km_media
+0,059; distancia_km_max +0,058; mesmo_estado −0,056;
prazo_prometido_dias −0,047; frete_total +0,044. **Nenhuma feature
sozinha passa de |0,06|** — são sinais fracos e complementares,
todos na direção geográfica/logística. O modelo da Fase 3 faz
sentido justamente por combiná-los, e deve ser avaliado por
**ranking de risco** (concentração de atrasos no topo da
probabilidade), não por acurácia bruta.

## Tratamentos aplicados (e por quê)

- **Volumes mínimos** (100 pedidos por estado; 500 por
  categoria): com volume baixo, a taxa oscila sem significado.
- **Exclusão > 4.500 km (4 pedidos):** coordenadas erradas no
  arquivo original da Olist (Fase 1); distorceriam as faixas.
- **Exclusão dos 476 sem distância (0,49%):** CEP sem
  correspondência na geolocalização — não há distância a analisar.
- **Avaliação mais recente por pedido:** 547 pedidos têm mais de
  uma avaliação; a última reflete a experiência final.
- **Nota só como desfecho:** a nota nunca entra como variável
  explicativa do atraso (seria vazamento — ela só existe depois
  da entrega); ela é analisada como consequência.
