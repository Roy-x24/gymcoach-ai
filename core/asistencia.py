"""Entrada al gimnasio con un pase temporal de un solo uso.

El pase vive en memoria y solo se guarda su hash. El QR contiene únicamente el código: ni nombre ni
número de socio.
"""

from __future__ import annotations

import hashlib
import secrets
import time
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any

import segno

from core.db import transaccion

ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sin 0/O, 1/I/L
LARGO = 8
VIGENCIA_SEGUNDOS = 120


def _limpiar(codigo: str) -> str:
    return "".join(c for c in codigo.upper() if c in ALFABETO)


def _hash(codigo: str) -> str:
    return hashlib.sha256(codigo.encode()).hexdigest()


class Pases:
    """Emite y canjea pases. Pedir uno nuevo invalida el anterior del mismo socio."""

    def __init__(self, reloj: Callable[[], float] = time.monotonic) -> None:
        self._reloj = reloj
        self._pases: dict[str, tuple[int, float]] = {}

    def emitir(self, socio_id: int) -> str:
        """Código nuevo para el socio."""
        ahora = self._reloj()
        self._pases = {h: p for h, p in self._pases.items() if p[0] != socio_id and p[1] > ahora}
        codigo = "".join(secrets.choice(ALFABETO) for _ in range(LARGO))
        self._pases[_hash(codigo)] = (socio_id, ahora + VIGENCIA_SEGUNDOS)
        return codigo

    def canjear(self, codigo: str) -> int | None:
        """Socio del pase, o `None` si no existe, venció o ya se usó."""
        pase = self._pases.pop(_hash(_limpiar(codigo)), None)
        return pase[0] if pase and pase[1] > self._reloj() else None


def matriz_qr(codigo: str) -> list[str]:
    """Filas del QR como texto de `0` y `1`; el navegador lo dibuja."""
    return ["".join("1" if celda else "0" for celda in fila) for fila in segno.make_qr(codigo, error="m").matrix]


class Asistencias:
    """Entradas registradas, una por socio y día."""

    def __init__(self, ruta: Path | str) -> None:
        self._ruta = ruta

    def registrar(self, socio_id: int, ahora: datetime, por: str) -> tuple[bool, str]:
        """Devuelve si la entrada es nueva y la hora de la primera entrada del día."""
        with transaccion(self._ruta) as c:
            nueva = c.execute(
                "INSERT INTO asistencias (socio_id, fecha, hora, registrada_por) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (socio_id, fecha) DO NOTHING",
                (socio_id, ahora.date().isoformat(), f"{ahora:%H:%M}", por),
            ).rowcount
            hora = c.execute(
                "SELECT hora FROM asistencias WHERE socio_id = ? AND fecha = ?", (socio_id, ahora.date().isoformat())
            ).fetchone()["hora"]
        return bool(nueva), hora

    def del_dia(self, dia: date) -> list[dict[str, Any]]:
        """Entradas de un día, la última primero."""
        with transaccion(self._ruta) as c:
            return [dict(f) for f in c.execute(
                "SELECT s.id AS socio_id, s.nombre, a.hora, a.registrada_por FROM asistencias a "
                "JOIN socios s ON s.id = a.socio_id WHERE a.fecha = ? ORDER BY a.hora DESC, a.rowid DESC",
                (dia.isoformat(),),
            )]

    def ultimas(self, socio_id: int, limite: int = 10) -> list[dict[str, Any]]:
        """Últimas entradas de un socio."""
        with transaccion(self._ruta) as c:
            return [dict(f) for f in c.execute(
                "SELECT fecha, hora FROM asistencias WHERE socio_id = ? ORDER BY fecha DESC LIMIT ?", (socio_id, limite)
            )]
