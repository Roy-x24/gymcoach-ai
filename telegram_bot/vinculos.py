"""Códigos de un solo uso para vincular un chat de Telegram con un socio.

El socio pide un código en la web (sesión iniciada) y lo envía al bot (`/start CODIGO`
desde el enlace, o `/vincular CODIGO`). Así nadie puede vincular su chat a otra cuenta
sabiendo solo su ID de socio.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin 0/O ni 1/I para dictarlo sin errores
LARGO_CODIGO = 8
VIGENCIA_SEGUNDOS = 10 * 60


@dataclass(frozen=True)
class Codigo:
    """Código emitido."""

    valor: str
    socio_id: int
    expira: float


def normalizar_codigo(texto: str) -> str:
    """Mayúsculas y sin espacios ni guiones."""
    return "".join(c for c in texto.upper() if c.isalnum())


class CodigosVinculo:
    """Almacén en memoria: un código vigente por socio, de un solo uso."""

    def __init__(self, reloj: Callable[[], float] = time.monotonic, vigencia: float = VIGENCIA_SEGUNDOS) -> None:
        """Crea el almacén (reloj inyectable en pruebas)."""
        self._reloj = reloj
        self._vigencia = vigencia
        self._codigos: dict[str, Codigo] = {}

    def _purgar(self) -> None:
        ahora = self._reloj()
        for valor in [v for v, c in self._codigos.items() if c.expira <= ahora]:
            del self._codigos[valor]

    def emitir(self, socio_id: int) -> Codigo:
        """Crea un código nuevo e invalida el anterior del mismo socio."""
        self._purgar()
        for valor in [v for v, c in self._codigos.items() if c.socio_id == socio_id]:
            del self._codigos[valor]
        valor = "".join(secrets.choice(ALFABETO) for _ in range(LARGO_CODIGO))
        codigo = Codigo(valor, socio_id, self._reloj() + self._vigencia)
        self._codigos[valor] = codigo
        return codigo

    def canjear(self, texto: str) -> int | None:
        """Devuelve el socio del código (y lo consume) o `None` si no es válido."""
        self._purgar()
        codigo = self._codigos.pop(normalizar_codigo(texto), None)
        return codigo.socio_id if codigo else None
