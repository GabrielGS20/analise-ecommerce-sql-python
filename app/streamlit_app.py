"""Fase 5 — Dashboard Streamlit do projeto Olist.

Vitrine interativa do projeto (o ``dashboard.html`` continua
existindo como relatório estático gerado por ``src/analise.py``).

Como rodar (da raiz do projeto, com o ambiente da Fase 5 —
scikit-learn==1.5.2, ver requirements.txt):

    streamlit run app/streamlit_app.py

Fontes de dados (nenhum número de resultado é digitado na mão):

- Visão geral: ``data/processed/agregados_kpis.json``,
  ``atraso_por_estado.csv`` e ``atraso_por_distancia.csv``
  (gerados por ``src/gerar_agregados_app.py``).
- Modelo: ``models/metricas_modelo.json`` (Fase 3).
- Simulador: ``models/modelo_atraso.joblib`` (artefato da Fase 3,
  carregado sem retreinar) + ``data/processed/simulador_defaults.json``.
- Previsão: ``data/processed/demanda_semanal.csv``,
  ``previsao_demanda.csv`` e ``previsao_metricas.json`` (Fase 4).
- Segmentação: ``data/processed/vendedores_segmentados.csv`` (Fase 4).
- Voz do cliente: ``data/processed/voz_metricas.json``,
  ``voz_tema_*.csv`` e ``voz_exemplos.json`` (Fase 8, gerados por
  ``src/classificar_avaliacoes.py`` no ambiente de NLP).

Se um artefato local faltar, a seção mostra uma mensagem clara
dizendo o que rodar para gerá-lo, em vez de um traceback.
"""

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

RAIZ = Path(__file__).resolve().parent.parent
# Só o diretório do app entra no path (uma vez): é onde mora
# ``simulador``. Nada de ``src/`` é importado aqui.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from simulador import prever  # noqa: E402

PROCESSED = RAIZ / "data" / "processed"

st.set_page_config(page_title="Olist — Atraso de Entrega",
                   page_icon="📦", layout="wide")


# ------------------------------------------------------------------
# Cargas (com cache) e tratamento de artefato faltante
# ------------------------------------------------------------------
@st.cache_data
def carregar_json(caminho):
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


@st.cache_data
def carregar_csv(caminho):
    return pd.read_csv(caminho)


@st.cache_resource
def carregar_modelo():
    import joblib
    return joblib.load(RAIZ / "models" / "modelo_atraso.joblib")


def exigir(caminho, como_gerar):
    """Para a seção com mensagem clara se o artefato não existir."""
    if not Path(caminho).exists():
        st.error(
            f"Artefato não encontrado: `{Path(caminho).relative_to(RAIZ)}`. "
            f"Para gerá-lo: {como_gerar}")
        st.stop()


def fmt_int(n):
    return f"{int(round(n)):,}".replace(",", ".")


def fmt_brl(v):
    return (f"R$ {v:,.2f}".replace(",", "X").replace(".", ",")
            .replace("X", "."))


def fmt_pct(v, casas=1):
    return f"{v * 100:.{casas}f}%".replace(".", ",")


