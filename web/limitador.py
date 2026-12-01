"""Límite de frecuencia en memoria (ventana deslizante), por clave."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable

MAX_CLAVES = 10_000


class LimitadorVentana:
    """Permite como máximo `maximo` eventos por clave dentro de `segundos`.

    Args:
        maximo: Eventos permitidos en la ventana.
        segundos: Duración de la ventana.
        reloj: Fuente de tiempo monotónico (inyectable en pruebas).
    """

    def __init__(
        self, maximo: int, segundos: float, reloj: Callable[[], float] = time.monotonic
    ) -> None:
        """Crea un limitador vacío."""
        self._maximo = maximo
        self._segundos = segundos
        self._reloj = reloj
        self._eventos: dict[str, deque[float]] = {}

    def permitir(self, clave: str) -> bool:
        """Registra un evento y devuelve `False` si la clave superó el límite."""
        ahora = self._reloj()
        eventos = self._eventos.setdefault(clave, deque())
        while eventos and ahora - eventos[0] >= self._segundos:
            eventos.popleft()
        if len(eventos) >= self._maximo:
            return False
        eventos.append(ahora)
        if len(self._eventos) > MAX_CLAVES:
            self._limpiar(ahora)
        return True

    def olvidar(self, clave: str) -> None:
        """Descarta el historial de una clave (p. ej. al cerrar una sesión)."""
        self._eventos.pop(clave, None)

    def _limpiar(self, ahora: float) -> None:
        """Elimina claves sin eventos recientes para acotar la memoria."""
        vacias = [k for k, e in self._eventos.items() if not e or ahora - e[-1] >= self._segundos]
        for clave in vacias:
            del self._eventos[clave]
