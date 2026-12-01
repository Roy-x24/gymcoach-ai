"""Acceso a datos SQLite. Todas las consultas son parametrizadas."""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

from core.db import init_db, transaccion
from core.models import (
    Dia,
    DiaRutina,
    DiaRutinaOut,
    Ejercicio,
    EjercicioRutina,
    Equipo,
    GrupoMuscular,
    Nivel,
    ProgresoIn,
    RegistroProgreso,
    SerieIn,
    SerieRegistrada,
    Socio,
    SocioIn,
)


def _a_socio(fila: sqlite3.Row) -> Socio:
    """Convierte una fila de `socios` en un modelo `Socio`."""
    return Socio(
        id=fila["id"],
        nombre=fila["nombre"],
        edad=fila["edad"],
        peso_kg=fila["peso_kg"],
        altura_cm=fila["altura_cm"],
        nivel=fila["nivel"],
        objetivo=fila["objetivo"],
        dias_disponibles=json.loads(fila["dias_disponibles"]),
        equipo=json.loads(fila["equipo"]),
        telegram_chat_id=fila["telegram_chat_id"],
    )


def _a_ejercicio(fila: sqlite3.Row) -> Ejercicio:
    """Convierte una fila de `ejercicios` en un modelo `Ejercicio`."""
    return Ejercicio(
        id=fila["id"],
        nombre=fila["nombre"],
        grupo_muscular=fila["grupo_muscular"],
        equipo=fila["equipo"],
        nivel=fila["nivel"],
        medida=fila["medida"],
    )


def _a_registro(fila: sqlite3.Row) -> RegistroProgreso:
    """Convierte una fila de `progreso` en un `RegistroProgreso`."""
    return RegistroProgreso(
        fecha=date.fromisoformat(fila["fecha"]),
        peso_kg=fila["peso_kg"],
        entrenamiento_completado=bool(fila["entrenamiento_completado"]),
        notas=fila["notas"],
    )


def _indice_dia(dia: Dia) -> int:
    """Clave de ordenación de días de la semana."""
    return dia.indice