# ------------------------------------------------------------------
# Seções
# ------------------------------------------------------------------
def secao_visao_geral():
    st.header("Visão geral")
    exigir(PROCESSED / "agregados_kpis.json",
           "`python src/gerar_agregados_app.py` (com o banco gerado "
           "por `python src/etl.py` e `python src/features.py`)")
    kpis = carregar_json(PROCESSED / "agregados_kpis.json")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Pedidos entregues", fmt_int(kpis["pedidos_entregues"]))
    c2.metric("Receita de itens", fmt_brl(kpis["receita_itens"]))
    c3.metric("Ticket médio", fmt_brl(kpis["ticket_medio"]))
    c4.metric("Taxa de atraso", fmt_pct(kpis["taxa_atraso"], 2))

    st.markdown(
        f"**Atraso derruba a nota; o frete, não.** A nota média do "
        f"cliente é **{kpis['nota_no_prazo']:.2f}** quando o pedido "
        f"chega no prazo e **{kpis['nota_atrasado']:.2f}** quando "
        f"atrasa (avaliação mais recente de cada pedido; "
        f"{fmt_int(kpis['pedidos_avaliados'])} pedidos avaliados). "
        "É essa a justificativa de negócio de prever o atraso: ele é "
        "um prenúncio de insatisfação. (Fase 2 — `output/eda_achados.md`)")

    exigir(PROCESSED / "atraso_por_estado.csv",
           "`python src/gerar_agregados_app.py`")
    estado = carregar_csv(PROCESSED / "atraso_por_estado.csv")
    estado = estado[estado["pedidos"] >= 100].copy()
    estado["taxa_%"] = (estado["taxa_atraso"] * 100).round(2)
    estado = estado.sort_values("taxa_%")
    fig = px.bar(estado, x="taxa_%", y="estado_cliente",
                 orientation="h", hover_data=["pedidos"],
                 labels={"taxa_%": "Taxa de atraso (%)",
                         "estado_cliente": "Estado do cliente"},
                 title="O atraso é geográfico — taxa por estado do "
                       "cliente (mín. 100 pedidos)")
    st.plotly_chart(fig, use_container_width=True)
    pior, melhor = estado.iloc[-1], estado.iloc[0]
    st.caption(
        f"De {pior['estado_cliente']} "
        f"({fmt_pct(pior['taxa_atraso'], 2)}) a "
        f"{melhor['estado_cliente']} "
        f"({fmt_pct(melhor['taxa_atraso'], 2)}): o estado de destino "
        "é o sinal mais visível do atraso. Pedidos no mesmo estado "
        f"atrasam {fmt_pct(kpis['taxa_atraso_mesmo_estado'], 2)}; "
        "interestaduais, "
        f"{fmt_pct(kpis['taxa_atraso_interestadual'], 2)}.")

    exigir(PROCESSED / "atraso_por_distancia.csv",
           "`python src/gerar_agregados_app.py`")
    dist = carregar_csv(PROCESSED / "atraso_por_distancia.csv")
    dist["taxa_%"] = (dist["taxa_atraso"] * 100).round(2)
    spearman = kpis["spearman_distancia_atraso"]
    fig2 = px.bar(dist, x="faixa", y="taxa_%", hover_data=["pedidos"],
                  labels={"faixa": "Faixa de distância (km)",
                          "taxa_%": "Taxa de atraso (%)"},
                  title="Distância sobe o risco — mas sozinha é um "
                        "sinal fraco (Spearman "
                        f"{spearman:+.3f})".replace(".", ","))
    st.plotly_chart(fig2, use_container_width=True)
    st.caption(
        f"A taxa vai de {fmt_pct(dist.iloc[0]['taxa_atraso'], 2)} "
        f"na faixa '{dist.iloc[0]['faixa']}' a "
        f"{fmt_pct(dist.iloc[-2]['taxa_atraso'], 2)} na faixa "
        f"'{dist.iloc[-2]['faixa']}', mas a correlação individual "
        "é fraca: distância é um ingrediente do modelo, não a "
        "resposta inteira.")


def _tabela_resultados(resultados):
    tabela = resultados[["modelo", "acuracia", "roc_auc", "pr_auc",
                         "precisao_0.5", "recall_0.5", "f1_0.5",
                         "captura_top10", "captura_top20"]].copy()
    tabela.columns = ["Modelo", "Acurácia", "ROC-AUC", "PR-AUC",
                      "Precisão@0,5", "Recall@0,5", "F1",
                      "Captura top 10%", "Captura top 20%"]
    return tabela.style.format(
        {c: "{:.3f}" for c in tabela.columns[1:7]} |
        {c: "{:.1%}" for c in tabela.columns[7:]})


def secao_modelo():
    st.header("Modelo de previsão de atraso (Fase 3)")
    exigir(RAIZ / "models" / "metricas_modelo.json",
           "`python src/treinar_modelo.py`")
    m = carregar_json(RAIZ / "models" / "metricas_modelo.json")
    div = m["divisao"]
    res_val = pd.DataFrame(m["resultados_validacao"])
    res_teste = pd.DataFrame(m["resultados_teste"])
    melhor = res_teste[res_teste["modelo"]
                       == m["modelo_escolhido"]].iloc[0]
    baseline = res_teste[res_teste["modelo"]
                         == "baseline_sempre_no_prazo"].iloc[0]
    prev_teste = div["teste_positivos"] / div["teste_linhas"]

    st.markdown(
        "Divisão **temporal** estrita em três conjuntos: treino "
        f"({div['treino_periodo']}; {fmt_int(div['treino_linhas'])} "
        f"pedidos, {fmt_int(div['treino_positivos'])} atrasos), "
        f"validação ({div['validacao_periodo']}; "
        f"{fmt_int(div['validacao_linhas'])} pedidos, "
        f"{fmt_int(div['validacao_positivos'])} atrasos) e teste "
        f"({div['teste_ano']}; {fmt_int(div['teste_linhas'])} "
        f"pedidos, {fmt_int(div['teste_positivos'])} atrasos). "
        "Nada foi embaralhado: embaralhar vazaria o futuro para o "
        "treino. E o teste **não escolhe nada**: o modelo foi "
        "selecionado na validação e avaliado no teste uma única "
        "vez, no final (Correções C1/C2).")

    st.subheader("Seleção do modelo — validação "
                 f"({div['validacao_periodo']})")
    st.dataframe(_tabela_resultados(res_val),
                 use_container_width=True, hide_index=True)
    st.caption(
        f"Vencedor: `{m['modelo_escolhido']}` — "
        f"{m['criterio_escolha'].lower()}.")

    st.subheader(f"Avaliação final — teste ({div['teste_ano']}), "
                 "uma única vez")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("ROC-AUC (teste)", f"{melhor['roc_auc']:.3f}")
    c2.metric("PR-AUC (teste)", f"{melhor['pr_auc']:.3f}",
              help="A baseline (prevalência) é "
                   f"{baseline['pr_auc']:.3f}.")
    c3.metric("Captura no top 10% de risco",
              fmt_pct(melhor["captura_top10"]))
    c4.metric("Captura no top 20% de risco",
              fmt_pct(melhor["captura_top20"]))
    st.dataframe(_tabela_resultados(res_teste),
                 use_container_width=True, hide_index=True)

    st.markdown(
        "**Leitura honesta:** a baseline de prever sempre 'não "
        f"atrasa' tem a maior acurácia da tabela "
        f"({baseline['acuracia']:.3f}) — e é inútil, com recall "
        f"zero. Com só {fmt_pct(prev_teste, 1)} de atrasos no "
        "teste, acurácia não mede nada aqui. O modelo escolhido "
        f"(`{m['modelo_escolhido']}`) vale como **fila de "
        "prioridade**: ordenando os pedidos pelo escore, os 10% "
        "de maior risco concentram "
        f"**{fmt_pct(melhor['captura_top10'])} de todos os atrasos "
        "reais** (lift de "
        f"{melhor['lift_top10']:.2f}x sobre o aleatório). Ele não é "
        "um oráculo de pedido individual — é uma ferramenta para a "
        "operação decidir onde olhar primeiro.")

    imp = pd.DataFrame(m["importancia_permutacao"]).head(10)
    principal = m["importancia_permutacao"][0]["feature"]
    imp = imp.sort_values("importancia_pr_auc")
    fig = px.bar(imp, x="importancia_pr_auc", y="feature",
                 orientation="h",
                 labels={"importancia_pr_auc":
                         "Importância (queda de PR-AUC)",
                         "feature": "Variável"},
                 title="O que mais pesa no modelo (permutation "
                       "importance, top 10)")
    st.plotly_chart(fig, use_container_width=True)
    st.caption(
        "Importância calculada na **validação** (mesma disciplina "
        f"da seleção). A variável nº 1 é `{principal}` — a lista "
        "completa está no gráfico.")


