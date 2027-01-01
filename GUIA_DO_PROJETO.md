# Guia do projeto — para estudar e defender em entrevista

Explicação curta de cada parte do projeto: o que faz, por que faz e os
conceitos por trás. Leia na ordem.

## 1. A ideia geral (o "pitch" de 30 segundos)

"Peguei os dados públicos de um e-commerce brasileiro de verdade, com quase
100 mil pedidos, carreguei tudo num banco de dados que eu modelei, respondi
perguntas de negócio com SQL e montei um dashboard com os resultados.
O principal achado: pedido que atrasa tem nota média 2,27, contra 4,29 do
pedido que chega no prazo — ou seja, logística é o maior fator de satisfação."

## 2. Os dados (dataset Olist)

- São 9 arquivos CSV de um marketplace real (2016–2018): pedidos, itens,
  pagamentos, avaliações, clientes, produtos, vendedores, geolocalização e
  uma tabela de tradução de categorias.
- Usei 7 deles. A geolocalização (1 milhão de linhas de CEP) ficou de fora
  porque nenhuma pergunta da análise precisava dela — saber **cortar escopo**
  é parte do trabalho.
- Conceito: **dataset público e anonimizado** — nenhum dado pessoal real.

## 3. `sql/schema.sql` — a modelagem

- Define as 7 tabelas com tipos, **chave primária** (identifica cada linha)
  e **chave estrangeira** (liga as tabelas: item → pedido, pedido → cliente).
- Separação em **dimensões** (clientes, produtos, vendedores — "quem/o quê")
  e **fatos** (pedidos, itens, pagamentos, avaliações — "o que aconteceu").
  É o embrião de um modelo dimensional, o mesmo raciocínio de um Data Warehouse.
- **Índices** nas colunas mais usadas em filtros e junções, para as consultas
  rodarem rápido.
- Detalhe: datas ficam em texto ISO (`AAAA-MM-DD`), formato que o SQLite
  entende nas funções de data.

## 4. `src/etl.py` — a carga (ETL)

- **E**xtract: lê os CSVs com Pandas.
- **T**ransform: renomeia as colunas para português, cruza produtos com a
  tabela de tradução de categorias (um `merge`, que é o JOIN do Pandas) e
  seleciona só as colunas úteis.
- **L**oad: executa o `schema.sql` e grava cada DataFrame na sua tabela com
  `to_sql`, na ordem certa (dimensões antes dos fatos, por causa das chaves).
- O banco gerado é o arquivo `data/olist.db` (SQLite: banco inteiro num
  arquivo só, sem servidor — ideal para projeto local).

## 5. `sql/consultas.sql` — as 11 perguntas e respostas

| # | Pergunta | Conceitos SQL |
|---|---|---|
| Q1 | Receita e pedidos por mês | `strftime` para agrupar por mês, `SUM`, `COUNT DISTINCT` |
| Q2 | Ticket médio mensal | divisão de agregados (receita ÷ pedidos) |
| Q3 | Top 10 categorias por receita | `JOIN` com produtos, `LEFT JOIN` p/ não perder itens sem categoria, `LIMIT` |
| Q4 | Receita por estado | `JOIN` em cadeia (pedido → cliente → itens) |
| Q5 | Formas de pagamento (só pedidos entregues) | agregação por tipo; valor médio **por pedido** = `SUM ÷ COUNT(DISTINCT order_id)` — um pedido pode combinar meios, então não é `AVG` por lançamento (Correção C4) |
| Q6 | Nota: no prazo x atrasado | `CASE WHEN` com a régua de data + 1 avaliação por pedido via `ROW_NUMBER` (mesma dedup de `db.carregar_avaliacoes_unicas`) |
| Q7 | Dias médios de entrega por estado | `julianday` para subtrair datas, `HAVING` p/ filtrar grupos |
| Q8 | Clientes recorrentes | **subconsulta** e agrupar por `customer_unique_id` (a pessoa, não o cadastro do pedido) |
| Q9 | Top 10 vendedores | `JOIN` com vendedores, ordenação por receita |
| Q10 | Pedidos por status | percentual com subconsulta escalar no `SELECT` |
| Q11 | Peso do frete por categoria | `SUM(frete)/SUM(preco)` como percentual, `HAVING` p/ exigir volume mínimo (100 pedidos) e não distorcer o ranking |

E as consultas avançadas (`sql/consultas_avancadas.sql`, CTEs e
window functions) foram alinhadas na Correção C4: a QA1 usa a
mesma régua de data da Q6 e ordena pelo `RANK()` (não pela taxa
arredondada, que invertia posições); a QA2 roda sobre a série
mensal **contínua** (mês sem entregas entra com receita 0 via
CTE recursiva, e a variação usa `NULLIF` contra divisão por
zero); a QA3 calcula p50/p90 pelo método **nearest-rank** (a
primeira linha com `rn >= p × total`) — a versão anterior pegava
a linha anterior ao corte e subestimava o percentil.

Pergunta clássica de entrevista: **"por que `customer_unique_id` e não
`customer_id`?"** — porque cada pedido gera um `customer_id` novo; quem
identifica a **pessoa** é o `customer_unique_id`. Sem isso, a recorrência
pareceria zero.

Outra: **"por que a receita considera só pedidos `delivered`?"** — porque
pedido cancelado/não entregue não é venda realizada; somar tudo inflaria
o resultado. Definir a métrica antes de calcular é decisão de negócio.

