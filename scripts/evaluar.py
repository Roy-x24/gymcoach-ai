"""Evalúa el agente con el modelo de `.env` y datos inventados. No toca la base real.

python -m scripts.evaluar              # todos los casos
python -m scripts.evaluar --minimo 90  # termina con error si el puntaje baja de 90

Con un modelo de pago, cada caso hace varias llamadas y tiene costo: por eso no corre solo.
"""

from __future__ import annotations

import argparse
import asyncio
import tempfile
from pathlib import Path

from agent.evaluacion import Resultado, evaluar, puntaje
from agent.llm.factory import crear_llm
from core.config import get_settings


def _mostrar(r: Resultado) -> None:
    print(f"{'FALLA' if r.fallos else 'bien '}  {r.caso} ({r.segundos:.0f} s)", flush=True)
    if r.fallos:
        print(f"       {'; '.join(r.fallos)}")
        print(f"       respondió: {' '.join(r.respuesta.split())[:160]}")


def main() -> int:
    """Devuelve 1 si el puntaje no llega al mínimo."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--minimo", type=int, default=0)
    minimo = parser.parse_args().minimo
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as carpeta:
        resultados = asyncio.run(evaluar(Path(carpeta), crear_llm(get_settings()), avisar=_mostrar))
    total = puntaje(resultados)
    print(f"\nPuntaje: {total} de 100")
    return int(total < minimo)


if __name__ == "__main__":
    raise SystemExit(main())