PAGAMENTOS = {"credit_card": "Cartão de crédito", "boleto": "Boleto",
              "voucher": "Voucher", "debit_card": "Cartão de débito",
              "sem_pagamento": "Sem pagamento"}
DIAS_SEMANA = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta",
               "Sábado", "Domingo"]


def secao_simulador():
    st.header("Simulador de risco de atraso")
    exigir(RAIZ / "models" / "modelo_atraso.joblib",
           "`python src/treinar_modelo.py`")
    exigir(PROCESSED / "simulador_defaults.json",
           "`python src/gerar_agregados_app.py`")
    defaults = carregar_json(PROCESSED / "simulador_defaults.json")
    med = defaults["medianas_treino"]
    exigir(RAIZ / "models" / "metricas_modelo.json",
           "`python src/treinar_modelo.py`")
    metricas = carregar_json(RAIZ / "models" / "metricas_modelo.json")
    import sklearn
    if sklearn.__version__ != metricas["sklearn_version"]:
        st.warning(
            "O artefato foi serializado com o scikit-learn "
            f"{metricas['sklearn_version']}, mas este ambiente está "
            f"com a {sklearn.__version__} — versões diferentes "
            "podem não conseguir carregar o modelo "
            "(ver requirements.txt).")
    try:
        modelo = carregar_modelo()
    except Exception as e:  # versão de sklearn, artefato corrompido etc.
        st.error(
            "Não consegui carregar o modelo "
            "(`models/modelo_atraso.joblib`): "
            f"`{type(e).__name__}: {e}`. A causa mais comum é a "
            "versão do scikit-learn: o artefato foi serializado com "
            f"a {metricas['sklearn_version']} e exige "
            f"`scikit-learn=={metricas['sklearn_version']}` "
            "(ver requirements.txt).")
        st.stop()

    origem_faixas = ("validação (out–dez/2017)"
                     if defaults["faixas_risco_origem"] == "validacao"
                     else defaults["faixas_risco_origem"])
    st.markdown(
        "Monte um pedido hipotético e veja o escore de risco do "
        "modelo da Fase 3 — o artefato treinado, carregado sem "
        "retreinar. Os valores iniciais são as **medianas do "
        "treino** (o pedido típico até set/2017).")
    st.info(
        "**Como ler o resultado:** o modelo foi treinado com pesos "
        "balanceados, então o percentual exibido é um **escore de "
        "risco relativo, não uma probabilidade calibrada**. A "
        "tradução honesta é a faixa: em cada faixa, mostro a taxa "
        f"real de atraso observada nos pedidos da {origem_faixas} "
        "que caíram nela.")

    # Fora do form de propósito: marcar/desmarcar precisa
    # habilitar/desabilitar os campos de distância na hora.
    nao_sei_dist = st.checkbox(
        "Não sei a distância",
        help="Sem distância, o modelo usa a mediana do treino "
             "(a flag de ausência faz parte do treino).")

    with st.form("simulador"):
        c1, c2, c3 = st.columns(3)
        estado = c1.selectbox(
            "Estado do cliente", defaults["opcoes"]["estado_cliente"],
            index=defaults["opcoes"]["estado_cliente"]
            .index(defaults["modas_treino"]["estado_cliente"]))
        mesmo = c2.selectbox(
            "Vendedor no mesmo estado?",
            [0, 1], index=int(med["mesmo_estado"]),
            format_func=lambda v: "Sim" if v == 1 else "Não")
        prazo = c3.number_input(
            "Prazo prometido (dias)", min_value=1.0, max_value=120.0,
            value=float(round(med["prazo_prometido_dias"])), step=1.0)

        c5, c6 = st.columns(2)
        dist_media = c5.number_input(
            "Distância média (km)", min_value=0.0, max_value=20000.0,
            value=float(round(med["distancia_km_media"])),
            disabled=nao_sei_dist)
        dist_max = c6.number_input(
            "Distância máxima (km)", min_value=0.0, max_value=20000.0,
            value=float(round(med["distancia_km_max"])),
            disabled=nao_sei_dist,
            help="Em pedidos de um vendedor só, média = máxima. "
                 "Acima de 4.500 km o valor é tratado como "
                 "ausente (erro de coordenada, Fase 1).")

        categoria = st.selectbox(
            "Categoria principal",
            defaults["opcoes"]["categoria_principal"],
            index=defaults["opcoes"]["categoria_principal"]
            .index(defaults["modas_treino"]["categoria_principal"]))
        pagamento = st.selectbox(
            "Forma de pagamento",
            defaults["opcoes"]["pagamento_principal"],
            index=defaults["opcoes"]["pagamento_principal"]
            .index(defaults["modas_treino"]["pagamento_principal"]),
            format_func=lambda v: PAGAMENTOS.get(v, v))

        with st.expander("Detalhes do pedido (medianas do treino "
                         "por padrão)"):
            d1, d2, d3 = st.columns(3)
            valor = d1.number_input("Valor total (R$)", min_value=0.01,
                                    value=float(med["valor_total"]),
                                    step=10.0)
            frete = d2.number_input("Frete total (R$)", min_value=0.0,
                                    value=float(med["frete_total"]),
                                    step=1.0)
            qtd_itens = d3.number_input(
                "Qtd. de itens", min_value=1,
                value=int(med["qtd_itens"]), step=1)
            d4, d5, d6 = st.columns(3)
            peso = d4.number_input("Peso total (g)", min_value=1.0,
                                   value=float(med["peso_total_g"]),
                                   step=50.0)
            volume = d5.number_input(
                "Volume total (cm³)", min_value=1.0,
                value=float(med["volume_total_cm3"]), step=500.0)
            parcelas = d6.number_input(
                "Nº de parcelas", min_value=0,
                value=int(med["num_parcelas"]), step=1)
            d7, d8, d9 = st.columns(3)
            qtd_vend = d7.number_input(
                "Qtd. de vendedores", min_value=1,
                value=int(med["qtd_vendedores"]), step=1)
            aprov = d8.number_input(
                "Tempo até aprovação (h)", min_value=0.0,
                value=float(med["tempo_aprovacao_horas"]), step=0.5)
            mes = d9.number_input("Mês da compra", min_value=1,
                                  max_value=12,
                                  value=int(med["mes_compra"]), step=1)
            dia = st.selectbox("Dia da semana da compra",
                               list(range(7)),
                               index=int(med["dia_semana_compra"]),
                               format_func=lambda v: DIAS_SEMANA[v])
        enviado = st.form_submit_button("Calcular risco de atraso")

    if enviado:
        valores = {
            "estado_cliente": estado, "mesmo_estado": int(mesmo),
            "prazo_prometido_dias": float(prazo),
            "categoria_principal": categoria,
            "pagamento_principal": pagamento,
            "valor_total": float(valor), "frete_total": float(frete),
            "qtd_itens": float(qtd_itens),
            "qtd_vendedores": float(qtd_vend),
            "peso_total_g": float(peso),
            "volume_total_cm3": float(volume),
            "tempo_aprovacao_horas": float(aprov),
            "mes_compra": float(mes), "dia_semana_compra": float(dia),
            "num_parcelas": float(parcelas),
            "distancia_km_media": (None if nao_sei_dist
                                   else float(dist_media)),
            "distancia_km_max": (None if nao_sei_dist
                                 else float(dist_max)),
        }
        try:
            r = prever(modelo, valores, defaults)
        except ValueError as e:
            st.error(str(e))
            st.stop()
        prob = r["probabilidade"]
        cores = {"baixo": "green", "moderado": "orange", "alto": "red"}
        st.metric("Escore de risco do modelo", f"{prob:.1%}")
        st.markdown(
            f"### Risco **:{cores[r['faixa']]}[{r['faixa'].upper()}]**")
        st.markdown(
            f"Nos pedidos da {origem_faixas} que caíram nesta faixa, "
            f"**{fmt_pct(r['taxa_real_faixa'])} atrasaram de fato** — "
            f"contra uma taxa média geral de "
            f"{fmt_pct(defaults['prevalencia_geral'], 2)} "
            f"({fmt_pct(defaults['prevalencia_validacao'], 2)} na "
            "validação; "
            f"{fmt_pct(defaults['prevalencia_teste_2018'], 2)} no "
            "teste de 2018). Use o simulador para comparar cenários "
            "(ex.: o mesmo pedido com prazo curto × folgado), que é "
            "onde o ranking do modelo é confiável.")


