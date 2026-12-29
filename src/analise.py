"""
analise.py - Executa as consultas de sql/consultas.sql e gera o dashboard.

Le cada consulta do arquivo consultas.sql (blocos "-- Qn: titulo"),
roda contra o banco data/olist.db, salva um resumo em
output/resumo_resultados.md e monta o dashboard.html (Plotly
autocontido) na raiz do projeto.

Uso:  python src/analise.py   (rode src/etl.py antes)
"""

import logging
import re
import sqlite3
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

BASE_DIR = Path(__file__).resolve().parent.parent
# Caminho do banco centralizado em src/db.py (camada de dados)
from db import DB_PATH, conectar
CONSULTAS_PATH = BASE_DIR / "sql" / "consultas.sql"
OUTPUT_DIR = BASE_DIR / "output"
DASHBOARD_PATH = BASE_DIR / "dashboard.html"

logger = logging.getLogger(__name__)

COR_PRINCIPAL = "#1f6f54"   # verde escuro
COR_DESTAQUE = "#e8a33d"    # laranja


def ler_consultas() -> dict[str, tuple[str, str]]:
    """Le o consultas.sql e devolve {id: (titulo, sql)} na ordem do arquivo."""
    texto = CONSULTAS_PATH.read_text(encoding="utf-8")
    consultas: dict[str, tuple[str, str]] = {}
    # Cada bloco comeca com um cabecalho "-- Qn: titulo"
    blocos = re.split(r"^-- (Q\d+): ", texto, flags=re.MULTILINE)
    # blocos[0] e o cabecalho do arquivo; depois alternam id, resto do bloco
    for i in range(1, len(blocos), 2):
        qid = blocos[i].strip()
        resto = blocos[i + 1]
        titulo, _, corpo = resto.partition("\n")
        # Remove linhas de comentario restantes e espacos
        sql = "\n".join(
            linha for linha in corpo.splitlines()
            if not linha.strip().startswith("--")
        ).strip().rstrip(";")
        consultas[qid] = (titulo.strip(), sql)
    return consultas


def executar(conexao, sql: str) -> pd.DataFrame:
    return pd.read_sql_query(sql, conexao)


