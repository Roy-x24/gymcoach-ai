"""Asigna el rol de una cuenta. Solo se hace desde este equipo: la web no permite ascender a nadie.

Uso:  python -m scripts.rol correo@ejemplo.com admin
      python -m scripts.rol correo@ejemplo.com socio
"""

from __future__ import annotations

import argparse

from core.config import get_settings
from core.repositorio import Repositorio


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("correo")
    parser.add_argument("rol", help="admin, socio u otro rol creado en el panel")
    args = parser.parse_args()
    repo = Repositorio(get_settings().db_path)
    if repo.rol(args.rol) is None:
        print("Ese rol no existe. Roles: " + ", ".join(r["nombre"] for r in repo.roles()))
        return 1
    if not repo.cambiar_rol(args.correo, args.rol):
        print("No hay ninguna cuenta con ese correo. Créala primero en la app.")
        return 1
    print(f"Listo: la cuenta ahora es {args.rol}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