## 6. `src/analise.py` — automação e dashboard

- Lê o próprio arquivo `consultas.sql` (separa os blocos `-- Qn:` com
  expressão regular), executa cada consulta no banco e guarda os resultados.
- Salva tudo em `output/resumo_resultados.md` — auditoria rápida dos números.
- Gera 7 gráficos com **Plotly** (receita mensal, ticket médio, categorias,
  estados, pagamentos, nota x atraso, tempo de entrega por estado) e monta o
  `dashboard.html` com KPIs no topo. O HTML é **autocontido**: a biblioteca
  do Plotly vai embutida no arquivo, então abre em qualquer navegador,
  sem servidor e sem internet.

## 7. Os 3 achados para citar em entrevista

1. **Logística = satisfação:** nota 4,29 (no prazo) x 2,27 (atrasado).
2. **Concentração geográfica:** SP = 38,3% da receita e entrega em 8,8 dias;
   Amazonas espera 26,4 dias em média.
3. **Retenção fraca:** só 3,12% dos clientes voltam a comprar — o negócio
   vive de aquisição, não de recompra.

## 8. Se perguntarem "o que faria diferente / próximos passos"

- Cruzar preço com frete para falar de **margem**, não só receita.
- Análise de **coorte** para entender a recompra ao longo dos meses.
- Migrar para **PostgreSQL** e agendar a atualização automática do dashboard.

## 9. Fase 1: o que você precisa saber defender

A Fase 1 preparou a base do modelo de previsão de atraso
(`features_pedido`: 96.476 pedidos entregues, 6.535 atrasados
na régua por data da Correção C1).
Quatro decisões são as que um entrevistador técnico vai sondar:

- **O que é vazamento de dados (leakage) — e como foi evitado:**
  leakage é quando o modelo usa, como variável, algo que só existe
  *depois* do resultado que ele tenta prever. Aqui, a nota do
  cliente e a duração real da entrega preveriam o atraso
  perfeitamente — porque são consequência dele. Por isso a tabela
  de features só tem o que era conhecido **antes** da entrega
  (preço, frete, peso, distância, prazo **prometido**...). A data
  de entrega real só serve para montar o alvo `atrasado`. Se
  perguntarem "por que não usou a nota?", essa é a resposta.
- **Por que a geolocalização usa mediana e não média:** o arquivo
  original tem dezenas de coordenadas por CEP (até 1.146), com
  pontos errados. A média é arrastada por esses outliers; a
  mediana não. Bônus: 8 prefixos têm coordenadas fora do Brasil no
  arquivo original — defeito conhecido da base, documentado, que
  afeta só 4 pedidos.
- **Regra de agregação de pedidos com vários vendedores:** um
  pedido pode ter itens de vendedores diferentes (1.278 casos).
  A distância da tabela é a **média** (e o máximo) das distâncias
  de cada vendedor distinto até o cliente, e o "vendedor
  principal" — usado no `mesmo_estado` — é o de maior valor em
  itens. Toda feature precisou de uma regra assim, porque o modelo
  enxerga 1 linha por pedido, não por item.
- **Por que só pedidos entregues:** sem data de entrega real não
  existe alvo (não dá para saber se atrasou). Incluir pedido
  cancelado/em trânsito obrigaria a inventar o rótulo. E o número
  fecha a conta: são 96.478 por status `delivered`, mas 8 não têm
  data de entrega e 6 cancelados têm — 96.478 − 8 + 6 = **96.476**.
  Saber explicar essa diferença de 2 mostra que você conferiu os
  dados em vez de aceitar o primeiro número.

## 10. Fase 2: o que você precisa saber defender

A EDA (`notebooks/01_eda.ipynb`) testou hipóteses sobre o atraso
antes de qualquer modelo. Os 3 achados que importam:

- **O atraso é geográfico — esse é o achado nº 1.** Estado do
  cliente: AL 21,41%, MA 17,43% contra SP 4,49% e PR 4,04%
  (mínimo de 100 pedidos por estado). Mesmo estado
  (vendedor = cliente) atrasa 4,50%; interestadual, 8,05%.
  Se perguntarem "qual o maior fator de atraso?", é a geografia
  da rota — não a categoria do produto (que varia só de 4,24% a
  8,12% e teve a hipótese "produto pesado atrasa mais" refutada).
- **Atraso derruba a nota; frete caro, não.** Nota média 4,29
  (no prazo) x 2,27 (atrasado): queda de 2,02 pontos. A nota por
  faixa de frete/preço é plana (4,20 → 4,11). Essa é a frase de
  negócio da entrevista: "o cliente tolera frete caro; o que ele
  não tolera é atraso — por isso prever atraso é prever
  insatisfação". E a nota entra na EDA só como **desfecho**:
  usá-la como feature do modelo seria leakage (seção 9).
- **Prazo prometido tem relação inversa com o atraso — e você
  sabe explicar por quê.** Prazo até 10 dias atrasa 10,46%;
  prazo > 40 dias, 2,26% (Spearman −0,023). Não é erro: o prazo
  já embute a dificuldade da rota. Prazo folgado raramente
  estoura; prazo curto é promessa agressiva. Entrevistador gosta
  de testar se você decora o sinal ou entende o mecanismo.

E os 3 tratamentos que podem ser sondados:

