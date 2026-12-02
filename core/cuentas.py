"""Cuentas de acceso: correo + contraseña (scrypt) o identidad de Google."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Annotated

from pydantic import StringConstraints

CLAVE_MIN, CLAVE_MAX = 8, 128
_N, _R, _P, _LARGO = 2**14, 8, 1, 32

Correo = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
]
Clave = Annotated[str, StringConstraints(min_length=CLAVE_MIN, max_length=CLAVE_MAX)]


def _derivar(clave: str, sal: bytes) -> bytes:
    return hashlib.scrypt(clave.encode(), salt=sal, n=_N, r=_R, p=_P, dklen=_LARGO)


def cifrar(clave: str) -> str:
    """Hash con sal aleatoria; nunca se guarda la contraseña."""
    sal = secrets.token_bytes(16)
    return f"scrypt${sal.hex()}${_derivar(clave, sal).hex()}"


# Para gastar el mismo tiempo cuando el correo no existe (no revelar qué cuentas hay).
HASH_FALSO = cifrar(secrets.token_urlsafe(16))


def verificar(clave: str, guardado: str | None) -> bool:
    """Compara en tiempo constante. Sin hash (cuenta solo de Google) siempre es falso."""
    esquema, sal, esperado = (guardado or HASH_FALSO).split("$")
    correcto = hmac.compare_digest(_derivar(clave, bytes.fromhex(sal)).hex(), esperado)
    return correcto and guardado is not None and esquema == "scrypt"
