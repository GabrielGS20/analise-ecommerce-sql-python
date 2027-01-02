"""Teste de fumaça do SQL analítico em SQLite em memória (backlog Gemini, item 2).

Hermético como o resto da suíte: cria o schema real (``sql/schema.sql``)
num banco ``:memory:`` e popula com dados sintéticos ADVERSARIAIS —
não um punhado de linhas "felizes". Sem o ``data/olist.db`` (~114 MB,
não versionado), o CI não executava NENHUMA das consultas Q1–Q11 /
QA1–QA3: uma query quebrada ou com número errado só apareceria na
máquina de quem tem o banco local.

Casos de borda cobertos (triangulação + revisão do Gemini de
2027-01-02):
- entrega no DIA prometido conta como "no prazo" (régua por data da
  C1: ``date(entrega) > date(estimada)``; inverter p/ ``>=`` quebra);
- avaliação duplicada: empate de ``data_criacao`` desempatado por
  ``data_resposta``/``review_id``, e ``data_criacao`` NULL nunca vence
  — tanto na Q6 (ROW_NUMBER) quanto em
  ``db.carregar_avaliacoes_unicas`` (pandas), que devem concordar;
- mês sem entregas (2017-11) na QA2: a série contínua o inclui com
  receita 0 e a variação do mês seguinte é NULL (``NULLIF``), sem
  crash e sem mês fantasma fora do intervalo;
- pedido com vários itens/vendedores e vários pagamentos: receita
  não duplica e o pedido conta 1x (``COUNT DISTINCT``);
- pedido cancelado com valor alto NÃO entra nas receitas (só
  ``delivered``) e vendedor sem nenhuma entrega não aparece na QA1
  (denominador zero vira ausência de linha, não divisão por zero);
- item sem produto correspondente cai em ``sem_categoria`` (LEFT JOIN);
- datas sempre como texto ISO e valores como REAL, como no banco
  real — o SQLite aceita qualquer tipo, e um teste com ``datetime``
  passaria em memória e quebraria em produção.

Além de "não crashou", há asserts de VALOR calculado à mão (receita
de outubro, ticket, nota do atrasado, nota deduplicada): smoke que
só checa execução deixa passar query que devolve número errado.
"""

import re
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from db import carregar_avaliacoes_unicas

RAIZ = Path(__file__).resolve().parent.parent
SQL_DIR = RAIZ / "sql"


def _ler_consultas(caminho: Path, prefixo: str) -> dict[str, str]:
    """{id: sql} a partir dos blocos ``-- Qn:`` / ``-- QAn:`` do arquivo."""
    texto = caminho.read_text(encoding="utf-8")
    blocos = re.split(rf"^-- ({prefixo}\d+): ", texto, flags=re.MULTILINE)
    consultas = {}
    for i in range(1, len(blocos), 2):
        _, _, corpo = blocos[i + 1].partition("\n")
        sql = "\n".join(
            linha for linha in corpo.splitlines()
            if not linha.strip().startswith("--")
        ).strip().rstrip(";")
        consultas[blocos[i].strip()] = sql
    return consultas


CONSULTAS = _ler_consultas(SQL_DIR / "consultas.sql", "Q")
AVANCADAS = _ler_consultas(SQL_DIR / "consultas_avancadas.sql", "QA")


def _pedido(con, oid, customer, status, compra, entrega, estimada):
    con.execute(
        "INSERT INTO pedidos VALUES (?,?,?,?,?,?,?,?)",
        (oid, customer, status, compra, compra, compra, entrega, estimada),
    )


def _item(con, oid, seq, produto, vendedor, preco, frete=10.0):
    con.execute(
        "INSERT INTO itens_pedido VALUES (?,?,?,?,?,?,?)",
        (oid, seq, produto, vendedor, "2017-09-01 00:00:00", preco, frete),
    )


def _pagamento(con, oid, tipo, valor, parcelas=1):
    con.execute(
        "INSERT INTO pagamentos VALUES (?,?,?,?,?)",
        (oid, 1 if tipo == "credit_card" else 2, tipo, parcelas, valor),
    )