- **Volumes mínimos (100/estado, 500/categoria):** sem corte,
  um estado com 20 pedidos e 5 atrasos "teria 25%" sem
  significar nada. Taxa sem volume é ruído.
- **Exclusão dos > 4.500 km (só 4 pedidos):** são as
  coordenadas erradas do arquivo original (seção 9). Foram
  excluídos só da análise de distância, contados e declarados —
  dado ruim se documenta e se isola, não se apaga em silêncio.
  Os 476 sem distância (CEP sem geo) saem pela mesma razão:
  não há o que analisar.
- **Avaliação mais recente por pedido:** 547 pedidos têm mais
  de uma avaliação; a última é a que reflete a experiência
  final do cliente. Usar a média ou a primeira misturaria
  momentos diferentes da mesma compra.

Fecho da EDA para a Fase 3: nenhuma correlação individual passa
de |0,07| (a maior é distância, +0,069). Não prometa "acurácia
de 95%": prometa **ranking de risco** — separar os pedidos com
mais chance de atrasar dos demais, combinando os sinais fracos.

## 11. Fase 3: o que você precisa saber defender

> **Nota das Correções C1+C2 (dez/2026):** a definição de
> `atrasado` mudou na C1. Antes a comparação entrega ×
> estimada era por timestamp, e 1.292 pedidos entregues **no
> dia prometido** (depois do horário) contavam como atraso. A
> régua agora é por **data**: atrasado = dia da entrega
> posterior ao dia estimado. Com isso a `features_pedido` tem
> 6.535 atrasados (6,77%), e não mais 7.827 (8,11%). A C1
> também moveu a imputação de `tempo_aprovacao_horas` da
> tabela para dentro do Pipeline (ajustada só no treino) e fez
> o ETL carregar os comentários das avaliações
> (`titulo_comentario`/`mensagem_comentario`) para a futura
> análise de texto. Na C2 o modelo foi **retreinado sobre a
> régua nova, com split em três conjuntos** (treino até
> set/2017, validação out–dez/2017, teste 2018 intocado até a
> avaliação final única) — todos os números desta seção já são
> os novos. Se perguntarem, a resposta é: "a revisão cruzada
> do projeto corrigiu a definição do alvo e separou seleção
> (validação) de avaliação (teste); os números caíram um
> pouco porque pararam de ser otimistas".

O modelo prevê atraso no momento da compra, treinado sobre a
`features_pedido` (`src/treinar_modelo.py`, notebook
`notebooks/02_modelo_atraso.ipynb`). Os pontos que um
entrevistador técnico vai sondar:

- **Por que divisão temporal, e não aleatória?** Porque o uso
  real é treinar no passado e prever o futuro. Embaralhar
  mistura 2018 no treino para "prever" 2017 — vazamento de
  futuro que infla a métrica. A divisão é em **três**
  conjuntos: treino até set/2017 (26.419 pedidos, 3,61% de
  atraso); validação out–dez/2017 (17.279; 8,69%); teste =
  2018 (52.778; 7,73%). A taxa muda muito entre os períodos:
  divisão aleatória esconderia essa mudança de regime, a
  temporal expõe.
- **Por que validação separada do teste?** Porque escolher o
  modelo (e as faixas de risco) olhando o teste contamina o
  teste: ele vira parte do ajuste e a métrica final fica
  otimista. No desenho original era assim; a revisão cruzada
  apontou e a C2 corrigiu: **toda escolha acontece na
  validação** (vencedor, faixas, importância) e o teste é
  avaliado **uma única vez**, no fim, sem retreino. Se
  perguntarem "por que não retreina em treino+validação pra
  aproveitar os dados?", a resposta é: porque aí não sobra
  nenhum conjunto intocado pra medir o resultado — o ganho de
  dados não paga a perda da medida honesta.
- **Por que acurácia não serve aqui?** Com poucos positivos,
  prever "nunca atrasa" acerta 92,3% no teste — e tem recall
  zero. A baseline está nas tabelas justamente para expor
  isso. Acurácia alta em base desbalanceada é armadilha, não
  mérito.
- **O que é PR-AUC (e por que ele escolheu o modelo)?** É a
  área sob a curva precisão × recall varrendo todos os
  limiares. A baseline dela é a prevalência do conjunto
  (0,087 na validação; 0,077 no teste): qualquer modelo
  abaixo disso é pior que o chute. Na validação, o vencedor
  HistGradientBoosting fez 0,128 (a Logística ficou colada,
  0,126 — margem pequena, registrada sem drama); no teste,
  0,122, ~1,6× a baseline. ROC-AUC no teste: 0,628 (0,5 =
  aleatório, 1,0 = perfeito). Os números são menores que os
  do desenho original (PR-AUC 0,172) — régua nova com
  positivos mais difíceis, treino menor e teste sem
  participação na seleção. Número menor e honesto vale mais
  que número maior e vazado.
- **O que o ranking de risco significa pro negócio?** Ordenando
  o teste pela probabilidade prevista, os 10% de maior risco
  concentram 18,7% de todos os atrasos reais (lift 1,87×
  sobre o aleatório); os 20% concentram 31,8%. Uso prático:
  priorizar acompanhamento/expedição desse topo — não bloquear
  pedido individual, porque a precisão no limiar 0,5 é baixa
  (~0,11). O modelo é uma fila de prioridade, não um oráculo.
  As faixas que o simulador mostra são ancoradas na
  **validação**: escore ≤ 0,20 → 5,1% de atraso real;
  0,20–0,50 → 8,0%; > 0,50 → 13,9%.
