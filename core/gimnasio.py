"""Datos del gimnasio como negocio: mensajes del entrenador, membresías y clases con cupo."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from core.db import transaccion
from core.errors import NoEncontradoError, ReglaDeNegocioError

DIAS_POR_MES = 30
MENSAJES_VISIBLES = 20


class Gimnasio:
    """Consultas sobre `mensajes`, `pagos`, `clases` y `reservas`."""

    def __init__(self, ruta: Path | str) -> None:
        self._ruta = ruta

    def _filas(self, sql: str, *datos: Any) -> list[dict[str, Any]]:
        with transaccion(self._ruta) as c:
            return [dict(f) for f in c.execute(sql, datos).fetchall()]

    def _ejecutar(self, sql: str, *datos: Any) -> int:
        with transaccion(self._ruta) as c:
            return c.execute(sql, datos).rowcount

    # ------------------------------ mensajes ------------------------------ #

    def enviar_mensaje(self, socio_id: int, autor: str, texto: str) -> None:
        self._ejecutar(
            "INSERT INTO mensajes (socio_id, autor, texto, fecha) VALUES (?, ?, ?, ?)",
            socio_id, autor, texto, datetime.now().isoformat(timespec="minutes"),
        )

    def mensajes(self, socio_id: int) -> list[dict[str, Any]]:
        return self._filas(
            "SELECT autor, texto, fecha, leido FROM mensajes WHERE socio_id = ? ORDER BY id DESC LIMIT ?",
            socio_id, MENSAJES_VISIBLES,
        )

    def marcar_leidos(self, socio_id: int) -> None:
        self._ejecutar("UPDATE mensajes SET leido = 1 WHERE socio_id = ?", socio_id)

    # ------------------------------ membresías ---------------------------- #

    def pagos(self, socio_id: int) -> list[dict[str, Any]]:
        return self._filas(
            "SELECT plan, monto, desde, hasta, registrado_por FROM pagos WHERE socio_id = ? "
            "ORDER BY hasta DESC, id DESC LIMIT 12",
            socio_id,
        )

    def membresia(self, socio_id: int, hoy: date) -> dict[str, Any]:
        """Estado actual: `sin`, `al_dia` o `vencida`."""
        ultimo = next(iter(self.pagos(socio_id)), None)
        if ultimo is None:
            return {"estado": "sin", "plan": None, "hasta": None}
        estado = "al_dia" if date.fromisoformat(ultimo["hasta"]) >= hoy else "vencida"
        return {"estado": estado, "plan": ultimo["plan"], "hasta": ultimo["hasta"]}

    def registrar_pago(self, socio_id: int, plan: str, monto: float, meses: int, autor: str, hoy: date) -> str:
        """Suma `meses` a continuación de lo ya pagado (o desde hoy) y devuelve la nueva fecha final."""
        actual = self.membresia(socio_id, hoy)
        desde = hoy
        if actual["estado"] == "al_dia":
            desde = date.fromisoformat(actual["hasta"]) + timedelta(days=1)
        hasta = desde + timedelta(days=DIAS_POR_MES * meses - 1)
        self._ejecutar(
            "INSERT INTO pagos (socio_id, plan, monto, desde, hasta, registrado_por) VALUES (?, ?, ?, ?, ?, ?)",
            socio_id, plan, monto, desde.isoformat(), hasta.isoformat(), autor,
        )
        return hasta.isoformat()

    # -------------------------------- clases ------------------------------ #

    def crear_clase(self, nombre: str, inicio: datetime, cupo: int) -> None:
        if inicio <= datetime.now():
            raise ReglaDeNegocioError("La clase debe empezar en el futuro.")
        self._ejecutar(
            "INSERT INTO clases (nombre, inicio, cupo) VALUES (?, ?, ?)",
            nombre, inicio.isoformat(timespec="minutes"), cupo,
        )

    def borrar_clase(self, clase_id: int) -> None:
        if not self._ejecutar("DELETE FROM clases WHERE id = ?", clase_id):
            raise NoEncontradoError("No existe esa clase.")

    def clases(self, socio_id: int | None = None) -> list[dict[str, Any]]:
        """Clases futuras con su ocupación; con `socio_id`, si la tiene reservada."""
        filas = self._filas(
            "SELECT c.id, c.nombre, c.inicio, c.cupo, COUNT(r.socio_id) AS ocupados, "
            "COALESCE(MAX(r.socio_id = ?), 0) AS reservada "
            "FROM clases c LEFT JOIN reservas r ON r.clase_id = c.id "
            "WHERE c.inicio > ? GROUP BY c.id ORDER BY c.inicio",
            socio_id or 0, datetime.now().isoformat(timespec="minutes"),
        )
        return [{**f, "reservada": bool(f["reservada"])} for f in filas]

    def inscritos(self, clase_id: int) -> list[str]:
        filas = self._filas(
            "SELECT s.nombre FROM reservas r JOIN socios s ON s.id = r.socio_id WHERE r.clase_id = ? "
            "ORDER BY s.nombre",
            clase_id,
        )
        return [f["nombre"] for f in filas]

    def reservar(self, clase_id: int, socio_id: int) -> None:
        clase = next((c for c in self.clases(socio_id) if c["id"] == clase_id), None)
        if clase is None:
            raise NoEncontradoError("Esa clase no existe o ya empezó.")
        if clase["reservada"]:
            raise ReglaDeNegocioError("Ya tienes un lugar en esa clase.")
        # El cupo se comprueba dentro del mismo INSERT: dos reservas a la vez no lo superan.
        hecho = self._ejecutar(
            "INSERT INTO reservas (clase_id, socio_id) SELECT ?, ? "
            "WHERE (SELECT COUNT(*) FROM reservas WHERE clase_id = ?) < (SELECT cupo FROM clases WHERE id = ?)",
            clase_id, socio_id, clase_id, clase_id,
        )
        if not hecho:
            raise ReglaDeNegocioError("La clase está llena.")

    def cancelar(self, clase_id: int, socio_id: int) -> None:
        self._ejecutar("DELETE FROM reservas WHERE clase_id = ? AND socio_id = ?", clase_id, socio_id)
