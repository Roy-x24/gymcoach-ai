"""Copias de seguridad por consola.

    python -m scripts.copias crear
    python -m scripts.copias listar
    python -m scripts.copias restaurar data/copias/<archivo>.zip
"""

from __future__ import annotations

import argparse
from pathlib import Path

from core import copias
from core.config import get_settings
from core.db import init_db
from core.errors import GymCoachError


def main() -> int:
    """Punto de entrada."""
    analizador = argparse.ArgumentParser(description="Copias de seguridad de GymCoach")
    ordenes = analizador.add_subparsers(dest="orden", required=True)
    ordenes.add_parser("crear")
    ordenes.add_parser("listar")
    ordenes.add_parser("restaurar").add_argument("archivo", type=Path)
    datos = analizador.parse_args()
    ruta = get_settings().db_path
    try:
        if datos.orden == "crear":
            print(f"Copia creada: {copias.crear(ruta)}")
        elif datos.orden == "listar":
            print("\n".join(str(c) for c in copias.listar(ruta)) or "Aún no hay copias.")
        else:
            previa = copias.restaurar(datos.archivo, ruta)
            init_db(ruta)  # una copia antigua se pone al día
            print(f"Copia restaurada. El estado anterior quedó en: {previa}")
    except GymCoachError as error:
        print(error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
