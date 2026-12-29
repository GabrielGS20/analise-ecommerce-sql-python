"""Teste rápido da lógica do simulador (Fase 5).

Carrega o artefato da Fase 3 e roda três cenários pela mesma
função que o app usa (``simulador.prever``): o pedido típico
(medianas do treino), um cenário "fácil" e um "difícil". O difícil
TEM que sair com escore maior que o fácil — é a sanidade mínima
do simulador.

Exige scikit-learn==1.5.2 (a versão que serializou o artefato).

Uso (da raiz do projeto):
    python app/teste_simulador.py
"""

import json
import sys
from pathlib import Path

import joblib

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from simulador import prever  # noqa: E402


def main():
    defaults = json.loads(
        (RAIZ / "data" / "processed" / "simulador_defaults.json")
        .read_text(encoding="utf-8"))
    modelo = joblib.load(RAIZ / "models" / "modelo_atraso.joblib")
    print(f"Modelo carregado: {type(modelo).__name__} "
          f"(scikit-learn do artefato: 1.5.2)")

    cenarios = {
        "tipico (medianas do treino)": {},
        "facil: SP, mesmo estado, prazo 30d, 100 km": {
            "estado_cliente": "SP", "mesmo_estado": 1,
            "prazo_prometido_dias": 30.0,
            "distancia_km_media": 100.0, "distancia_km_max": 100.0,
        },
        "dificil: AL, interestadual, prazo 7d, 2.500 km": {
            "estado_cliente": "AL", "mesmo_estado": 0,
            "prazo_prometido_dias": 7.0,
            "distancia_km_media": 2500.0, "distancia_km_max": 2500.0,
        },
        "sem distancia informada": {
            "distancia_km_media": None, "distancia_km_max": None,
        },
    }
    resultados = {}
    for nome, valores in cenarios.items():
        r = prever(modelo, valores, defaults)
        resultados[nome] = r["probabilidade"]
        print(f"{nome:>48}: escore = {r['probabilidade']:.1%} "
              f"| faixa {r['faixa']} (taxa real validação: "
              f"{r['taxa_real_faixa']:.1%})")

    facil = resultados["facil: SP, mesmo estado, prazo 30d, 100 km"]
    dificil = resultados["dificil: AL, interestadual, prazo 7d, 2.500 km"]
    assert dificil > facil, "SANIDADE FALHOU: difícil <= fácil"
    print("\nSanidade OK: cenário difícil > cenário fácil.")


if __name__ == "__main__":
    main()