def _avaliacao(con, rid, oid, nota, criacao, resposta=None):
    con.execute(
        "INSERT INTO avaliacoes VALUES (?,?,?,?,?,?,?)",
        (rid, oid, nota, None, None, criacao, resposta or criacao),
    )


@pytest.fixture(scope="module")
def con():
    """Banco em memória com o schema real e a massa sintética."""
    conexao = sqlite3.connect(":memory:")
    conexao.executescript((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
    conexao.executemany(
        "INSERT INTO clientes VALUES (?,?,?,?,?)",
        [("cust_sp1", "pessoa_sp", "09790", "São Paulo", "SP"),
         ("cust_sp2", "pessoa_sp", "01310", "São Paulo", "SP"),
         ("cust_am1", "pessoa_am", "69000", "Manaus", "AM")],
    )
    conexao.executemany(
        "INSERT INTO vendedores VALUES (?,?,?,?)",
        [("vend1", "09790", "São Paulo", "SP"),
         ("vend2", "20000", "Rio de Janeiro", "RJ"),
         ("vend_sem_entrega", "90000", "Porto Alegre", "RS")],
    )
    conexao.executemany(
        "INSERT INTO produtos VALUES (?,?,?,?,?,?,?,?)",
        [("prod1", "beleza_saude", "health_beauty", 500, 10, 10, 10, 1),
         ("prod2", "cama_mesa_banho", "bed_bath_table", 900, 20, 10, 10, 1),
         ("prod3", None, None, 100, 5, 5, 5, 0)],
    )
    # Massa de outubro: 100 entregas no prazo de vend1/prod1 p/ cust_sp1.
    # É o volume que destrava os HAVING >= 100/50 (Q7, Q11, QA1, QA3).
    for n in range(100):
        oid = f"o_bulk_{n:03d}"
        _pedido(conexao, oid, "cust_sp1", "delivered",
                "2017-10-05 10:00:00", "2017-10-15 10:00:00",
                "2017-10-20 00:00:00")
        _item(conexao, oid, 1, "prod1", "vend1", 100.0)
        _pagamento(conexao, oid, "credit_card", 100.0)
        _avaliacao(conexao, f"r_bulk_{n:03d}", oid, 5, "2017-10-16 10:00:00")
    # Entrega no DIA prometido (só o horário passa): é "no prazo".
    _pedido(conexao, "o_no_dia", "cust_sp1", "delivered",
            "2017-09-01 10:00:00", "2017-09-10 23:00:00",
            "2017-09-10 08:00:00")
    _item(conexao, "o_no_dia", 1, "prod2", "vend1", 50.0)
    _pagamento(conexao, "o_no_dia", "credit_card", 50.0)
    _avaliacao(conexao, "r_no_dia", "o_no_dia", 4, "2017-09-11 10:00:00")
    # Único atrasado de verdade: nota 2 (âncora da Q6).
    _pedido(conexao, "o_atrasado", "cust_am1", "delivered",
            "2017-09-02 10:00:00", "2017-09-15 10:00:00",
            "2017-09-10 00:00:00")
    _item(conexao, "o_atrasado", 1, "prod2", "vend2", 50.0)
    _pagamento(conexao, "o_atrasado", "boleto", 50.0)
    _avaliacao(conexao, "r_atrasado", "o_atrasado", 2, "2017-09-16 10:00:00")
    # Pedido com avaliações duplicadas (ver docstring): vence a de
    # data_resposta mais recente (nota 5); a de data_criacao NULL, não.
    _pedido(conexao, "o_dup", "cust_sp2", "delivered",
            "2017-09-03 10:00:00", "2017-09-09 10:00:00",
            "2017-09-12 00:00:00")
    _item(conexao, "o_dup", 1, "prod1", "vend1", 80.0)
    _pagamento(conexao, "o_dup", "credit_card", 80.0)
    _avaliacao(conexao, "r_dup_velha", "o_dup", 1, "2017-10-01 10:00:00")
    _avaliacao(conexao, "r_dup_a", "o_dup", 3,
               "2017-10-02 10:00:00", "2017-10-02 10:00:00")
    _avaliacao(conexao, "r_dup_b", "o_dup", 5,
               "2017-10-02 10:00:00", "2017-10-03 10:00:00")
    _avaliacao(conexao, "r_dup_nula", "o_dup", 1, None, None)
    # Vários itens/vendedores e dois meios de pagamento num pedido só.
    _pedido(conexao, "o_multi", "cust_sp1", "delivered",
            "2017-09-04 10:00:00", "2017-09-09 10:00:00",
            "2017-09-12 00:00:00")
    _item(conexao, "o_multi", 1, "prod1", "vend1", 30.0)
    _item(conexao, "o_multi", 2, "prod2", "vend2", 20.0)
    _pagamento(conexao, "o_multi", "credit_card", 30.0)
    _pagamento(conexao, "o_multi", "voucher", 20.0)
    _avaliacao(conexao, "r_multi", "o_multi", 5, "2017-09-10 10:00:00")
    # Item sem produto na tabela: LEFT JOIN -> 'sem_categoria'.
    _pedido(conexao, "o_sem_prod", "cust_sp1", "delivered",
            "2017-09-05 10:00:00", "2017-09-09 10:00:00",
            "2017-09-12 00:00:00")
    _item(conexao, "o_sem_prod", 1, "prod_inexistente", "vend1", 40.0)
    _pagamento(conexao, "o_sem_prod", "credit_card", 40.0)
    _avaliacao(conexao, "r_sem_prod", "o_sem_prod", 5, "2017-09-10 10:00:00")
    # Cancelado com valor absurdo: fora de toda receita 'delivered' e
    # é o único pedido de vend_sem_entrega (QA1 sem denominador).
    _pedido(conexao, "o_cancelado", "cust_sp1", "canceled",
            "2017-09-06 10:00:00", None, "2017-09-12 00:00:00")
    _item(conexao, "o_cancelado", 1, "prod1", "vend_sem_entrega", 9999.0)
    _pagamento(conexao, "o_cancelado", "credit_card", 9999.0)
    # Dezembro isolado: cria o mês vazio de 2017-11 no meio da QA2.
    _pedido(conexao, "o_dez", "cust_sp1", "delivered",
            "2017-12-01 10:00:00", "2017-12-09 10:00:00",
            "2017-12-12 00:00:00")
    _item(conexao, "o_dez", 1, "prod1", "vend1", 200.0)
    _pagamento(conexao, "o_dez", "credit_card", 200.0)
    _avaliacao(conexao, "r_dez", "o_dez", 5, "2017-12-10 10:00:00")
    conexao.commit()
    yield conexao
    conexao.close()


@pytest.fixture(scope="module")
def resultados(con):
    """Executa TODAS as consultas uma vez: se alguma quebrar, falha aqui."""
    saida = {}
    for qid, sql in {**CONSULTAS, **AVANCADAS}.items():
        saida[qid] = pd.read_sql_query(sql, con)
    return saida


def test_todas_as_consultas_existem_e_executam(resultados):
    assert list(CONSULTAS) == [f"Q{n}" for n in range(1, 12)]
    assert list(AVANCADAS) == ["QA1", "QA2", "QA3"]
    assert all(isinstance(df, pd.DataFrame) for df in resultados.values())


def test_q1_receita_de_outubro_eh_so_a_massa(resultados):
    q1 = resultados["Q1"].set_index("mes")
    assert q1.loc["2017-10", "pedidos"] == 100
    assert q1.loc["2017-10", "receita"] == pytest.approx(10000.0)
    assert q1.loc["2017-12", "receita"] == pytest.approx(200.0)
    # O cancelado de R$ 9.999 não vaza para setembro.
    assert q1.loc["2017-09", "receita"] == pytest.approx(270.0)


def test_q2_ticket_medio_de_outubro(resultados):
    q2 = resultados["Q2"].set_index("mes")
    assert q2.loc["2017-10", "ticket_medio"] == pytest.approx(100.0)


def test_q3_item_sem_produto_vira_sem_categoria(resultados):
    q3 = resultados["Q3"].set_index("categoria")
    assert q3.loc["sem_categoria", "receita"] == pytest.approx(40.0)
    assert q3.loc["beleza_saude", "receita"] == pytest.approx(10310.0)


def test_q5_pedido_multi_nao_duplica_nos_pagamentos(resultados):
    q5 = resultados["Q5"].set_index("tipo")
    # credit_card: 100 da massa + no_dia/dup/sem_prod/dez/multi(30)
    assert q5.loc["credit_card", "pedidos"] == 105
    assert q5.loc["voucher", "pedidos"] == 1
    assert q5.loc["voucher", "valor_total"] == pytest.approx(20.0)


def test_q6_atrasado_eh_so_o_atrasado_e_dup_conta_uma_vez(resultados):
    q6 = resultados["Q6"].set_index("situacao_entrega")
    assert q6.loc["atrasado", "pedidos_avaliados"] == 1
    assert q6.loc["atrasado", "nota_media"] == pytest.approx(2.0)
    # no_prazo: 100 massa + no_dia + dup (1x, nota 5) + multi + sem_prod + dez
    assert q6.loc["no_prazo", "pedidos_avaliados"] == 105
    esperado = (100 * 5 + 4 + 5 + 5 + 5 + 5) / 105
    assert q6.loc["no_prazo", "nota_media"] == pytest.approx(
        round(esperado, 2))


def test_q7_e_q11_so_sp_e_beleza_passam_no_volume_minimo(resultados):
    assert list(resultados["Q7"]["estado"]) == ["SP"]
    q11 = resultados["Q11"]
    assert list(q11["categoria"]) == ["beleza_saude"]
    assert q11.iloc[0]["pedidos"] == 103


def test_q8_pessoa_com_dois_customer_id_eh_recorrente(resultados):
    q8 = resultados["Q8"].iloc[0]
    assert q8["total_pessoas"] == 2
    assert q8["pessoas_com_mais_de_um_pedido"] == 1


def test_q10_cancelado_aparece_mas_nao_domina(resultados):
    q10 = resultados["Q10"].set_index("status")
    assert q10.loc["canceled", "pedidos"] == 1
    assert q10.loc["delivered", "pedidos"] == 106


def test_qa1_vendedor_sem_entrega_some_e_vend1_tem_taxa_zero(resultados):
    qa1 = resultados["QA1"].set_index("seller_id")
    assert "vend_sem_entrega" not in qa1.index
    assert "vend2" not in qa1.index  # só 2 entregas: abaixo do mínimo de 50
    assert qa1.loc["vend1", "pedidos_entregues"] == 105
    assert qa1.loc["vend1", "taxa_atraso_pct"] == pytest.approx(0.0)


def test_qa2_mes_vazio_entra_com_zero_e_variacao_seguinte_eh_nula(resultados):
    qa2 = resultados["QA2"].set_index("mes")
    assert list(qa2.index) == ["2017-09", "2017-10", "2017-11", "2017-12"]
    assert qa2.loc["2017-11", "receita"] == pytest.approx(0.0)
    assert pd.isna(qa2.loc["2017-12", "variacao_pct_mes_anterior"])


def test_qa3_percentis_de_sp_com_volume(resultados):
    qa3 = resultados["QA3"].set_index("estado")
    assert list(qa3.index) == ["SP"]
    assert qa3.loc["SP", "pedidos_entregues"] == 105
    assert qa3.loc["SP", "p50_dias"] == pytest.approx(10.0)


def test_carregar_avaliacoes_unicas_concorda_com_a_q6(con):
    unicas = carregar_avaliacoes_unicas(con).set_index("order_id")
    assert len(unicas) == 106  # 1 por pedido avaliado, dup incluído 1x
    assert unicas.loc["o_dup", "nota"] == 5
    assert unicas.loc["o_dup", "review_id"] == "r_dup_b"