def fmt_brl(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ------------------------------------------------------------------
# Graficos
# ------------------------------------------------------------------

def grafico_receita_mensal(df: pd.DataFrame) -> go.Figure:
    fig = px.bar(df, x="mes", y="receita", title="Receita mensal (pedidos entregues)",
                 labels={"mes": "Mês", "receita": "Receita (R$)"},
                 color_discrete_sequence=[COR_PRINCIPAL])
    fig.update_layout(xaxis_tickangle=-45)
    return fig


def grafico_categorias(df: pd.DataFrame) -> go.Figure:
    df = df.sort_values("receita")
    fig = px.bar(df, x="receita", y="categoria", orientation="h",
                 title="Top 10 categorias por receita",
                 labels={"receita": "Receita (R$)", "categoria": "Categoria"},
                 color_discrete_sequence=[COR_PRINCIPAL])
    return fig


def grafico_estados(df: pd.DataFrame) -> go.Figure:
    fig = px.bar(df, x="estado", y="receita",
                 title="Receita por estado do cliente (top 10)",
                 labels={"estado": "Estado", "receita": "Receita (R$)"},
                 color_discrete_sequence=[COR_PRINCIPAL])
    return fig


def grafico_pagamentos(df: pd.DataFrame) -> go.Figure:
    nomes = {"credit_card": "Cartão de crédito", "boleto": "Boleto",
             "voucher": "Voucher", "debit_card": "Cartão de débito",
             "not_defined": "Não definido"}
    df = df.copy()
    df["tipo_pt"] = df["tipo"].map(nomes).fillna(df["tipo"])
    fig = px.pie(df, names="tipo_pt", values="valor_total",
                 title="Participação por forma de pagamento (valor total, pedidos entregues)",
                 color_discrete_sequence=[COR_PRINCIPAL, COR_DESTAQUE,
                                          "#4c9a7d", "#c7d2cc", "#888888"])
    return fig


def grafico_nota_atraso(df: pd.DataFrame) -> go.Figure:
    rotulos = {"no_prazo": "Entrega no prazo", "atrasado": "Entrega atrasada"}
    df = df.copy()
    df["situacao"] = df["situacao_entrega"].map(rotulos)
    fig = px.bar(df, x="situacao", y="nota_media",
                 title="Nota média: entrega no prazo x atrasada",
                 labels={"situacao": "", "nota_media": "Nota média (1 a 5)"},
                 color="situacao",
                 color_discrete_map={"Entrega no prazo": COR_PRINCIPAL,
                                     "Entrega atrasada": "#c0392b"})
    fig.update_layout(showlegend=False, yaxis_range=[0, 5])
    return fig


def grafico_entrega_estado(df: pd.DataFrame) -> go.Figure:
    df = df.sort_values("dias_medios_entrega")
    fig = px.bar(df, x="dias_medios_entrega", y="estado", orientation="h",
                 title="Tempo médio de entrega por estado (dias)",
                 labels={"dias_medios_entrega": "Dias médios", "estado": "Estado"},
                 color_discrete_sequence=[COR_DESTAQUE])
    return fig


def grafico_ticket_mensal(df: pd.DataFrame) -> go.Figure:
    fig = px.line(df, x="mes", y="ticket_medio", markers=True,
                  title="Ticket médio mensal (R$)",
                  labels={"mes": "Mês", "ticket_medio": "Ticket médio (R$)"},
                  color_discrete_sequence=[COR_PRINCIPAL])
    fig.update_layout(xaxis_tickangle=-45)
    return fig


# ------------------------------------------------------------------
# Dashboard
# ------------------------------------------------------------------

def montar_dashboard(resultados: dict[str, pd.DataFrame],
                     consultas: dict[str, tuple[str, str]]) -> str:
    """Monta o HTML autocontido do dashboard (plotly.js embutido 1 vez)."""
    q1 = resultados["Q1"]
    receita_total = q1["receita"].sum()
    total_pedidos = int(q1["pedidos"].sum())
    ticket_geral = receita_total / total_pedidos
    nota = resultados["Q6"].set_index("situacao_entrega")["nota_media"]
    rec = resultados["Q8"].iloc[0]

    cabecalho = f"""
    <header>
      <h1>Análise de E-commerce Brasileiro — Olist</h1>
      <p class="sub">SQL + Python + Plotly &middot; dados públicos de 2016 a 2018
      &middot; gerado por <code>src/analise.py</code></p>
      <div class="kpis">
        <div class="kpi"><span class="valor">{fmt_brl(receita_total)}</span>
          <span class="rotulo">Receita (pedidos entregues)</span></div>
        <div class="kpi"><span class="valor">{total_pedidos}</span>
          <span class="rotulo">Pedidos entregues</span></div>
        <div class="kpi"><span class="valor">{fmt_brl(ticket_geral)}</span>
          <span class="rotulo">Ticket médio</span></div>
        <div class="kpi"><span class="valor">{nota.get('no_prazo', 0):.2f} / {nota.get('atrasado', 0):.2f}</span>
          <span class="rotulo">Nota média: no prazo / atrasado</span></div>
        <div class="kpi"><span class="valor">{rec['pct_recorrentes']:.1f}%</span>
          <span class="rotulo">Clientes com mais de um pedido</span></div>
      </div>
      <p class="nota">Atraso de entrega derruba a satisfação: a nota média cai de
      {nota.get('no_prazo', 0):.2f} (entregas no prazo) para {nota.get('atrasado', 0):.2f}
      (entregas atrasadas). São Paulo concentra a maior parte da receita, enquanto
      estados do Norte e Nordeste registram os maiores tempos médios de entrega.</p>
    </header>
    """

    figuras = [
        grafico_receita_mensal(resultados["Q1"]),
        grafico_ticket_mensal(resultados["Q2"]),
        grafico_categorias(resultados["Q3"]),
        grafico_estados(resultados["Q4"]),
        grafico_pagamentos(resultados["Q5"]),
        grafico_nota_atraso(resultados["Q6"]),
        grafico_entrega_estado(resultados["Q7"]),
    ]

    partes = ["""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>Dashboard — Análise Olist (SQL + Python)</title>
<style>
  body { font-family: 'Segoe UI', Arial, sans-serif; margin: 0; background: #f4f6f5; color: #222; }
  header { background: #123528; color: #fff; padding: 28px 36px; }
  header h1 { margin: 0 0 6px; font-size: 26px; }
  header .sub { opacity: .8; margin: 0 0 18px; }
  .kpis { display: flex; flex-wrap: wrap; gap: 14px; }
  .kpi { background: #1c4a38; border-radius: 10px; padding: 14px 18px; min-width: 170px; }
  .kpi .valor { display: block; font-size: 22px; font-weight: 700; }
  .kpi .rotulo { font-size: 12px; opacity: .85; }
  header .nota { max-width: 900px; line-height: 1.5; margin-top: 16px; }
  main { padding: 24px 36px 40px; display: grid;
         grid-template-columns: repeat(auto-fit, minmax(430px, 1fr)); gap: 20px; }
  .grafico { background: #fff; border-radius: 10px; padding: 10px;
             box-shadow: 0 1px 4px rgba(0,0,0,.08); }
  footer { padding: 0 36px 30px; color: #666; font-size: 13px; }
</style>
</head>
<body>
""", cabecalho, "<main>"]

    for i, fig in enumerate(figuras):
        fig.update_layout(margin=dict(l=50, r=20, t=50, b=50), height=360,
                          paper_bgcolor="white", plot_bgcolor="white")
        # O plotly.js vai embutido apenas no primeiro grafico (arquivo autocontido)
        html_fig = fig.to_html(full_html=False,
                               include_plotlyjs=True if i == 0 else False)
        partes.append(f'<div class="grafico">{html_fig}</div>')

    partes.append("</main>")
    partes.append(
        "<footer>Fonte: Brazilian E-Commerce Public Dataset by Olist (Kaggle). "
        "Receita = soma do valor dos itens, sem frete, apenas pedidos entregues. "
        "Detalhes das consultas em <code>sql/consultas.sql</code>.</footer>"
        "</body></html>"
    )
    return "\n".join(partes)


# ------------------------------------------------------------------
# Resumo em Markdown
# ------------------------------------------------------------------

def df_para_markdown(df: pd.DataFrame) -> str:
    """Converte um DataFrame em tabela Markdown (sem dependencias extras)."""
    colunas = [str(c) for c in df.columns]
    linhas = ["| " + " | ".join(colunas) + " |",
              "|" + "|".join(" --- " for _ in colunas) + "|"]
    for _, linha in df.iterrows():
        valores = [str(v).replace("|", "/") for v in linha]
        linhas.append("| " + " | ".join(valores) + " |")
    return "\n".join(linhas)


def salvar_resumo(resultados: dict[str, pd.DataFrame],
                  consultas: dict[str, tuple[str, str]]) -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    linhas = ["# Resumo dos resultados das consultas", ""]
    for qid, (titulo, _sql) in consultas.items():
        df = resultados[qid]
        linhas.append(f"## {qid} — {titulo}")
        linhas.append("")
        linhas.append(df_para_markdown(df))
        linhas.append("")
    (OUTPUT_DIR / "resumo_resultados.md").write_text(
        "\n".join(linhas), encoding="utf-8")


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            "Banco nao encontrado. Rode antes: python src/etl.py")

    consultas = ler_consultas()
    logger.info(f"{len(consultas)} consultas encontradas em consultas.sql")

    conexao = conectar()
    resultados: dict[str, pd.DataFrame] = {}
    for qid, (titulo, sql) in consultas.items():
        df = executar(conexao, sql)
        resultados[qid] = df
        logger.info(f"{qid} {titulo:<55} {len(df):>3} linhas")
    conexao.close()

    salvar_resumo(resultados, consultas)
    html = montar_dashboard(resultados, consultas)
    DASHBOARD_PATH.write_text(html, encoding="utf-8")
    tamanho_mb = DASHBOARD_PATH.stat().st_size / 1_000_000
    logger.info(f"Dashboard gerado: {DASHBOARD_PATH} ({tamanho_mb:.1f} MB)")
    logger.info(f"Resumo gerado:    {OUTPUT_DIR / 'resumo_resultados.md'}")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