class Repositorio:
    """Operaciones de persistencia de GymCoach AI."""

    def __init__(self, ruta_db: Path | str) -> None:
        """Crea el repositorio e inicializa esquema y catálogo si hace falta."""
        self._ruta = ruta_db
        init_db(ruta_db)

    @property
    def ruta(self) -> Path | str:
        """Ruta de la base de datos (la usan el agente y el servidor MCP lanzados aparte)."""
        return self._ruta

    # ------------------------------ socios ------------------------------ #

    def crear_socio(self, datos: SocioIn) -> Socio:
        """Inserta un socio y lo devuelve con su id."""
        with transaccion(self._ruta) as c:
            cursor = c.execute(
                "INSERT INTO socios (nombre, edad, peso_kg, altura_cm, nivel, objetivo, "
                "dias_disponibles, equipo, telegram_chat_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    datos.nombre,
                    datos.edad,
                    datos.peso_kg,
                    datos.altura_cm,
                    datos.nivel.value,
                    datos.objetivo.value,
                    json.dumps([d.value for d in datos.dias_disponibles]),
                    json.dumps([e.value for e in datos.equipo]),
                    datos.telegram_chat_id,
                ),
            )
            nuevo_id = cursor.lastrowid
        return Socio(id=nuevo_id, **datos.model_dump())

    def obtener_socio(self, socio_id: int) -> Socio | None:
        """Devuelve el socio o `None` si no existe."""
        with transaccion(self._ruta) as c:
            fila = c.execute("SELECT * FROM socios WHERE id = ?", (socio_id,)).fetchone()
        return _a_socio(fila) if fila else None

    def actualizar_socio(self, socio_id: int, datos: SocioIn) -> Socio | None:
        """Reemplaza el perfil del socio. Devuelve el socio actualizado o `None` si no existe."""
        with transaccion(self._ruta) as c:
            cursor = c.execute(
                "UPDATE socios SET nombre = ?, edad = ?, peso_kg = ?, altura_cm = ?, nivel = ?, "
                "objetivo = ?, dias_disponibles = ?, equipo = ?, telegram_chat_id = ? WHERE id = ?",
                (
                    datos.nombre,
                    datos.edad,
                    datos.peso_kg,
                    datos.altura_cm,
                    datos.nivel.value,
                    datos.objetivo.value,
                    json.dumps([d.value for d in datos.dias_disponibles]),
                    json.dumps([e.value for e in datos.equipo]),
                    datos.telegram_chat_id,
                    socio_id,
                ),
            )
        return Socio(id=socio_id, **datos.model_dump()) if cursor.rowcount == 1 else None

    def actualizar_telegram(self, socio_id: int, chat_id: str | None) -> bool:
        """Vincula (o desvincula con `None`) el chat de Telegram del socio. Devuelve si existía."""
        with transaccion(self._ruta) as c:
            cursor = c.execute(
                "UPDATE socios SET telegram_chat_id = ? WHERE id = ?", (chat_id, socio_id)
            )
        return cursor.rowcount == 1

    def liberar_telegram(self, chat_id: str) -> None:
        """Quita el chat de cualquier socio que lo tuviera (antes de vincularlo a otro)."""
        with transaccion(self._ruta) as c:
            c.execute("UPDATE socios SET telegram_chat_id = NULL WHERE telegram_chat_id = ?", (chat_id,))

    # ---------------------------- ejercicios ---------------------------- #

    def listar_ejercicios(
        self,
        grupo: GrupoMuscular | None = None,
        equipo: Equipo | None = None,
        nivel: Nivel | None = None,
    ) -> list[Ejercicio]:
        """Lista ejercicios filtrando por coincidencia exacta en los campos dados."""
        condiciones: list[str] = []
        parametros: list[str] = []
        for columna, valor in (("grupo_muscular", grupo), ("equipo", equipo), ("nivel", nivel)):
            if valor is not None:
                condiciones.append(f"{columna} = ?")  # el nombre de columna es una constante
                parametros.append(valor.value)
        where = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""
        with transaccion(self._ruta) as c:
            filas = c.execute(f"SELECT * FROM ejercicios {where} ORDER BY id", parametros)
            return [_a_ejercicio(f) for f in filas.fetchall()]

    # ------------------------------ rutina ------------------------------ #

    def reemplazar_rutina(self, socio_id: int, dias: list[DiaRutina]) -> None:
        """Sustituye la rutina del socio de forma atómica."""
        filas = [
            (socio_id, d.dia.value, orden, item.ejercicio_id, item.series, item.repeticiones)
            for d in dias
            for orden, item in enumerate(d.ejercicios, start=1)
        ]
        with transaccion(self._ruta) as c:
            c.execute("DELETE FROM rutina_ejercicios WHERE socio_id = ?", (socio_id,))
            c.executemany("INSERT INTO rutina_ejercicios VALUES (?, ?, ?, ?, ?, ?)", filas)

    def obtener_rutina(self, socio_id: int) -> list[DiaRutinaOut]:
        """Devuelve la rutina del socio ordenada por día de la semana y orden."""
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT r.dia, r.series, r.repeticiones, e.id AS ejercicio_id, e.nombre, "
                "e.grupo_muscular, e.medida, e.equipo FROM rutina_ejercicios r "
                "JOIN ejercicios e ON e.id = r.ejercicio_id "
                "WHERE r.socio_id = ? ORDER BY r.dia, r.orden",
                (socio_id,),
            ).fetchall()
        por_dia: dict[Dia, list[EjercicioRutina]] = {}
        for f in filas:
            ejercicio = EjercicioRutina(
                ejercicio_id=f["ejercicio_id"],
                nombre=f["nombre"],
                grupo_muscular=f["grupo_muscular"],
                medida=f["medida"],
                series=f["series"],
                repeticiones=f["repeticiones"],
                equipo=f["equipo"],
            )
            por_dia.setdefault(Dia(f["dia"]), []).append(ejercicio)
        orden = sorted(por_dia, key=_indice_dia)
        return [DiaRutinaOut(dia=d, ejercicios=por_dia[d]) for d in orden]

    def socios_con_telegram(self) -> list[Socio]:
        """Socios con un chat de Telegram vinculado."""
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT * FROM socios WHERE telegram_chat_id IS NOT NULL ORDER BY id"
            ).fetchall()
        return [_a_socio(f) for f in filas]

    def socio_por_telegram(self, chat_id: str) -> Socio | None:
        """Socio vinculado a un chat de Telegram, o `None`."""
        with transaccion(self._ruta) as c:
            fila = c.execute(
                "SELECT * FROM socios WHERE telegram_chat_id = ? ORDER BY id LIMIT 1", (chat_id,)
            ).fetchone()
        return _a_socio(fila) if fila else None

    def socios_que_entrenan(self, dia: Dia) -> list[Socio]:
        """Socios cuya rutina incluye el día dado."""
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT s.* FROM socios s WHERE s.id IN "
                "(SELECT DISTINCT socio_id FROM rutina_ejercicios WHERE dia = ?) ORDER BY s.id",
                (dia.value,),
            ).fetchall()
        return [_a_socio(f) for f in filas]

    # ----------------------------- progreso ----------------------------- #

    def guardar_progreso(self, socio_id: int, datos: ProgresoIn) -> RegistroProgreso:
        """Inserta o actualiza el registro de progreso de la fecha indicada."""
        with transaccion(self._ruta) as c:
            c.execute(
                "INSERT INTO progreso (socio_id, fecha, peso_kg, entrenamiento_completado, notas) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT (socio_id, fecha) DO UPDATE SET "
                "peso_kg = excluded.peso_kg, "
                "entrenamiento_completado = excluded.entrenamiento_completado, "
                "notas = excluded.notas",
                (
                    socio_id,
                    datos.fecha.isoformat(),
                    datos.peso_kg,
                    int(datos.entrenamiento_completado),
                    datos.notas,
                ),
            )
        return RegistroProgreso(**datos.model_dump())

    def listar_progreso(
        self, socio_id: int, desde: date | None, hasta: date | None, limite: int
    ) -> list[RegistroProgreso]:
        """Registros del socio, más recientes primero, dentro del rango indicado."""
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT * FROM progreso WHERE socio_id = ? AND fecha >= ? AND fecha <= ? "
                "ORDER BY fecha DESC LIMIT ?",
                (
                    socio_id,
                    (desde or date.min).isoformat(),
                    (hasta or date.max).isoformat(),
                    limite,
                ),
            ).fetchall()
        return [_a_registro(f) for f in filas]

    # ------------------------------ series ------------------------------ #

    def guardar_series(self, socio_id: int, fecha: date, series: list[SerieIn]) -> None:
        """Reemplaza las series de los ejercicios dados en esa fecha (atómico)."""
        ejercicios = sorted({s.ejercicio_id for s in series})
        with transaccion(self._ruta) as c:
            c.executemany(
                "DELETE FROM series WHERE socio_id = ? AND fecha = ? AND ejercicio_id = ?",
                [(socio_id, fecha.isoformat(), e) for e in ejercicios],
            )
            c.executemany(
                "INSERT INTO series (socio_id, fecha, ejercicio_id, serie, repeticiones, carga_kg) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (socio_id, fecha.isoformat(), s.ejercicio_id, s.serie, s.repeticiones, s.carga_kg)
                    for s in series
                ],
            )

    def listar_series(self, socio_id: int, desde: date | None = None) -> list[SerieRegistrada]:
        """Series del socio desde una fecha, ordenadas por fecha, ejercicio y serie."""
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT fecha, ejercicio_id, serie, repeticiones, carga_kg FROM series "
                "WHERE socio_id = ? AND fecha >= ? ORDER BY fecha, ejercicio_id, serie",
                (socio_id, (desde or date.min).isoformat()),
            ).fetchall()
        return [
            SerieRegistrada(
                fecha=date.fromisoformat(f["fecha"]),
                ejercicio_id=f["ejercicio_id"],
                serie=f["serie"],
                repeticiones=f["repeticiones"],
                carga_kg=f["carga_kg"],
            )
            for f in filas
        ]