- **As variáveis que mandam — e a história delas:**
  `distancia_km_media` em 1º na importância por permutação
  (medida na validação), `estado_cliente` em 2º (atraso é
  geográfico: AL 21,41% × SP 4,49%), `prazo_prometido_dias`
  em 3º (é a relação inversa da Fase 2: prazo curto é
  promessa agressiva, prazo folgado já embute a dificuldade
  da rota), depois `frete_total` e `distancia_km_max`.
- **Tratamentos que podem ser sondados:** distância > 4.500 km
  virou ausente (coordenada errada da Fase 1; impossível no
  Brasil) em vez de apagar o pedido; distância ausente tem flag
  própria + mediana do treino; imputação/encoding/escala
  ajustados **só no treino**, dentro do Pipeline — ajustar no
  conjunto todo seria outro vazamento, mais sutil.
- **O detalhe do Random Forest:** recall zero no limiar 0,5
  na validação (as probabilidades dele nunca chegam a 0,5),
  mas ranking razoável (16,2% no top 10%). Mostra que limiar
  padrão é arbitrário e que probabilidade mal calibrada não
  invalida ranking — e que você sabe a diferença.
- **Limitações, sem medo de falar:** ROC-AUC 0,63 é modesto
  porque os sinais individuais são fracos (Fase 2: |correlação|
  ≤ 0,07) e o dataset não tem estoque, transportadora nem
  clima. Quem prometer 95% nesse problema vazou dado. O
  artefato é o Pipeline completo salvo em
  `models/modelo_atraso.joblib` — é ele que a Fase 5 carrega.

## 12. Fase 4: o que você precisa saber defender

A Fase 4 tem duas frentes independentes — previsão de demanda
semanal (`notebooks/03_previsao_demanda.ipynb`) e segmentação
de vendedores (`notebooks/04_segmentacao_vendedores.ipynb`).
Os pontos que um entrevistador técnico vai sondar:

**Previsão de demanda**

- **Por que semanal, e não mensal?** A mensal teria ~25 pontos
  em quase 2 anos — pouco para separar tendência de ruído e
  para reservar teste. A semanal tem 85 pontos úteis. Mesmo
  assim é série curta, e quase toda decisão da frente decorre
  disso.
- **Por que o recorte começa em jan/2017 e termina em
  13/ago/2018?** Porque as pontas são artefato de coleta, não
  demanda: 2016 soma 329 pedidos no ano inteiro (semanas de
  1–2 pedidos), e o fluxo de compras colapsa a partir de
  23/ago/2018 — set–out/2018 têm só 20 pedidos residuais, 19
  cancelados e nenhum entregue. A semana de 20/ago já está
  contaminada pela queda de qui–sex. Recorte: 85 semanas,
  97.891 pedidos (98,4% da base). Se te perguntarem "por que
  não usou a série toda?", é esta a resposta.
- **Por que backtest temporal, e o que é origem única?** Pelo
  mesmo motivo da Fase 3: uso real é treinar no passado e
  prever o futuro. Treino = 73 semanas, teste = as 12 últimas,
  previstas de uma vez a partir do fim do treino (origem
  única). Embaralhar semanas vazaria futuro no treino.
  Limitação assumida: origem única é uma foto; origens
  rolantes dariam robustez extra.
- **Por que a média móvel venceu o Holt-Winters?** Neste
  backtest, não em geral: o treino termina em crescimento e os
  métodos de tendência extrapolam a inclinação; o teste começa
  com um mergulho (1.001 pedidos/semana) antes de disparar
  para ~2.000. A média móvel de 4 semanas, que só olha o nível
  recente, se adapta mais rápido: MAE 286, MAPE 20,1%, contra
  370/22,2% do Holt-Winters com tendência e 574/34,5% da
  ingênua. Métrica em pedidos/semana: MAE/RMSE na unidade do
  problema, MAPE para a leitura percentual.
- **Cadê a sazonalidade anual?** Tentada e descartada com o
  motivo registrado: o statsmodels exige ≥ 2 ciclos completos
  para inicializar a sazonalidade de 52 semanas (104 semanas
  de treino; temos 73). Com ~1,6 ano, "aprender" a Black Friday
  a partir de um único novembro seria vender ruído como
  padrão. A maior semana da série é a de 20/nov/2017 (3.008
  pedidos) — tratada como evento conhecido.
- **A previsão final é de verdade?** É demonstração de método:
  ~1.922 pedidos/semana para as 8 semanas após 13/ago/2018,
  justamente o período em que o registro real definha. O que
  está sendo mostrado é o pipeline (recorte criterioso →
  backtest → previsão), não uma afirmação sobre vendas atuais
  da Olist.

**Segmentação de vendedores**

- **Por que vendedores, e não clientes (RFM)?** Porque a
  recorrência de clientes é de 3,12% (2.997 de 96.096
  compraram mais de uma vez): sem frequência, RFM é partição
  de compradores únicos, sem significado de retenção. Quem
  tem comportamento repetido e acionável pelo marketplace é
  o vendedor.
- **Por que o corte de ≥ 30 pedidos entregues?** Taxa de
  atraso com 4 pedidos é 0%, 25% ou 50% — ruído. O corte deixa
  627 vendedores (21,1% dos que têm algum pedido entregue),
  cobrindo 84,6% dos pedidos e 77,1% da receita entregue: os
  clusters descrevem o núcleo do marketplace, e a cauda
  ocasional fica fora de propósito, documentado.
