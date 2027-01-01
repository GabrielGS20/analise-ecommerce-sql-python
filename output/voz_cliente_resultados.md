# Fase 8 — Radar de Insatisfação: resultados

Gerado por `src/classificar_avaliacoes.py`. Comentários de insatisfação (nota <= 3, com texto) classificados em 6 temas por um modelo escolhido em duelo com conjunto de ouro rotulado à mão pelo autor (320 comentários).

## O duelo (Macro-F1, CV agrupada 5-fold no conjunto de ouro)

| Candidato | Macro-F1 (OOF) | Macro-F1 (folds, média ± dp) | F1 ponderado (OOF) |
|---|---|---|---|
| tfidf_palavras | 0.506 | 0.488 ± 0.091 | 0.651 |
| tfidf_palavras_char ← **vencedor** | 0.577 | 0.560 ± 0.053 | 0.713 |
| embeddings_e5_small | 0.575 | 0.561 ± 0.047 | 0.663 |

## F1 por classe do vencedor (`tfidf_palavras_char`, OOF no ouro)

| Tema | F1 | Precisão | Recall | Suporte (ouro) |
|---|---|---|---|---|
| entrega_atraso | 0.803 | 0.773 | 0.836 | 122 |
| produto_errado_ou_faltando | 0.789 | 0.755 | 0.826 | 86 |
| defeito_qualidade | 0.575 | 0.583 | 0.568 | 37 |
| atendimento_vendedor | 0.250 | 0.375 | 0.188 | 16 |
| preco_frete | 0.400 | 0.400 | 0.400 | 5 |
| outros_sem_causa | 0.646 | 0.711 | 0.593 | 54 |

## Limiar de confiança: a curva que decidiu

Macro-F1 dos confiantes SEMPRE na régua fixa das 6 classes (classe ausente do subconjunto entra com F1 = 0). A primeira versão deste cálculo usou a convenção padrão do sklearn — média sobre as classes PRESENTES no subconjunto — e reportou **0,642** para o limiar 0,40. Era um artefato: em 0,40, `atendimento_vendedor` some por completo dos confiantes (0 dos 16 comentários de ouro da classe atingem 0,40), então o 0,642 era média sobre 5 classes; na régua fixa, 0,40 vale **0,535**. A correção está no código (`_f1_por_classe_regua_fixa`) e travada por teste unitário.

| Limiar | Cobertura (OOF) | Macro-F1 confiantes (6 classes) | Classes presentes | Incerto no universo |
|---|---|---|---|---|
| sem limiar | 100.0% | 0.577 | 6 | 0.0% |
| 0.25 | 94.7% | 0.623 | 6 | 4.5% |
| 0.30 ← **escolhido** | 77.5% | 0.627 | 6 | 17.5% |
| 0.35 | 60.6% | 0.614 | 6 | 33.1% |
| 0.40 | 47.5% | 0.535 | 5 | 47.6% |
| 0.45 | 35.0% | 0.528 | 5 | 59.0% |
| 0.50 | 24.7% | 0.486 | 4 | 68.6% |

O limiar escolhido é **0.30**: pico da curva (maior Macro-F1 dos confiantes) com as 6 classes presentes e cobertura de 77.5% no ouro. Limiar maior não é "mais rigor": em 0,40 o radar apaga uma classe inteira e o desempenho real PIORA na régua honesta.

## Métricas seletivas por classe (limiar 0.30, OOF no ouro)

Com abstenção, o desempenho por classe se lê em três números: quanto da classe o radar aceita opinar (cobertura), quando opina naquela classe, quanto acerta (precisão seletiva) e o F1 dentro do subconjunto confiante.

| Tema | Suporte (ouro) | Cobertura da classe | Precisão seletiva | F1 condicional |
|---|---|---|---|---|
| entrega_atraso | 122 | 87.7% | 0.845 | 0.857 |
| produto_errado_ou_faltando | 86 | 87.2% | 0.865 | 0.859 |
| defeito_qualidade | 37 | 51.4% | 0.524 | 0.550 |
| atendimento_vendedor | 16 | 43.8% | 0.500 | 0.364 |
| preco_frete | 5 | 40.0% | 0.333 | 0.400 |
| outros_sem_causa | 54 | 70.4% | 0.750 | 0.730 |

## O universo classificado

- Comentários classificados: 12842 (cobertura de texto entre as avaliações únicas com nota <= 3: 63.6%)
- Com tema (confiança >= 0.30): 10598 · incertos: 2244 (17.5%)

| Tema | Comentários | Participação |
|---|---|---|
| entrega_atraso | 3848 | 30.0% |
| produto_errado_ou_faltando | 3296 | 25.7% |
| defeito_qualidade | 1600 | 12.5% |
| atendimento_vendedor | 373 | 2.9% |
| preco_frete | 132 | 1.0% |
| outros_sem_causa | 1349 | 10.5% |
| incerto | 2244 | 17.5% |

## Limitações (leia antes de citar qualquer número)

- **Viés de seleção:** só entra comentário de quem ESCREVEU texto (a cobertura acima) e deu nota <= 3. Quem avalia sem comentar pode reclamar de outras coisas.
- **Duas classes são sinais direcionais, não medidas firmes:** preco_frete tem só 5 exemplos no conjunto de ouro (F1 OOF 0.400) e atendimento_vendedor tem F1 OOF 0.250 com suporte de 16 (fronteira difusa, baixo volume). Os cruzamentos dessas duas classes são sinais DIRECIONAIS — indicativos, não medidos com precisão. O suplemento só-de-treino elevou o treino final de preco_frete, mas a régua de avaliação continua fina nas duas classes.
- **Consistência do rotulador (Kappa):** re-rotulagem cega de 30 comentários feita em 01/jan/2027, 3 dias após a rotulagem original: concordância de 83,3% (25/30) e Kappa de Cohen de 0,769 (concordância substancial, Landis & Koch). Discordâncias nas fronteiras entrega × produto errado (2), outros × defeito (2) e atendimento (1).
- Os temas são do MODELO vencedor aplicado ao universo; nos cruzamentos entram só os comentários com tema (incertos fora).
