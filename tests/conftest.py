"""Configuração compartilhada da suíte de testes (Fase 6).

A suíte é HERMÉTICA por desenho: roda sem o banco ``data/olist.db``
(~114 MB, não versionado) e sem os CSVs brutos do Kaggle, para
passar igual na máquina local e no CI. O que depende de dados
locais fica em ``test_dados_locais.py``, com ``skipif``.

Os módulos do projeto vivem em ``src/`` e ``app/`` sem serem um
pacote instalável, então os dois diretórios entram no ``sys.path``
aqui, uma única vez.
"""

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
for _pasta in (RAIZ / "src", RAIZ / "app"):
    sys.path.insert(0, str(_pasta))


@pytest.fixture(scope="session")
def defaults_simulador():
    """Defaults reais do simulador (medianas/modas do treino, Fase 5)."""
    caminho = RAIZ / "data" / "processed" / "simulador_defaults.json"
    return json.loads(caminho.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def modelo():
    """O artefato treinado da Fase 3, carregado uma vez por sessão.

    Exige o scikit-learn 1.5.2 (o pin do requirements.txt): foi a
    versão que serializou o Pipeline; versões mais novas não
    desserializam o artefato (achado da Fase 5).
    """
    import joblib

    return joblib.load(RAIZ / "models" / "modelo_atraso.joblib")