- **Como o k foi escolhido?** Testando k de 3 a 6 com
  silhueta e inércia: k = 5 tem a maior silhueta (0,201) e a
  inércia ainda cai bem até ele. E a honestidade que vem
  junto: **0,201 é silhueta baixa** — comportamento é um
  contínuo, então os clusters são segmentos úteis para
  priorizar ação, não "tipos puros". Se uma segmentação
  comportamental te mostrar 0,6, desconfie de vazamento.
- **Por que log1p e StandardScaler antes do K-Means?** Porque
  o K-Means mede distância euclidiana: sem padronizar, a
  receita (até R$ 227 mil) esmagaria a taxa de atraso (0 a
  0,34); e sem o log, meia dúzia de vendedores gigantes
  dominaria as distâncias, porque volume e receita são
  extremamente assimétricos (mediana de 7 pedidos entregues,
  máximo de 1.819).
- **O que cada cluster significa (a leitura de negócio):**
  *Locais de ticket baixo e frete pesado* (203): vendem perto
  e barato, atrasam pouco (5,0%) — o problema é o frete comer
  31,5% do preço. *Alto atraso e pior nota* (83): o grupo a
  agir — 15,2% de atraso (2,4x a média) e nota 3,72, com
  volume comum, ou seja, é operação e não tamanho.
  *Interestaduais eficientes* (189): vendem a 756 km em média
  e têm o **menor** atraso (4,1%) — a prova de que distância
  sozinha não condena (a Fase 2 já mostrava correlação fraca).
  *Grandes vendedores* (130): média de 356 pedidos; atraso de
  6,8% que, em volume absoluto, gera a maior parte dos
  atrasos. *Premium de ticket alto* (22): ticket de R$ 716 e
  a maior receita média (R$ 56 mil) — conta-chave.
  (Números da regeneração da Correção C3, com a régua de
  atraso por data; na rodada original o cluster-problema
  tinha 69 vendedores e 17,7% — a leitura de negócio não
  mudou, o grupo só se redesenhou.)
- **Tratamentos sondáveis:** nota é a avaliação mais recente
  por pedido restrita a pedidos de vendedor único — atribuir
  a nota de um pedido multi-vendedor a todos eles misturaria
  responsabilidade (custo: só 1,3% dos pedidos têm mais de um
  vendedor). Desde a Correção C3 essa deduplicação é **uma
  função só** (`db.carregar_avaliacoes_unicas`, com desempate
  determinístico), usada pelo notebook, pelos agregados do
  app e — quando existir — pela análise de comentários da
  Fase 8: é o tipo de preparo que evita três lugares do
  projeto divergirem sobre "qual é a nota deste pedido". Um
  vendedor sem distância média (CEPs sem geo da Fase 1) teve
  a feature imputada pela mediana dos elegíveis, registrado.
  E a nota entra como **retrato** do cluster, não como causa
  de nada.

## 13. Fase 5: o que você precisa saber defender

A Fase 5 é o dashboard Streamlit (`app/streamlit_app.py`) com
o simulador do modelo. É a fase em que o projeto vira produto
— e em que aparecem as perguntas de engenharia, não mais só de
análise:

- **Por que o simulador carrega o artefato em vez de
  retreinar?** Porque é assim que modelo vai para produção: o
  treino é um processo offline, caro e com seed/dados
  congelados; a aplicação só desserializa o Pipeline
  (`models/modelo_atraso.joblib`) e chama `predict_proba`.
  Retreinar a cada clique seria lento, não reproduzível e
  misturaria treino com inferência. O artefato carregado aqui
  reproduz exatamente as métricas da Fase 3 no teste de 2018
  (ROC-AUC 0,628, PR-AUC 0,122, após a Correção C2) — é o
  mesmo modelo, não um primo dele.
- **O percentual do simulador é a probabilidade de atrasar?**
  Não — e saber dizer isso é o ponto alto da defesa. O
  HistGradientBoosting foi treinado com **pesos balanceados**
  (a classe positiva é minoritária), o que desloca os escores
  para cima: o pedido típico (medianas do treino) marca ~26%,
  embora a taxa real de atraso seja 6,77%. O escore é um
  **ranking de risco relativo**, não probabilidade calibrada.
  A tradução honesta é a **faixa de risco**, ancorada numa
  taxa real observada para cada faixa de escore: desde a
  Correção C3 os defaults do app trazem as faixas da
  **validação** calculadas na C2 (baixo ≤ 0,20 → 5,1%;
  moderado → 8,0%; alto > 0,50 → 13,9%), copiadas de
  `models/metricas_modelo.json` pelo gerador de agregados —
  sem carregar o modelo nem rodar `predict_proba` para isso
  (na Fase 5 original a âncora era o teste de 2018: 3,7% →
  8,3% → 16,6%; usar o teste como âncora era parte do
  problema que a C2 corrigiu). Se um entrevistador perguntar
  "como você calibraria?", a resposta é:
  `CalibratedClassifierCV` (Platt/isotônica) ajustado num
  conjunto de calibração posterior ao treino — registrado
  como evolução, não fingido como feito.