def secao_previsao():
    st.header("Previsão de demanda semanal (Fase 4)")
    exigir(PROCESSED / "demanda_semanal.csv",
           "`python src/gerar_agregados_app.py`")
    serie = carregar_csv(PROCESSED / "demanda_semanal.csv")
    serie["semana"] = pd.to_datetime(serie["semana"])
    graf = serie[["semana", "pedidos"]].rename(
        columns={"pedidos": "Real"})
    if (PROCESSED / "previsao_demanda.csv").exists():
        prev = carregar_csv(PROCESSED / "previsao_demanda.csv")
        prev["semana"] = pd.to_datetime(prev["semana"])
        graf = pd.concat([graf, prev.rename(
            columns={"previsao": "Previsão"})], ignore_index=True)
    fig = px.line(graf, x="semana", y=["Real", "Previsão"],
                  labels={"semana": "Semana (segunda-feira)",
                          "value": "Pedidos/semana",
                          "variable": "Série"},
                  title="Demanda semanal (jan/2017–ago/2018) e "
                        "previsão de 8 semanas — média móvel de 4 "
                        "semanas")
    st.plotly_chart(fig, use_container_width=True)

    exigir(PROCESSED / "previsao_metricas.json",
           "`python src/gerar_agregados_app.py`")
    met = pd.DataFrame(carregar_json(PROCESSED
                                     / "previsao_metricas.json"))
    met.columns = ["Método", "MAE", "RMSE", "MAPE %"]
    st.subheader("Backtest temporal (12 últimas semanas)")
    st.dataframe(met.style.format({"MAE": "{:.2f}", "RMSE": "{:.2f}",
                                   "MAPE %": "{:.2f}"}),
                 use_container_width=True, hide_index=True)
    st.markdown(
        "A **média móvel de 4 semanas venceu** métodos mais "
        "sofisticados neste backtest (MAPE de 20,14%): o período de "
        "teste começa com um mergulho que a extrapolação de "
        "tendência não acompanha. Sazonalidade anual (52 semanas) "
        "foi tentada e descartada — exige 2 ciclos completos "
        "(104 semanas de treino; há 73).")
    st.warning(
        "**Ressalva:** isto é demonstração de método, não previsão "
        "de negócio. O registro de compras do dataset colapsa a "
        "partir de 23/ago/2018 (artefato da extração), então o "
        "período 'previsto' é justamente onde os dados reais "
        "definham. O valor entregue é o pipeline — recorte "
        "criterioso → backtest temporal → previsão.")


