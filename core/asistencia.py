"""Entradas al gimnasio: las registra la recepción, una por socio y día."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from core.db import transaccion

SEMANAS_AFLUENCIA = 4


class Asistencias:
    """Consultas sobre `asistencias`."""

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

    def anular(self, socio_id: int, dia: date) -> bool:
        """Quita la entrada de ese día. Devuelve si había una."""
        with transaccion(self._ruta) as c:
            return bool(c.execute(
                "DELETE FROM asistencias WHERE socio_id = ? AND fecha = ?", (socio_id, dia.isoformat())
            ).rowcount)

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

    def visitas(self, socio_id: int, hoy: date) -> dict[str, int]:
        """Visitas del socio en este mes y en el anterior completo."""
        este = hoy.replace(day=1)
        anterior = (este - timedelta(days=1)).replace(day=1)
        with transaccion(self._ruta) as c:
            fila = c.execute(
                "SELECT COALESCE(SUM(fecha >= ?), 0) AS este_mes, COALESCE(SUM(fecha < ?), 0) AS mes_anterior "
                "FROM asistencias WHERE socio_id = ? AND fecha BETWEEN ? AND ?",
                (este.isoformat(), este.isoformat(), socio_id, anterior.isoformat(), hoy.isoformat()),
            ).fetchone()
        return dict(fila)

    def afluencia(self, hoy: date) -> list[dict[str, Any]]:
        """Media de entradas por hora en este día de la semana, según las últimas semanas. Sin nombres."""
        # %w es el día de la semana; hoy no cuenta porque el día aún no termina.
        rango = ((hoy - timedelta(weeks=SEMANAS_AFLUENCIA)).isoformat(), hoy.isoformat(), f"{hoy:%w}")
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT CAST(substr(hora, 1, 2) AS INTEGER) AS hora, COUNT(*) AS entradas FROM asistencias "
                "WHERE fecha >= ? AND fecha < ? AND strftime('%w', fecha) = ? GROUP BY 1", rango,
            ).fetchall()
            abiertos = c.execute(
                "SELECT COUNT(DISTINCT fecha) FROM asistencias WHERE fecha >= ? AND fecha < ? AND strftime('%w', fecha) = ?",
                rango,
            ).fetchone()[0]
        por_hora = {f["hora"]: f["entradas"] for f in filas}
        if not por_hora:
            return []
        return [
            {"hora": h, "media": round(por_hora.get(h, 0) / abiertos, 1)}
            for h in range(min(por_hora), max(por_hora) + 1)
        ]
