"""Fase 8 — Utilidades de texto dos comentários de avaliação.

Funções pequenas e puras (sem dependência de NLP pesado), usadas
pelo Radar de Insatisfação (``src/classificar_avaliacoes.py``):

- ``concatenar_comentario``: junta título + mensagem da avaliação
  no texto único que o classificador lê — a MESMA regra usada na
  extração da amostra de rotulagem, para o texto de treino ser
  idêntico ao que foi rotulado.
- ``limpar_texto``: limpeza leve para modelagem (minúsculas e
  espaços normalizados; acentos preservados por padrão).
- ``normalizar_para_agrupamento``: normalização forte usada como
  CHAVE DE GRUPO na validação cruzada agrupada — comentários com o
  mesmo texto normalizado nunca caem em folds diferentes (senão o
  modelo decoraria a string exata e a métrica inflaria). É a mesma
  normalização da extração da amostra: reproduz o ``texto_norm``
  dos arquivos de rótulos em 349/350 casos exatos; o único restante
  é um comentário cujo texto é só ``"."``, que normaliza para vazio
  (no CSV de rótulos o campo ficou vazio/NaN — o grupo é o mesmo).
- ``mascarar_pii``: máscara de privacidade aplicada a TODO exemplo
  de comentário antes de ele sair do ambiente local (a aba "Voz do
  cliente" do app mostra exemplos): e-mail, CPF/CNPJ, telefone e
  sequências longas de dígitos viram marcadores, preservando
  preços (``R$ 150,00``), datas (``20/01/2018``) e prazos curtos.
"""

import re
import unicodedata

_RE_PONTUACAO = re.compile(r"[^\w\s]", flags=re.UNICODE)
_RE_ESPACOS = re.compile(r"\s+")

# --- Máscara de PII -------------------------------------------------
_RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_RE_URL = re.compile(r"(?:https?://|www\.)\S+", flags=re.IGNORECASE)
_RE_CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
_RE_CNPJ = re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")
_RE_TELEFONE = re.compile(r"(?:\+?55\s*)?(?:\(\d{2}\)\s*)?\d{4,5}[-\s]\d{4}\b")
_RE_SEQUENCIA = re.compile(r"\d[\d\s.\-/]*\d|\d+")
# Protegidos ANTES da máscara (não são PII): datas e preços.
_RE_DATA = re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b")
_RE_PRECO = re.compile(r"R\$\s*\d[\d.]*,\d{2}")


def concatenar_comentario(titulo, mensagem) -> str:
    """Junta título e mensagem da avaliação em um texto só.

    Entram só as partes que são texto não-vazio (já sem espaços nas
    pontas), unidas por um espaço — a regra exata da extração da
    amostra de rotulagem da Fase 8. Devolve ``""`` quando a
    avaliação não tem texto nenhum.
    """
    partes = [p.strip() for p in (titulo, mensagem)
              if isinstance(p, str) and p.strip()]
    return " ".join(partes)


def limpar_texto(texto: str, remover_acentos: bool = False) -> str:
    """Limpeza leve para modelagem: minúsculas e espaços únicos.

    Quebras de linha e espaços repetidos viram um espaço só. Os
    acentos são PRESERVADOS por padrão (o português dos comentários
    carrega sinal: "não" ≠ "nao" para o modelo de embeddings); com
    ``remover_acentos=True``, devolve a versão sem acentos (útil
    para depuração e para chaves de busca).
    """
    t = (texto or "").lower()
    if remover_acentos:
        t = "".join(
            c for c in unicodedata.normalize("NFKD", t)
            if not unicodedata.combining(c))
    return _RE_ESPACOS.sub(" ", t).strip()


def normalizar_para_agrupamento(texto: str) -> str:
    """Normalização que define o grupo anti-vazamento do CV.

    Minúsculas, pontuação trocada por espaço (``[^\\w\\s]`` com
    UNICODE — os acentos FICAM, porque ``\\w`` os inclui) e espaços
    colapsados. Dois comentários com a mesma saída são tratados
    como o mesmo texto em qualquer divisão treino/validação.
    """
    t = (texto or "").lower()
    t = _RE_PONTUACAO.sub(" ", t)
    return _RE_ESPACOS.sub(" ", t).strip()


def mascarar_pii(texto: str) -> str:
    """Mascara dados pessoais de um comentário antes de exibi-lo.

    E-mail, URL, CPF, CNPJ, telefone e qualquer sequência com 8+
    dígitos viram marcadores (``[e-mail]``, ``[cpf]`` etc.).
    Datas (``dd/mm/aaaa``) e preços (``R$ 1.234,56``) são
    protegidos antes e restaurados depois: não são PII e fazem
    parte do conteúdo legítimo do comentário. Números curtos
    (prazos, quantidades, preços sem "R$") ficam intactos.
    """
    if not texto:
        return ""
    protegidos: list[str] = []

    def proteger(m: re.Match) -> str:
        protegidos.append(m.group(0))
        return f"\x00{len(protegidos) - 1}\x00"

    t = _RE_DATA.sub(proteger, texto)
    t = _RE_PRECO.sub(proteger, t)
    t = _RE_EMAIL.sub("[e-mail]", t)
    t = _RE_URL.sub("[link]", t)
    t = _RE_CPF.sub("[cpf]", t)
    t = _RE_CNPJ.sub("[cnpj]", t)
    t = _RE_TELEFONE.sub("[telefone]", t)

    def mascarar_sequencia(m: re.Match) -> str:
        trecho = m.group(0)
        if sum(c.isdigit() for c in trecho) >= 8:
            return "[número]"
        return trecho

    t = _RE_SEQUENCIA.sub(mascarar_sequencia, t)
    for i, original in enumerate(protegidos):
        t = t.replace(f"\x00{i}\x00", original)
    return t
