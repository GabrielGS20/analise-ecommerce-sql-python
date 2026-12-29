"""Testes da Fase 8 — Radar de Insatisfação (NLP de temas).

Herméticos, como o resto da suíte: nada de banco, de rede ou das
dependências pesadas de NLP. O ``classificar_avaliacoes`` é
importado de propósito NESTE ambiente (sem sentence-transformers/
torch instalados): se o import deles deixar de ser preguiçoso
(lazy), este arquivo inteiro quebra na coleta — é a guarda.
Os artefatos versionados da fase entram só em testes de
integridade com ``skipif`` (rodam onde os arquivos existem).
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import classificar_avaliacoes as ca
import exportar_rotulos as er
import texto

RAIZ = Path(__file__).resolve().parent.parent
PROCESSED = RAIZ / "data" / "processed"


# ------------------------------------------------------------------
# texto.py
# ------------------------------------------------------------------
class TestTexto:
    def test_concatenar_junta_titulo_e_mensagem(self):
        assert texto.concatenar_comentario("Ruim", "veio quebrado") \
            == "Ruim veio quebrado"

    def test_concatenar_ignora_vazios_e_nulos(self):
        assert texto.concatenar_comentario(None, "  só mensagem ") \
            == "só mensagem"
        assert texto.concatenar_comentario("só título", "") == "só título"
        assert texto.concatenar_comentario(None, None) == ""
        assert texto.concatenar_comentario("  ", " ") == ""

    def test_limpar_minusculas_e_espacos(self):
        assert texto.limpar_texto("  Não\nRECEBI\r\n o   produto ") \
            == "não recebi o produto"

    def test_limpar_preserva_acentos_por_padrao(self):
        assert texto.limpar_texto("Não é Péssimo") == "não é péssimo"
        assert texto.limpar_texto("Não é Péssimo",
                                  remover_acentos=True) == "nao e pessimo"

    def test_normalizar_retira_pontuacao_e_mantem_acentos(self):
        # A chave de grupo da extração da amostra mantém os acentos
        # (\w com UNICODE) — este teste fixa esse comportamento.
        assert texto.normalizar_para_agrupamento("Não recebi!!! Nada.") \
            == "não recebi nada"
        assert texto.normalizar_para_agrupamento("É 10, é 10...") \
            == "é 10 é 10"

    def test_normalizar_texto_so_de_pontuacao_vira_vazio(self):
        assert texto.normalizar_para_agrupamento(".") == ""


class TestMascararPii:
    def test_email_e_url(self):
        saida = texto.mascarar_pii(
            "meu email e joao.silva@exemplo.com, vejam www.loja.com/x")
        assert "joao.silva@exemplo.com" not in saida
        assert "[e-mail]" in saida and "[link]" in saida

    def test_cpf_e_cnpj_formatados(self):
        saida = texto.mascarar_pii(
            "cpf 123.456.789-09 e cnpj 12.345.678/0001-95 da loja")
        assert "123.456.789-09" not in saida and "[cpf]" in saida
        assert "12.345.678/0001-95" not in saida and "[cnpj]" in saida

    def test_telefone(self):
        for tel in ("(11) 98765-4321", "11 3456-7890", "+55 21 99876-5432"):
            saida = texto.mascarar_pii(f"me liga no {tel} por favor")
            assert "[telefone]" in saida, tel

    def test_sequencia_longa_de_digitos(self):
        saida = texto.mascarar_pii("pedido 123456789012 nao chegou")
        assert "123456789012" not in saida and "[número]" in saida

    def test_preserva_preco_data_e_prazo(self):
        original = ("paguei R$ 1.234,56 em 20/01/2018, prazo de "
                    "20 dias e nota 1")
        assert texto.mascarar_pii(original) == original

    def test_texto_vazio(self):
        assert texto.mascarar_pii("") == ""


# ------------------------------------------------------------------
# exportar_rotulos.py
# ------------------------------------------------------------------
def _csv_rotulos(tmp_path, nome, linhas):
    caminho = tmp_path / nome
    pd.DataFrame(linhas, columns=["review_id", "order_id", "tema"]) \
        .to_csv(caminho, index=False)
    return caminho


class TestExportarRotulos:
    def test_consolidar_ok(self, tmp_path):
        ouro = er.carregar_rotulos_locais(_csv_rotulos(tmp_path, "o.csv", [
            ("r1", "o1", "entrega_atraso"),
            ("r2", "o2", "preco_frete")]), "ouro")
        sup = er.carregar_rotulos_locais(_csv_rotulos(tmp_path, "s.csv", [
            ("r3", "o3", "preco_frete")]), "suplemento")
        tudo = er.consolidar(ouro, sup)
        assert list(tudo.columns) == ["review_id", "order_id", "tema",
                                      "conjunto"]
        assert len(tudo) == 3
        assert set(tudo["conjunto"]) == {"ouro", "suplemento"}

    def test_tema_invalido_levanta(self, tmp_path):
        with pytest.raises(ValueError, match="canônicas"):
            er.carregar_rotulos_locais(_csv_rotulos(tmp_path, "x.csv", [
                ("r1", "o1", "tema_inventado")]), "ouro")

    def test_review_repetido_levanta(self, tmp_path):
        with pytest.raises(ValueError, match="repetido"):
            er.carregar_rotulos_locais(_csv_rotulos(tmp_path, "x.csv", [
                ("r1", "o1", "entrega_atraso"),
                ("r1", "o2", "defeito_qualidade")]), "ouro")

    def test_pedido_nos_dois_conjuntos_levanta(self, tmp_path):
        ouro = er.carregar_rotulos_locais(_csv_rotulos(tmp_path, "o.csv", [
            ("r1", "o1", "entrega_atraso")]), "ouro")
        sup = er.carregar_rotulos_locais(_csv_rotulos(tmp_path, "s.csv", [
            ("r9", "o1", "preco_frete")]), "suplemento")
        with pytest.raises(ValueError, match="contaminaria"):
            er.consolidar(ouro, sup)


# ------------------------------------------------------------------
# classificar_avaliacoes.py — limiar, vazamento e CV sintético
# ------------------------------------------------------------------
class TestLimiar:
    def test_acima_do_limiar_recebe_tema(self):
        proba = np.zeros(len(ca.TEMAS))
        proba[0] = 0.41
        tema, conf = ca.rotulo_com_limiar(proba, limiar=0.40)
        assert tema == ca.TEMAS[0] and conf == pytest.approx(0.41)

    def test_abaixo_do_limiar_vira_incerto(self):
        proba = np.full(len(ca.TEMAS), 0.9 / len(ca.TEMAS))
        proba[2] = 0.39
        tema, _ = ca.rotulo_com_limiar(proba, limiar=0.40)
        assert tema == ca.INCERTO

    def test_import_nao_puxa_dependencias_de_nlp(self):
        assert "sentence_transformers" not in sys.modules
        assert "torch" not in sys.modules


class TestReguaFixa:
    """Trava a correção do artefato 0,642 × 0,535.

    Caso sintético em miniatura: `atendimento_vendedor` some por
    completo do subconjunto confiante (todos os exemplos dela
    abaixo do limiar). Na régua fixa de 6 classes, ela entra com
    F1 = 0 e o Macro-F1 dos confiantes é 1/6; na convenção padrão
    do sklearn (média sobre as classes presentes no subconjunto),
    o mesmo subconjunto daria 1,0 — foi assim que o 0,40 pareceu
    0,642 quando a régua fixa dava 0,535.
    """

    def _caso(self):
        y = np.array(["entrega_atraso"] * 4
                     + ["atendimento_vendedor"] * 4)
        proba = np.full((8, len(ca.TEMAS)), 0.02)
        i_ent = ca.TEMAS.index("entrega_atraso")
        i_ate = ca.TEMAS.index("atendimento_vendedor")
        proba[:4, i_ent] = 0.90          # confiantes e certos
        proba[4:, i_ate] = 0.30          # classe certa, sem confiança
        proba[4:, i_ent] = 0.25
        return y, proba

    def test_classe_ausente_dos_confiantes_conta_zero(self):
        from sklearn.metrics import f1_score
        y, proba = self._caso()
        macro, cobertura = ca.macro_f1_confiantes(y, proba,
                                                  limiar=0.50)
        assert cobertura == pytest.approx(0.5)
        # subconjunto confiante: 4 de entrega_atraso, todos certos
        # → F1 1,0 nessa classe e 0 nas outras 5 → macro = 1/6
        assert macro == pytest.approx(1 / 6)
        # a convenção antiga, no MESMO subconjunto, daria 1,0
        mascara = proba.max(axis=1) >= 0.50
        pred = np.array([ca.TEMAS[i]
                         for i in proba[mascara].argmax(axis=1)])
        ingenuo = f1_score(y[mascara], pred, average="macro")
        assert ingenuo == pytest.approx(1.0)
        assert macro < ingenuo

    def test_limiar_padrao_eh_030(self):
        assert ca.LIMIAR_CONFIANCA == 0.30
        assert 0.30 in ca.LIMIARES_CURVA

    def test_curva_tem_sem_limiar_e_os_seis_pontos(self):
        y, proba = self._caso()
        curva = ca.curva_limiares(y, proba, proba)
        assert len(curva) == 1 + len(ca.LIMIARES_CURVA)
        assert curva[0]["limiar"] is None
        assert curva[0]["cobertura_oof"] == 1.0
        assert curva[0]["pct_incerto_universo"] == 0.0
        ponto30 = next(p for p in curva if p["limiar"] == 0.30)
        # em 0,30 os 8 exemplos passam (0,90 e 0,30): cobertura 1
        assert ponto30["cobertura_oof"] == pytest.approx(1.0)
        assert ponto30["classes_presentes"] == 2
        ponto50 = next(p for p in curva if p["limiar"] == 0.50)
        assert ponto50["classes_presentes"] == 1
        assert ponto50["macro_f1_confiantes"] == pytest.approx(1 / 6)

    def test_seletivas_cobertura_da_classe_que_some(self):
        y, proba = self._caso()
        sel = ca.metricas_seletivas_por_classe(y, proba, limiar=0.50)
        # atendimento_vendedor: nenhum exemplo confiante
        assert sel["atendimento_vendedor"]["cobertura_classe"] == 0.0
        assert sel["atendimento_vendedor"]["f1_condicional"] == 0.0
        # entrega_atraso: cobertura total e precisão seletiva 1
        assert sel["entrega_atraso"]["cobertura_classe"] == 1.0
        assert sel["entrega_atraso"]["precisao_seletiva"] \
            == pytest.approx(1.0)
        assert set(sel) == set(ca.TEMAS)


class TestVazamento:
    def test_grupo_repetido_dos_dois_lados_levanta(self):
        grupos = np.array(["a", "b", "a", "c"])
        with pytest.raises(AssertionError, match="Vazamento"):
            ca.checar_sem_vazamento(grupos, np.array([0, 1]),
                                    np.array([2, 3]))

    def test_grupos_disjuntos_passam(self):
        grupos = np.array(["a", "b", "c", "d"])
        ca.checar_sem_vazamento(grupos, np.array([0, 1]),
                                np.array([2, 3]))


def _dataset_sintetico():
    """Textos separáveis POR CONSTRUÇÃO: cada classe tem palavras-
    chave exclusivas, repetidas nas frases. São 10 grupos distintos
    por classe; cada grupo tem 4 cópias que só mudam a pontuação
    (o texto normalizado — a chave do grupo — é o mesmo)."""
    chaves = {
        "entrega_atraso": ["atrasou", "prazo", "entrega"],
        "defeito_qualidade": ["quebrado", "defeito", "danificado"],
        "outros_sem_causa": ["péssimo", "horrível", "vergonha"],
    }
    textos, temas = [], []
    for tema, palavras in chaves.items():
        for i in range(10):
            frase = (f"{palavras[i % 3]} {palavras[(i + 1) % 3]} "
                     f"{palavras[i % 3]} caso{i}")
            for sufixo in ("", "!", "!!", "..."):
                textos.append(frase + sufixo)
                temas.append(tema)
    return (np.array([texto.limpar_texto(t) for t in textos]),
            np.array(temas),
            np.array([texto.normalizar_para_agrupamento(t)
                      for t in textos]))


class TestCvSintetico:
    def test_oof_cobre_tudo_e_separa_o_obvio(self):
        X, y, grupos = _dataset_sintetico()
        metricas, proba = ca.avaliar_candidato(
            ca.fabrica_tfidf_palavras, X, y, grupos)
        assert proba.shape == (len(y), len(ca.TEMAS))
        assert np.allclose(proba.sum(axis=1), 1.0)
        # Dataset sintético é separável: o Macro-F1 tem que ser alto
        assert metricas["macro_f1_oof"] > 0.8
        assert set(metricas["por_classe"]) == set(ca.TEMAS)


class TestSelecionarExemplos:
    def test_exemplos_mascarados_e_na_faixa(self):
        df = pd.DataFrame({
            "tema_final": ["entrega_atraso"] * 4,
            "confianca": [0.95, 0.90, 0.85, 0.80],
            "nota": [1, 1, 2, 1],
            "texto": [
                "não recebi nada, meu e-mail é ana@exemplo.com, absurdo",
                "atrasou muito e ninguém me respondeu sobre a entrega",
                "curto",
                "demorou um mês para chegar e o prazo era de dez dias",
            ],
        })
        saida = ca.selecionar_exemplos(df, n=3)
        exemplos = saida["entrega_atraso"]
        textos = [e["texto"] for e in exemplos]
        assert all("ana@exemplo.com" not in t for t in textos)
        assert any("[e-mail]" in t for t in textos)
        assert all(35 <= len(t) <= 260 for t in textos)
        # maior confiança primeiro; o "curto" fica fora pela faixa
        assert exemplos[0]["confianca"] == 0.95
        assert len(exemplos) == 3


# ------------------------------------------------------------------
# Integridade dos artefatos versionados (skipif)
# ------------------------------------------------------------------
@pytest.mark.skipif(not (PROCESSED / "rotulos_avaliacoes.csv").exists(),
                    reason="artefatos da Fase 8 ainda não gerados")
class TestArtefatosVersionados:
    def test_rotulos_sem_texto_e_nas_proporcoes(self):
        rot = pd.read_csv(PROCESSED / "rotulos_avaliacoes.csv")
        assert list(rot.columns) == ["review_id", "order_id", "tema",
                                     "conjunto"]
        proibidas = {"texto", "texto_norm", "titulo_comentario",
                     "mensagem_comentario", "review_comment_title",
                     "review_comment_message"}
        assert not (proibidas & set(rot.columns))
        contagem = rot["conjunto"].value_counts().to_dict()
        assert contagem == {"ouro": 320, "suplemento": 30}
        assert set(rot["tema"]) <= set(ca.TEMAS)

    def test_exemplos_sem_pii_aparente(self):
        caminho = PROCESSED / "voz_exemplos.json"
        if not caminho.exists():
            pytest.skip("voz_exemplos.json ainda não gerado")
        exemplos = json.loads(caminho.read_text(encoding="utf-8"))
        for tema, lista in exemplos.items():
            for ex in lista:
                assert "@" not in ex["texto"], (tema, ex["texto"])
                assert not any(sum(c.isdigit() for c in trecho) >= 8
                               for trecho in ex["texto"].split()), \
                    (tema, ex["texto"])