- **Como as faixas foram definidas?** Limiares redondos sobre
  o escore (0,20 e 0,50), validados pela taxa empírica de um
  conjunto posterior ao treino: cada faixa tem uma taxa real
  distinta e monotônica, que é o que uma faixa de risco
  precisa entregar. Faixa sem taxa observada atrás é só nome
  bonito. (Na C2 a âncora oficial migrou do teste para a
  validação — usar o teste para isso era parte do problema
  corrigido.)
- **Por que os defaults do formulário são as medianas do
  treino?** Porque o ponto de partida honesto de um simulador
  é o pedido típico (o "caso base"), não um pedido inventado
  para o modelo brilhar. Daí o usuário mexe numa variável por
  vez e vê o efeito — que é o uso real da ferramenta
  (comparar cenários: prazo curto × folgado, perto × longe).
  Cenários de referência (modelo da C2, defaults da C3):
  típico ~27%; fácil (SP, mesmo estado, 30 dias, 100 km)
  ~29%; difícil (AL, interestadual, 7 dias, 2.500 km) ~84%.
- **O simulador valida a entrada?** Desde a Correção C3,
  sim: distância negativa ou infinita, distância máxima
  menor que a média, mais vendedores que itens e valor total
  ≤ 0 levantam `ValueError` com mensagem amigável, que o app
  exibe em vez de prever sobre entrada impossível. Informar
  só a distância média ajusta a máxima para o mesmo valor
  (pedido de um vendedor só). Antes, esses casos ou quebravam
  o modelo ou geravam previsão silenciosamente errada.
- **E o problema de versão do scikit-learn?** O achado de
  engenharia da fase: o artefato foi serializado com o
  **sklearn 1.5.2** (a versão fica gravada no pickle,
  `_sklearn_version`), e as versões 1.6+ removeram a classe
  interna `_RemainderColsList` do `ColumnTransformer` — o
  `joblib.load` quebra com `AttributeError`. Ou seja: **sem
  pin de versão, o modelo salvo não abre no ambiente de
  amanhã**. A correção foi fixar `scikit-learn==1.5.2` no
  `requirements.txt`, com o motivo comentado. A lição geral,
  que vale para qualquer projeto com artefato serializado:
  modelo sem a versão das dependências que o geraram não é
  reproduzível — pickle/joblib não é formato de intercâmbio
  estável entre versões (para isso existiria ONNX/PMML, ao
  custo de não serializar o pré-processamento junto).
- **Por que o app lê CSVs agregados em vez do banco?** O
  banco tem ~114 MB e a `features_pedido` completa não é
  versionada; o app lê agregados leves e versionados em
  `data/processed/` (gerados por
  `src/gerar_agregados_app.py` a partir das fontes de cada
  fase) e o JSON de métricas da Fase 3. Nenhum número de
  resultado é digitado na mão no código do app — se um
  artefato falta, a seção avisa o que rodar para gerá-lo, em
  vez de mostrar traceback.
- **Limitações assumidas:** o app é local (não há deploy
  público nesta fase; o Streamlit Community Cloud exigiria
  subir banco/features ou uma versão só com os agregados e o
  modelo); o simulador usa as definições da Fase 1 para as
  derivadas (`frete_sobre_preco`, `preco_medio_item`) em vez
  de pedir campos redundantes; e a previsão exibida herda a
  ressalva da Fase 4 — o registro de compras colapsa em
  ago/2018, então é demonstração de método.

## 14. Fase 6: o que você precisa saber defender

- **Por que testes herméticos, com fixtures sintéticas?** O
  banco tem ~114 MB e os CSVs brutos vêm do Kaggle — nenhum
  dos dois é versionado, então um teste que dependesse deles
  só rodaria na minha máquina. A suíte monta o que precisa:
  DataFrames de 3 linhas, um CSV de geolocalização de 4 linhas
  e um SQLite temporário com 2 pedidos cujos resultados eu
  calculei à mão. Consequência prática: o mesmo teste roda
  igual no meu computador e no servidor do GitHub Actions —
  que é a definição de um CI que merece confiança. Os 2 testes
  que conferem os números reais das fases (96.476 pedidos,
  6.535 atrasos) existem, mas com `skipif`: rodam localmente
  e são pulados no CI, em vez de fingir cobertura ou quebrar
  o pipeline.
- **O que é o teste de regressão do CEP?** Teste de regressão
  guarda um bug que já aconteceu para ele nunca voltar
  silenciosamente. O bug da Fase 1: o pandas lia o prefixo
  `09790` como número `9790`, a junção com a geo falhava e
  50,6% dos pedidos ficavam sem distância. Hoje há testes
  dedicados da normalização (`9790` → `09790`, inteiro, float
  e texto) e um teste de ponta a ponta com o CEP gravado sem
  zero no banco temporário. Se alguém "limpar" a normalização
  achando que é frescura, a suíte quebra na hora — esse é
  exatamente o trabalho dela.
- **Por que os testes do modelo não fixam o valor do escore?**
  Porque o contrato do modelo não é "o pedido difícil marca
  ~84%"; é "o pedido difícil marca MAIS que o fácil, os
  escores ficam entre 0 e 1 e a entrada tem o schema exato do
  treino". Fixar o número amarraria o teste a um artefato
  específico e ele quebraria em qualquer retreino legítimo —
  viraria ruído, e teste que quebra à toa é teste que a gente
  aprende a ignorar. O que não pode mudar sem querer é a
  ordenação e o schema; é isso que está travado.
