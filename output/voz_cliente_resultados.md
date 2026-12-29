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

## O universo classificado

- Comentários classificados: 12842 (cobertura de texto entre as avaliações únicas com nota <= 3: 63.6%)
- Com tema (confiança >= 0.40): 6726 · incertos: 6116 (47.6%)

| Tema | Comentários | Participação |
|---|---|---|
| entrega_atraso | 2625 | 20.4% |
| produto_errado_ou_faltando | 2192 | 17.1% |
| defeito_qualidade | 879 | 6.8% |
| atendimento_vendedor | 144 | 1.1% |
| preco_frete | 90 | 0.7% |
| outros_sem_causa | 796 | 6.2% |
| incerto | 6116 | 47.6% |

## Limitações (leia antes de citar qualquer número)

- **Viés de seleção:** só entra comentário de quem ESCREVEU texto (a cobertura acima) e deu nota <= 3. Quem avalia sem comentar pode reclamar de outras coisas.
- **`preco_frete` é frágil:** só 5 exemplos no conjunto de ouro (o suplemento só-de-treino elevou o treino final, mas a régua de avaliação continua fina nessa classe).
- **Consistência do rotulador (Kappa):** a re-rotulagem cega de 30 comentários está prevista para 2–3 dias após a rotulagem original; até lá, a concordância intra-rotulador ainda não foi medida.
- Os temas são do MODELO vencedor aplicado ao universo; nos cruzamentos entram só os comentários com tema (incertos fora).