def secao_segmentacao():
    st.header("Segmentação de vendedores (Fase 4)")
    exigir(PROCESSED / "vendedores_segmentados.csv",
           "notebook `notebooks/04_segmentacao_vendedores.ipynb`")
    v = carregar_csv(PROCESSED / "vendedores_segmentados.csv")
    v["taxa_%"] = (v["taxa_atraso"] * 100).round(1)
    fig = px.scatter(
        v, x="pedidos", y="taxa_%", color="nome_cluster",
        size="receita", hover_name="seller_id",
        labels={"pedidos": "Pedidos entregues",
                "taxa_%": "Taxa de atraso (%)",
                "nome_cluster": "Cluster"},
        title=f"{fmt_int(len(v))} vendedores elegíveis "
              "(≥ 30 pedidos) — volume × atraso, cor = cluster, "
              "tamanho = receita")
    st.plotly_chart(fig, use_container_width=True)

    perfis = (v.groupby("nome_cluster")
                .agg(vendedores=("seller_id", "count"),
                     pedidos_medios=("pedidos", "mean"),
                     receita_media=("receita", "mean"),
                     taxa_atraso_media=("taxa_atraso", "mean"),
                     nota_media=("nota_media", "mean"),
                     ticket_medio=("ticket_medio", "mean"))
                .reset_index()
                .sort_values("vendedores", ascending=False))
    perfis["taxa_atraso_media"] = (perfis["taxa_atraso_media"]
                                   * 100).round(1)
    perfis.columns = ["Cluster", "Vendedores", "Pedidos (média)",
                      "Receita média (R$)", "Atraso médio (%)",
                      "Nota média", "Ticket médio (R$)"]
    st.dataframe(perfis.style.format(
        {"Pedidos (média)": "{:.0f}", "Receita média (R$)": "{:,.0f}",
         "Nota média": "{:.2f}", "Ticket médio (R$)": "{:,.0f}"}),
        use_container_width=True, hide_index=True)
    grupos = (v.groupby("nome_cluster")
                .agg(n=("seller_id", "count"),
                     taxa=("taxa_atraso", "mean"),
                     pedidos_medios=("pedidos", "mean")))
    problema = grupos["taxa"].idxmax()
    eficiente = grupos["taxa"].idxmin()
    media_elegiveis = v["taxa_atraso"].mean()
    st.markdown(
        f"O cluster **'{problema}'** "
        f"({fmt_int(grupos.loc[problema, 'n'])} vendedores) atrasa "
        f"{fmt_pct(grupos.loc[problema, 'taxa'], 1)} — "
        f"{grupos.loc[problema, 'taxa'] / media_elegiveis:.1f}x "
        "a média dos elegíveis — com volume comum "
        f"(~{grupos.loc[problema, 'pedidos_medios']:.0f} pedidos): "
        "é operação, não tamanho, e é onde SLA/capacitação rende "
        "mais. Na outra ponta, os "
        f"**'{eficiente}'** "
        f"({fmt_int(grupos.loc[eficiente, 'n'])}) têm o menor "
        f"atraso ({fmt_pct(grupos.loc[eficiente, 'taxa'], 1)}): "
        "distância sozinha não condena ninguém. A silhueta do "
        "K-Means (k=5) é **baixa**: os clusters são segmentos "
        "úteis de um contínuo, não tipos puros. O valor da "
        "silhueta e os detalhes estão em "
        "`output/segmentacao_resultados.md`.")


