"""Pone correo y contraseña a un socio que ya existía antes de las cuentas.

Uso:  python -m scripts.crear_cuenta --socio 1

La contraseña se escribe sin mostrarse y no se guarda en el historial. Si la dejas vacía,
la cuenta queda lista solo para «Continuar con Google» con ese correo.
"""

from __future__ import annotations

import argparse
from getpass import getpass

from pydantic import TypeAdapter, ValidationError

from core.config import get_settings
from core.cuentas import Clave, Correo, cifrar
from core.repositorio import Repositorio


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socio", type=int, required=True)
    socio_id = parser.parse_args().socio
    repo = Repositorio(get_settings().db_path)
    socio = repo.obtener_socio(socio_id)
    if socio is None:
        print(f"No existe el socio {socio_id}.")
        return 1
    print(f"Cuenta para: {socio.nombre}")
    try:
        correo = TypeAdapter(Correo).validate_python(input("Correo: "))
        clave = getpass("Contraseña (mín. 8; vacía = solo Google): ")
        if clave:
            TypeAdapter(Clave).validate_python(clave)
            if getpass("Repite la contraseña: ") != clave:
                print("Las contraseñas no coinciden.")
                return 1
    except ValidationError:
        print("Correo o contraseña no válidos.")
        return 1
    otra = repo.cuenta_por_correo(correo)
    if otra and otra.socio_id != socio_id:
        print("Ese correo ya lo usa otro socio.")
        return 1
    repo.guardar_cuenta(socio_id, correo, cifrar(clave) if clave else None)
    print("Listo. Ya puedes entrar en la app.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