- **Por que o CI fixa o Python em 3.12?** Pelo mesmo motivo do
  pin do scikit-learn (Fase 5): reprodutibilidade é uma cadeia
  — a versão do Python limita quais versões de biblioteca
  existem, e o artefato foi serializado num ambiente concreto
  (Python 3.12 + scikit-learn 1.5.2). O workflow roda a suíte
  a cada push e pull request justamente para uma mudança de
  ambiente ou de código quebrar no CI, com log, e não na
  máquina de quem clonou o projeto.
- **O que o Dependabot faz aqui — e qual risco ele mitiga?**
  Ele abre pull requests semanais propondo atualizar as
  dependências do `requirements.txt`. Sozinho, isso seria só
  automação de atualização; combinado com o CI, vira um
  detector: se um scikit-learn novo voltar a não abrir o
  modelo, o PR dele nasce com a suíte vermelha e ninguém faz
  merge no escuro. É a resposta estrutural para o problema da
  Fase 5 — em vez de depender de alguém lembrar do pin, o
  sistema avisa quando uma atualização quebra alguma coisa.
- **E o logging?** Os scripts de `src/` trocaram os `print()` de
  progresso pelo módulo `logging` (um logger por módulo,
  nível INFO, formato com timestamp). Na prática: dá para
  filtrar por nível, redirecionar para arquivo e saber QUANDO
  cada etapa rodou — o mínimo de observabilidade que um
  pipeline de dados precisa quando roda sem ninguém olhando.
  O comportamento dos scripts não mudou; os testes e a
  execução dos scripts leves depois da troca provam isso.

## 15. Fase 8: o que você precisa saber defender

A Fase 8 (Radar de Insatisfação) classifica os comentários de
nota <= 3 em 6 temas com NLP. É a fase em que o projeto sai do
dado estruturado e entra em texto — e a defesa dela é quase
toda sobre MÉTODO, não sobre o algoritmo.

- **Por que um conjunto de ouro rotulado por você?** Porque
  sem régua própria, "o modelo acerta" não significa nada.
  Você sorteou 320 comentários do universo com amostragem
  estratificada (nota × atrasado), escreveu um protocolo de
  rotulagem (definição de cada tema + regra de desempate para
  casos mistos) e rotulou tudo à mão. É esse conjunto que mede
  os modelos — e é trabalho que nenhum modelo pronto substitui.
- **Por que validação cruzada AGRUPADA pelo texto?** A base
  tem comentários repetidos ou quase ("não recebi o produto"
  aparece dezenas de vezes). Num CV comum, o mesmo texto cai
  no treino e no teste e o modelo "acerta" por decoreba — a
  métrica infla. Agrupando pelo texto normalizado
  (`StratifiedGroupKFold`), texto igual fica sempre do mesmo
  lado. Se perguntarem "qual o vazamento clássico de NLP que
  você evitou?", é esse.
- **TF-IDF ganhou de embeddings — isso não é fracasso?** Não:
  é o resultado do duelo, que existia para medir em vez de
  presumir. Macro-F1 OOF: TF-IDF palavras+caracteres 0,577 ×
  embeddings e5-small 0,575 — empate técnico (nos folds,
  0,560 ± 0,053 × 0,561 ± 0,047). Com só 320 exemplos, o
  modelo pré-treinado não abre vantagem; o TF-IDF com n-gramas
  de caracteres ainda é robusto a erro de digitação e flexão
  do português informal. O critério de escolha (Macro-F1 OOF)
  foi declarado ANTES de rodar — e foi seguido mesmo com o
  embeddings sendo o candidato "mais moderno".
- **Por que existe a categoria `incerto` — e por que o
  limiar é 0,30?** Porque forçar um tema em previsão fraca
  contamina todos os cruzamentos. O limiar foi escolhido por
  uma curva cobertura × Macro-F1 dos confiantes medida no
  OOF: 0,30 é o pico (Macro-F1 0,627, cobertura de 77,5% no
  ouro e 82,5% no universo — 17,5% de `incerto`). Se
  perguntarem "por que não 0,40, mais rigoroso?", a resposta
  é o achado mais instrutivo da fase: em 0,40 a cobertura
  desaba para 47,5% e `atendimento_vendedor` SOME do
  subconjunto confiante (0 dos 16 do ouro atingem 0,40) — e
  a primeira versão da medição reportou 0,642 para esse
  limiar porque a convenção padrão do sklearn tira da média
  as classes ausentes do subconjunto. Na régua fixa das 6
  classes (ausente = F1 0), 0,40 vale 0,535: pior que não
  usar limiar nenhum. Moral defensável: "limiar maior" pode
  só apagar a classe fraca da conta — por isso TODA métrica
  com abstenção do projeto usa a régua fixa, travada por
  teste. E `incerto` nunca é jogado em "outros/sem causa":
  esse é um tema real (reclamação sem causa identificável),
  não lixeira.
- **Qual é o viés de seleção — e por que ele não invalida?**
  Só entra quem escreveu texto e deu nota <= 3: 12.842 de
  20.193 avaliações únicas com nota <= 3 (cobertura de
  63,6%). Quem avalia sem comentar pode reclamar de outras
  coisas, então os percentuais descrevem "quem comenta", não
  "quem está insatisfeito". A fase declara isso na aba do app
  e no relatório — viés declarado e delimitado é ciência;
  viés escondido é propaganda.