TEMAS_VOZ = {
    "entrega_atraso": "Entrega/atraso",
    "produto_errado_ou_faltando": "Produto errado ou faltando",
    "defeito_qualidade": "Defeito/qualidade",
    "atendimento_vendedor": "Atendimento/vendedor",
    "preco_frete": "Preço/frete",
    "outros_sem_causa": "Outros/sem causa",
    "incerto": "Incerto (confiança baixa)",
}


def _pivot_pct(df, linhas, colunas, normalizar_por):
    """Pivot de contagens → % dentro de cada grupo da normalização.

    ``normalizar_por="coluna"``: cada coluna soma 100% (a leitura
    é "dentro deste grupo, como os temas se dividem").
    ``normalizar_por="linha"``: cada linha soma 100%.
    """
    p = (df.pivot_table(index=linhas, columns=colunas,
                        values="comentarios", aggfunc="sum",
                        fill_value=0))
    if normalizar_por == "coluna":
        return p.div(p.sum(axis=0), axis=1) * 100
    return p.div(p.sum(axis=1), axis=0) * 100


def secao_voz_cliente():
    st.header("Voz do cliente — Radar de Insatisfação (Fase 8)")
    exigir(PROCESSED / "voz_metricas.json",
           "`~/venv-nlp/bin/python src/classificar_avaliacoes.py` "
           "(ambiente de NLP — ver README, seção da Fase 8)")
    m = carregar_json(PROCESSED / "voz_metricas.json")
    univ = m["universo"]
    classif = m["classificacao_universo"]
    dist = classif["distribuicao_temas"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Comentários classificados",
              fmt_int(univ["comentarios_classificados"]))
    c2.metric("Cobertura (nota ≤ 3 com texto)",
              fmt_pct(univ["cobertura_texto_nota_ate_3"]))
    c3.metric("Com tema definido",
              fmt_pct(classif["confiantes"]
                      / univ["comentarios_classificados"]))
    c4.metric("Incertos (confiança < "
              f"{m['limiar_confianca']:.2f})",
              fmt_pct(classif["pct_incertos"]))
    lider = max((t for t in dist if t != "incerto"),
                key=lambda t: dist[t]["comentarios"])
    st.markdown(
        f"O tema mais frequente é **{TEMAS_VOZ[lider]}** "
        f"({fmt_pct(dist[lider]['participacao'])} dos comentários "
        "classificados). Os temas vêm de um classificador de NLP "
        f"(`{m['vencedor']}`) escolhido num duelo com conjunto de "
        "ouro rotulado à mão — detalhes no fim da seção.")
    st.warning(
        "**Viés de seleção:** entram só avaliações com nota ≤ 3 de "
        "quem escreveu texto — "
        f"{fmt_int(univ['comentarios_nota_ate_3_com_texto'])} de "
        f"{fmt_int(univ['comentarios_nota_ate_3'])} avaliações "
        "únicas com nota ≤ 3 "
        f"({fmt_pct(univ['cobertura_texto_nota_ate_3'])}). Quem "
        "avalia sem comentar pode reclamar de outras coisas. "
        "Previsões com confiança abaixo do limiar viram a categoria "
        "**incerto** e ficam FORA dos cruzamentos abaixo — nunca "
        "são jogadas em 'outros/sem causa', que é um tema de "
        "verdade (reclamação sem causa identificável).")

    exigir(PROCESSED / "voz_tema_atraso.csv",
           "`~/venv-nlp/bin/python src/classificar_avaliacoes.py`")
    at = carregar_csv(PROCESSED / "voz_tema_atraso.csv")
    at["situacao"] = at["atrasado"].map({0: "No prazo", 1: "Atrasado"})
    pct_at = _pivot_pct(at, "tema", "situacao", "coluna") \
        .reset_index().melt(id_vars="tema", var_name="situacao",
                            value_name="pct")
    pct_at["tema"] = pct_at["tema"].map(TEMAS_VOZ)
    fig = px.bar(pct_at, x="tema", y="pct", color="situacao",
                 barmode="group",
                 labels={"tema": "Tema", "pct": "% dos comentários "
                         "do grupo", "situacao": "Entrega"},
                 title="Tema × atraso — o que explica a nota baixa "
                       "quando NÃO houve atraso?")
    st.plotly_chart(fig, use_container_width=True)
    tab = at.pivot_table(index="tema", columns="situacao",
                         values="comentarios", aggfunc="sum",
                         fill_value=0)
    lider_prazo = tab["No prazo"].idxmax()
    lider_atraso = tab["Atrasado"].idxmax()
    st.markdown(
        "Nos pedidos **atrasados**, o tema líder é "
        f"**{TEMAS_VOZ[lider_atraso]}** — esperado. A resposta da "
        "pergunta central da fase está no outro grupo: nos pedidos "
        "**entregues no prazo**, quem dá nota baixa reclama "
        f"principalmente de **{TEMAS_VOZ[lider_prazo]}** "
        f"({fmt_int(tab.loc[lider_prazo, 'No prazo'])} comentários "
        "com tema). É a insatisfação que o modelo de atraso, "
        "sozinho, não enxerga.")

    exigir(PROCESSED / "voz_tema_nota.csv",
           "`~/venv-nlp/bin/python src/classificar_avaliacoes.py`")
    nt = carregar_csv(PROCESSED / "voz_tema_nota.csv")
    pct_nt = _pivot_pct(nt, "tema", "nota", "coluna") \
        .reset_index().melt(id_vars="tema", var_name="nota",
                            value_name="pct")
    pct_nt["tema"] = pct_nt["tema"].map(TEMAS_VOZ)
    pct_nt["nota"] = "Nota " + pct_nt["nota"].astype(str)
    fig = px.bar(pct_nt, x="tema", y="pct", color="nota",
                 barmode="group",
                 labels={"tema": "Tema", "pct": "% dos comentários "
                         "da nota", "nota": "Avaliação"},
                 title="Tema × nota — a mistura de temas muda com "
                       "a gravidade da nota?")
    st.plotly_chart(fig, use_container_width=True)

    exigir(PROCESSED / "voz_tema_cluster.csv",
           "`~/venv-nlp/bin/python src/classificar_avaliacoes.py`")
    cl = carregar_csv(PROCESSED / "voz_tema_cluster.csv")
    pct_cl = _pivot_pct(cl, "nome_cluster", "tema", "linha")
    pct_cl.columns = [TEMAS_VOZ.get(c, c) for c in pct_cl.columns]
    fig = px.imshow(pct_cl, text_auto=".0f", aspect="auto",
                    labels={"x": "Tema", "y": "Cluster do vendedor",
                            "color": "% no cluster"},
                    title="Tema × cluster de vendedor (% dos "
                          "comentários com tema de cada cluster — "
                          "só vendedores segmentados na Fase 4)")
    st.plotly_chart(fig, use_container_width=True)

    exigir(PROCESSED / "voz_tema_categoria.csv",
           "`~/venv-nlp/bin/python src/classificar_avaliacoes.py`")
    ct = carregar_csv(PROCESSED / "voz_tema_categoria.csv")
    top_cat = (ct.groupby("categoria_principal")["comentarios"]
               .sum().nlargest(10).index)
    pct_ct = _pivot_pct(ct[ct["categoria_principal"].isin(top_cat)],
                        "categoria_principal", "tema", "linha") \
        .reset_index().melt(id_vars="categoria_principal",
                            var_name="tema", value_name="pct")
    pct_ct["tema"] = pct_ct["tema"].map(TEMAS_VOZ)
    fig = px.bar(pct_ct, x="pct", y="categoria_principal",
                 color="tema", orientation="h",
                 labels={"pct": "% dos comentários com tema da "
                         "categoria",
                         "categoria_principal": "Categoria",
                         "tema": "Tema"},
                 title="Tema × categoria (10 maiores) — cada "
                       "categoria reclama do seu jeito")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Como o classificador foi escolhido (o duelo)")
    linhas_duelo = []
    for nome, d in m["duelo"].items():
        linhas_duelo.append({
            "Candidato": nome + (" ← vencedor"
                                 if nome == m["vencedor"] else ""),
            "Macro-F1 (OOF)": d["macro_f1_oof"],
            "Macro-F1 (folds)": f"{d['macro_f1_folds_media']:.3f} "
                                f"± {d['macro_f1_folds_dp']:.3f}",
            "F1 ponderado (OOF)": d["weighted_f1_oof"],
        })
    tab_duelo = pd.DataFrame(linhas_duelo)
    st.dataframe(tab_duelo.style.format(
        {"Macro-F1 (OOF)": "{:.3f}", "F1 ponderado (OOF)": "{:.3f}"}),
        use_container_width=True, hide_index=True)
    st.markdown(
        "Avaliação no **conjunto de ouro** (comentários rotulados "
        "à mão pelo autor), com validação cruzada **agrupada pelo "
        "texto normalizado**: comentários com o mesmo texto nunca "
        "caem em folds diferentes, senão a métrica inflaria. O "
        "vencedor foi retreinado no ouro + um suplemento de 30 "
        "comentários usado **só no treino** (reforço da classe "
        "rara de preço/frete) — a régua de avaliação é só o ouro.")
    por_classe = m["duelo"][m["vencedor"]]["por_classe"]
    tab_pc = pd.DataFrame(por_classe).T.reset_index() \
        .rename(columns={"index": "Tema"})
    tab_pc["Tema"] = tab_pc["Tema"].map(TEMAS_VOZ)
    st.dataframe(
        tab_pc.style.format({"f1": "{:.3f}", "precisao": "{:.3f}",
                             "recall": "{:.3f}", "suporte": "{:.0f}"}),
        use_container_width=True, hide_index=True)
    if m.get("aviso_fragilidade"):
        st.warning("**Classes frágeis (sinais direcionais):** "
                   + m["aviso_fragilidade"])
    else:
        suporte_pf = m["suporte_ouro_por_tema"]["preco_frete"]
        if suporte_pf < 20:
            st.warning(
                f"**Preço/frete é a classe frágil:** só {suporte_pf} "
                "exemplos no conjunto de ouro. O F1 dela (acima) tem "
                "incerteza grande — leia os números dessa classe como "
                "indicativos, não como medidos.")

    if "metricas_seletivas" in m:
        sel = m["metricas_seletivas"]
        st.markdown(
            f"**Com abstenção (limiar {sel['limiar']:.2f}) — "
            "métricas seletivas por classe (OOF no ouro):** "
            "cobertura da classe é quanto dela o radar aceita "
            "opinar; precisão seletiva é, quando ele opina naquela "
            "classe, com que frequência acerta.")
        tab_sel = pd.DataFrame(sel["por_classe"]).T \
            .reset_index().rename(columns={"index": "Tema"})
        tab_sel["Tema"] = tab_sel["Tema"].map(TEMAS_VOZ)
        st.dataframe(
            tab_sel.style.format(
                {"cobertura_classe": "{:.1%}",
                 "precisao_seletiva": "{:.3f}",
                 "recall_condicional": "{:.3f}",
                 "f1_condicional": "{:.3f}",
                 "suporte": "{:.0f}"}),
            use_container_width=True, hide_index=True)

    if "curva_limiares" in m:
        st.markdown(
            "**A curva que escolheu o limiar** (Macro-F1 dos "
            "confiantes sempre na régua fixa das 6 classes — "
            "classe ausente do subconjunto conta F1 = 0; a "
            "convenção padrão do sklearn inflou uma medição "
            "inicial desta fase, documentada no relatório):")
        linhas_curva = []
        for ponto in m["curva_limiares"]:
            linhas_curva.append({
                "Limiar": ("sem limiar" if ponto["limiar"] is None
                           else f"{ponto['limiar']:.2f}"),
                "Cobertura (OOF)": ponto["cobertura_oof"],
                "Macro-F1 confiantes": ponto["macro_f1_confiantes"],
                "Classes presentes": ponto["classes_presentes"],
                "Incerto no universo": ponto["pct_incerto_universo"],
            })
        tab_curva = pd.DataFrame(linhas_curva)
        st.dataframe(
            tab_curva.style.format(
                {"Cobertura (OOF)": "{:.1%}",
                 "Macro-F1 confiantes": "{:.3f}",
                 "Incerto no universo": "{:.1%}"}),
            use_container_width=True, hide_index=True)
        st.markdown(
            f"O limiar em uso é **{m['limiar_confianca']:.2f}**: "
            "o pico da curva, com as 6 classes presentes entre os "
            "confiantes. Em 0,40 a cobertura desaba e "
            "`atendimento_vendedor` some do subconjunto — limiar "
            "maior não é sinônimo de mais rigor.")

    exigir(PROCESSED / "voz_exemplos.json",
           "`~/venv-nlp/bin/python src/classificar_avaliacoes.py`")
    exemplos = carregar_json(PROCESSED / "voz_exemplos.json")
    st.subheader("Exemplos reais por tema (PII mascarada)")
    temas_com_exemplo = [t for t in exemplos if exemplos[t]]
    escolha = st.selectbox(
        "Tema", temas_com_exemplo,
        format_func=lambda t: TEMAS_VOZ.get(t, t))
    for ex in exemplos[escolha]:
        st.markdown(f"> {ex['texto']}")
        st.caption(f"Confiança do modelo: {ex['confianca']:.0%} · "
                   f"nota do cliente: {ex['nota']}")


SECOES = {
    "Visão geral": secao_visao_geral,
    "Modelo de atraso": secao_modelo,
    "Simulador": secao_simulador,
    "Previsão de demanda": secao_previsao,
    "Segmentação de vendedores": secao_segmentacao,
    "Voz do cliente": secao_voz_cliente,
}

st.sidebar.title("📦 Olist — Ciência de Dados")
st.sidebar.markdown(
    "Evolução do projeto de análise para ciência de dados: "
    "EDA (Fase 2), modelo de atraso (Fase 3), previsão e "
    "segmentação (Fase 4), este dashboard (Fase 5) e o radar de "
    "insatisfação nos comentários (Fase 8).")
escolha = st.sidebar.radio("Seção", list(SECOES))
st.title("Olist — do dado ao modelo de atraso")
SECOES[escolha]()
