"""Datos del gimnasio como negocio: mensajes del entrenador, membresías y clases con cupo."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from core.db import transaccion
from core.errors import NoEncontradoError, ReglaDeNegocioError

DIAS_POR_MES = 30
MENSAJES_VISIBLES = 20
DIAS_POR_VENCER = 7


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
            "SELECT autor, texto, fecha, leido, del_socio FROM mensajes WHERE socio_id = ? ORDER BY id DESC LIMIT ?",
            socio_id, MENSAJES_VISIBLES,
        )

    def sin_leer(self, socio_id: int) -> int:
        """Mensajes del gimnasio que el socio no ha leído."""
        return int(self._filas(
            "SELECT COUNT(*) AS n FROM mensajes WHERE socio_id = ? AND leido = 0 AND del_socio = 0", socio_id
        )[0]["n"])

    def marcar_leidos(self, socio_id: int, *, del_socio: bool = False) -> None:
        """Marca lo que recibió el socio o, con `del_socio`, lo que él escribió al gimnasio."""
        self._ejecutar("UPDATE mensajes SET leido = 1 WHERE socio_id = ? AND del_socio = ?", socio_id, del_socio)

    def responder(self, socio_id: int, nombre: str, texto: str) -> None:
        """Guarda un mensaje del socio para el personal del gimnasio."""
        self._ejecutar(
            "INSERT INTO mensajes (socio_id, autor, texto, fecha, del_socio) VALUES (?, ?, ?, ?, 1)",
            socio_id, nombre, texto, datetime.now().isoformat(timespec="minutes"),
        )

    def conversaciones(self) -> list[dict[str, Any]]:
        """Socios que han escrito, con su último mensaje: primero los que esperan respuesta."""
        return self._filas(
            "SELECT s.id AS socio_id, s.nombre, m.texto, m.fecha, "
            "(SELECT COUNT(*) FROM mensajes n WHERE n.socio_id = s.id AND n.del_socio = 1 AND n.leido = 0) AS sin_leer "
            "FROM mensajes m JOIN socios s ON s.id = m.socio_id "
            "WHERE m.id = (SELECT MAX(id) FROM mensajes u WHERE u.socio_id = s.id AND u.del_socio = 1) "
            "ORDER BY sin_leer > 0 DESC, m.id DESC"
        )

    def enviar_a_todos(self, autor: str, texto: str) -> int:
        """Envía el mismo mensaje a cada socio y devuelve a cuántos llegó."""
        return self._ejecutar(
            "INSERT INTO mensajes (socio_id, autor, texto, fecha) SELECT id, ?, ?, ? FROM socios",
            autor, texto, datetime.now().isoformat(timespec="minutes"),
        )

    # ------------------------------ membresías ---------------------------- #

    def pagos(self, socio_id: int) -> list[dict[str, Any]]:
        return self._filas(
            "SELECT plan, monto, desde, hasta, registrado_por FROM pagos WHERE socio_id = ? "
            "ORDER BY hasta DESC, id DESC LIMIT 12",
            socio_id,
        )

    def membresia(self, socio_id: int, hoy: date) -> dict[str, Any]:
        """Estado actual (`sin`, `al_dia` o `vencida`) y días que quedan, negativos si ya venció."""
        ultimo = next(iter(self.pagos(socio_id)), None)
        if ultimo is None:
            return {"estado": "sin", "plan": None, "hasta": None, "dias": None}
        dias = (date.fromisoformat(ultimo["hasta"]) - hoy).days
        return {"estado": _estado(dias), "plan": ultimo["plan"], "hasta": ultimo["hasta"], "dias": dias}

    def estados(self, hoy: date) -> list[dict[str, Any]]:
        """Id, nombre y estado de la membresía de todos los socios, por nombre."""
        filas = self._filas(
            "SELECT s.id, s.nombre, MAX(p.hasta) AS hasta FROM socios s LEFT JOIN pagos p ON p.socio_id = s.id "
            "GROUP BY s.id ORDER BY s.nombre COLLATE NOCASE"
        )
        return [
            {"id": f["id"], "nombre": f["nombre"],
             "membresia": _estado((date.fromisoformat(f["hasta"]) - hoy).days) if f["hasta"] else "sin"}
            for f in filas
        ]

    def vencimientos(self, hoy: date) -> list[dict[str, Any]]:
        """Membresías vencidas o que vencen en los próximos días, de la fecha más cercana a la más lejana."""
        filas = self._filas(
            "SELECT s.id AS socio_id, s.nombre, MAX(p.hasta) AS hasta FROM pagos p JOIN socios s ON s.id = p.socio_id "
            "GROUP BY s.id HAVING MAX(p.hasta) <= ?",
            (hoy + timedelta(days=DIAS_POR_VENCER)).isoformat(),
        )
        lista = []
        for f in filas:
            hasta = date.fromisoformat(f["hasta"])
            avisado = self._ya_avisado(f["socio_id"], _texto_vencimiento(hasta, hoy))
            lista.append({**f, "dias": (hasta - hoy).days, "avisado": avisado})
        return sorted(lista, key=lambda f: (abs(f["dias"]), f["nombre"]))

    def avisar_vencimiento(self, socio_id: int, autor: str, hoy: date) -> None:
        """Avisa al socio de que su membresía vence o ya venció. El mismo aviso no se repite."""
        dias = (actual := self.membresia(socio_id, hoy))["dias"]
        if dias is None or dias > DIAS_POR_VENCER:
            raise ReglaDeNegocioError("Esa membresía no está por vencer.")
        texto = _texto_vencimiento(date.fromisoformat(actual["hasta"]), hoy)
        if self._ya_avisado(socio_id, texto):
            raise ReglaDeNegocioError("Ese socio ya recibió este aviso.")
        self.enviar_mensaje(socio_id, autor, texto)

    def _ya_avisado(self, socio_id: int, texto: str) -> bool:
        return bool(self._filas(
            "SELECT 1 FROM mensajes WHERE socio_id = ? AND texto = ? AND del_socio = 0 LIMIT 1", socio_id, texto
        ))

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

    def crear_clase(self, nombre: str, inicio: datetime, cupo: int, semanas: int = 1) -> None:
        """Programa la clase y la repite el mismo día y hora durante `semanas` semanas."""
        if inicio <= datetime.now():
            raise ReglaDeNegocioError("La clase debe empezar en el futuro.")
        with transaccion(self._ruta) as c:
            c.executemany(
                "INSERT INTO clases (nombre, inicio, cupo) VALUES (?, ?, ?)",
                [(nombre, (inicio + timedelta(weeks=n)).isoformat(timespec="minutes"), cupo) for n in range(semanas)],
            )

    def borrar_clase(self, clase_id: int) -> None:
        if not self._ejecutar("DELETE FROM clases WHERE id = ?", clase_id):
            raise NoEncontradoError("No existe esa clase.")

    def clases(self, socio_id: int | None = None) -> list[dict[str, Any]]:
        """Clases futuras con su ocupación; con `socio_id`, si la tiene reservada."""
        filas = self._filas(
            "SELECT c.id, c.nombre, c.inicio, c.cupo, COUNT(r.socio_id) AS ocupados, "
            "COALESCE(MAX(r.socio_id = ?), 0) AS reservada, "
            "(SELECT COUNT(*) FROM lista_espera e WHERE e.clase_id = c.id) AS en_espera, "
            "(SELECT COUNT(*) FROM lista_espera e WHERE e.clase_id = c.id AND e.id <= "
            "(SELECT id FROM lista_espera m WHERE m.clase_id = c.id AND m.socio_id = ?)) AS turno "
            "FROM clases c LEFT JOIN reservas r ON r.clase_id = c.id "
            "WHERE c.inicio > ? GROUP BY c.id ORDER BY c.inicio",
            socio_id or 0, socio_id or 0, datetime.now().isoformat(timespec="minutes"),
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
            "WHERE (SELECT COUNT(*) FROM reservas WHERE clase_id = ?) < (SELECT cupo FROM clases WHERE id = ?) "
            "AND NOT EXISTS (SELECT 1 FROM lista_espera WHERE clase_id = ?)",  # nadie se cuela
            clase_id, socio_id, clase_id, clase_id, clase_id,
        )
        if not hecho:
            raise ReglaDeNegocioError("La clase está llena. Puedes unirte a la lista de espera.")

    def cancelar(self, clase_id: int, socio_id: int) -> None:
        """Libera el lugar y, en la misma transacción, se lo da al primero de la espera."""
        with transaccion(self._ruta) as c:
            c.execute("DELETE FROM reservas WHERE clase_id = ? AND socio_id = ?", (clase_id, socio_id))
            _promover(c)

    def entrar_en_espera(self, clase_id: int, socio_id: int) -> None:
        """Apunta al socio en la lista de espera de una clase llena."""
        clase = next((c for c in self.clases(socio_id) if c["id"] == clase_id), None)
        if clase is None:
            raise NoEncontradoError("Esa clase no existe o ya empezó.")
        if clase["reservada"] or clase["turno"]:
            raise ReglaDeNegocioError("Ya tienes un lugar o un turno en esa clase.")
        with transaccion(self._ruta) as c:
            hecho = c.execute(
                "INSERT INTO lista_espera (clase_id, socio_id) SELECT ?, ? "
                "WHERE (SELECT COUNT(*) FROM reservas WHERE clase_id = ?) >= (SELECT cupo FROM clases WHERE id = ?)",
                (clase_id, socio_id, clase_id, clase_id),
            ).rowcount
        if not hecho:
            raise ReglaDeNegocioError("Todavía hay lugares: reserva directamente.")

    def salir_de_espera(self, clase_id: int, socio_id: int) -> None:
        """Quita al socio de la lista de espera."""
        self._ejecutar("DELETE FROM lista_espera WHERE clase_id = ? AND socio_id = ?", clase_id, socio_id)

    def asignar_libres(self) -> None:
        """Reparte los lugares que quedaron libres por otra vía (p. ej. al eliminar un socio)."""
        with transaccion(self._ruta) as c:
            _promover(c)


def _estado(dias: int) -> str:
    return "al_dia" if dias >= 0 else "vencida"


def _texto_vencimiento(hasta: date, hoy: date) -> str:
    verbo = "venció" if hasta < hoy else "vence"
    return f"Tu membresía {verbo} el {hasta:%d/%m/%Y}. Pasa por la recepción para renovarla."


def _promover(c: sqlite3.Connection) -> None:
    """Pasa de la espera a la reserva mientras haya lugar en clases futuras, y avisa a cada socio."""
    ahora = datetime.now().isoformat(timespec="minutes")
    while turno := c.execute(
        "SELECT e.id, e.clase_id, e.socio_id, c.nombre, c.inicio FROM lista_espera e JOIN clases c ON c.id = e.clase_id "
        "WHERE c.inicio > ? AND (SELECT COUNT(*) FROM reservas r WHERE r.clase_id = c.id) < c.cupo "
        "ORDER BY e.id LIMIT 1", (ahora,),
    ).fetchone():
        c.execute("DELETE FROM lista_espera WHERE id = ?", (turno["id"],))
        c.execute("INSERT INTO reservas (clase_id, socio_id) VALUES (?, ?)", (turno["clase_id"], turno["socio_id"]))
        inicio = datetime.fromisoformat(turno["inicio"])
        c.execute(
            "INSERT INTO mensajes (socio_id, autor, texto, fecha) VALUES (?, ?, ?, ?)",
            (turno["socio_id"], "GymCoach",
             f"Se liberó un lugar: ya tienes reserva en «{turno['nombre']}», {inicio:%d/%m a las %H:%M}. "
             "Si no puedes ir, cancélala para que entre otra persona.", ahora),
        )