- **Por que o suplemento de 30 não entra na avaliação?** Ele
  foi pré-filtrado por palavras de preço/frete para reforçar
  a classe rara no treino final (o ouro tinha só 5 exemplos
  de `preco_frete`). Como a seleção dele NÃO foi aleatória,
  avaliar com ele viciaria a régua a favor dessa classe. Ele
  treina; quem mede é só o ouro. Separar "dado de treino" de
  "dado de medição" quando as coletas diferem é o ponto.
- **E a privacidade dos comentários?** O texto cru nunca sai
  do ambiente local: o GitHub recebe só `review_id` +
  `order_id` + rótulo (`rotulos_avaliacoes.csv`), agregados e
  2–3 exemplos por tema com PII mascarada por regex (e-mail,
  CPF/CNPJ, telefone, sequências longas de dígitos viram
  marcadores; preços e datas são preservados porque não são
  PII). As previsões completas ficam num CSV local fora do
  Git. Os exemplos publicados foram relidos um a um antes do
  commit — máscara automática é a primeira linha, não a única.
- **O que os cruzamentos respondem de negócio?** A pergunta
  central era "sem atraso, do que reclamam?": nos pedidos no
  prazo, o tema líder é **produto errado ou faltando** (3.128
  de 7.846 comentários com tema no prazo) — insatisfação sem
  atraso é problema de expedição, não de transporte. E no
  cluster-problema da Fase 4, 40,2% dos comentários com tema
  são de entrega/atraso (contra 35,7% nos demais clusters):
  o grupo ruim é ruim desproporcionalmente em logística,
  com margem menor do que a leitura em 0,40 sugeria (46,3% —
  outro efeito do limiar alto: ele filtrava justamente os
  temas difíceis). São os dois números para citar.
- **Quais as fraquezas honestas da fase?** Três, todas
  documentadas: (1) `atendimento_vendedor` é fraco (F1 0,25 —
  só 16 exemplos no ouro e fronteira difusa com os outros
  temas; no limiar 0,30, a cobertura da classe é de 43,8% e
  a precisão seletiva de 0,500 — quando o radar diz
  "atendimento", acerta metade das vezes); (2) `preco_frete`
  tem F1 0,40 medido sobre suporte de 5 — indicativo, não
  medido com precisão (cobertura de 40,0% e precisão
  seletiva de 0,333 no limiar); (3) a consistência do
  rotulador foi medida na re-rotulagem cega de 30 comentários
  (01/jan/2027, 3 dias depois): Kappa de Cohen de 0,769,
  concordância substancial (83,3% de acordo) — o número que
  fecha a qualidade do conjunto de ouro. As duas primeiras
  classes são tratadas no app
  e no relatório como SINAIS DIRECIONAIS. Saber listar as
  fraquezas com número é o que separa projeto sério de
  vitrine.

## 16. Correções C3–C5: o que você precisa saber defender

O ciclo de correções se fecha em três etapas curtas — a
defesa delas é a defesa do processo (a seção 11 já cobre
C1+C2):

- **C3 — uma régua só, em todo lugar:** os agregados do app,
  a segmentação e o simulador foram regenerados sobre a
  régua por data e o split da C2. O ponto defensável: a
  deduplicação de avaliações virou **uma função compartilhada**
  (`db.carregar_avaliacoes_unicas`) — antes havia cópias
  inline em lugares diferentes, e cópia de regra é divergência
  esperando acontecer. Medido: o desempate novo muda a nota em
  menos de 0,001; toda a diferença (2,57 → 2,27 na nota do
  atrasado) vem da régua, não da dedup. Saber separar "o que
  mudou o número" de "o que só organizou o código" é a
  resposta madura.
- **C4 — o SQL também entrou na régua:** a Q5 (pagamentos)
  contava pedidos não entregues e média por lançamento — o
  total caiu de R$ 16,01 mi para R$ 15,42 mi e o voucher
  subiu de R$ 65,70 para R$ 93,24 **por pedido** (a média por
  lançamento subestimava quem combina meios de pagamento). A
  Q6 ganhou a mesma dedup do restante do projeto e convergiu
  para os mesmos 4,29 × 2,27 dos agregados — duas rotas
  independentes chegando ao mesmo número é validação, não
  coincidência. E a QA3 trocou o percentil "linha anterior ao
  corte" pelo nearest-rank (o p90 de AL subiu de 38,8 para
  40,4 dias — o método antigo subestimava).
- **C5 — faxina com prova de não-regressão:** a chave
  `resultados` (alias pré-C2) saiu do `metricas_modelo.json`;
  o treino foi rodado de novo com a mesma seed e **todas as
  demais chaves saíram idênticas** — remover código morto
  provando que nada mudou é o jeito certo de fechar um ciclo.
  O documento final (`docs/DOCUMENTO_FINAL.md`) ganhou a
  parte das correções e da Fase 8, e README/GUIA passaram por
  um passe de consistência: nenhum número do desenho original
  restou como vigente fora das seções de correção.
- **A frase de fecho do ciclo, se perguntarem "por que os
  números caíram?":** porque três otimismos foram removidos —
  o alvo contava como atraso quem recebeu no dia prometido
  (C1), o teste participava da escolha do modelo (C2) e
  parte das contas lia a régua antiga (C3/C4). Número menor
  medido direito vale mais que número maior medido errado —
  e o projeto documenta o antes × depois em vez de esconder.
