"""Acceso a datos SQLite. Todas las consultas son parametrizadas."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from core.db import init_db, transaccion
from core.permisos import ROL_ADMIN, ROLES_FIJOS, TODOS
from core.models import (
    MEDIDAS_CAMPOS,
    ComidaIn,
    ComidaRegistrada,
    Dia,
    DiaRutina,
    DiaRutinaOut,
    Ejercicio,
    EjercicioRutina,
    Equipo,
    GrupoMuscular,
    MedidasIn,
    Nivel,
    ProgresoIn,
    RegistroMedidas,
    RegistroProgreso,
    SerieIn,
    SerieRegistrada,
    Socio,
    SocioIn,
)


@dataclass(frozen=True)
class Cuenta:
    """Credenciales de acceso de un socio."""

    socio_id: int
    correo: str
    clave_hash: str | None
    google_sub: str | None
    rol: str = "socio"


HISTORIAL_MAX = 20  # rutinas anteriores que se conservan por socio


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
        sexo=fila["sexo"],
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


def _esencia(dias: list[dict]) -> list[tuple]:
    """Lo que distingue una rutina de otra, sin importar el orden de los días."""
    return sorted(
        (d["dia"], i, e["ejercicio_id"], e["series"], e["repeticiones"])
        for d in dias for i, e in enumerate(d["ejercicios"])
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
                "dias_disponibles, equipo, telegram_chat_id, sexo) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
                    datos.sexo.value,
                ),
            )
            nuevo_id = cursor.lastrowid
        if nuevo_id is None:  # pragma: no cover - un INSERT correcto siempre lo devuelve
            raise RuntimeError("SQLite no devolvió el id del socio")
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
                "objetivo = ?, dias_disponibles = ?, equipo = ?, telegram_chat_id = ?, sexo = ? WHERE id = ?",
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
                    datos.sexo.value,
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
            filas = c.execute(f"SELECT * FROM ejercicios {where} ORDER BY id", parametros)  # noqa: S608
            return [_a_ejercicio(f) for f in filas.fetchall()]

    # ------------------------------ rutina ------------------------------ #

    def reemplazar_rutina(self, socio_id: int, dias: list[DiaRutina]) -> None:
        """Sustituye la rutina del socio de forma atómica."""
        filas = [
            (socio_id, d.dia.value, orden, item.ejercicio_id, item.series, item.repeticiones)
            for d in dias
            for orden, item in enumerate(d.ejercicios, start=1)
        ]
        anterior = [d.model_dump(mode="json") for d in self.obtener_rutina(socio_id)]
        with transaccion(self._ruta) as c:
            c.execute("DELETE FROM rutina_ejercicios WHERE socio_id = ?", (socio_id,))
            c.executemany("INSERT INTO rutina_ejercicios VALUES (?, ?, ?, ?, ?, ?)", filas)
            if anterior and _esencia(anterior) != _esencia([d.model_dump(mode="json") for d in dias]):
                c.execute(
                    "INSERT INTO rutinas_historial (socio_id, archivada, dias) VALUES (?, ?, ?)",
                    (socio_id, datetime.now().isoformat(timespec="minutes"), json.dumps(anterior, ensure_ascii=False)),
                )
                c.execute(
                    "DELETE FROM rutinas_historial WHERE socio_id = ? AND id NOT IN "
                    "(SELECT id FROM rutinas_historial WHERE socio_id = ? ORDER BY id DESC LIMIT ?)",
                    (socio_id, socio_id, HISTORIAL_MAX),
                )

    def historial_rutinas(self, socio_id: int) -> list[dict]:
        """Rutinas anteriores del socio, de la más reciente a la más antigua."""
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT id, archivada, dias FROM rutinas_historial WHERE socio_id = ? ORDER BY id DESC", (socio_id,)
            ).fetchall()
        return [{"id": f["id"], "archivada": f["archivada"], "dias": json.loads(f["dias"])} for f in filas]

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

    # ----------------------------- socios (panel) ----------------------------- #

    def listar_socios(self) -> list[Socio]:
        """Todos los socios (solo lo usa el panel de entrenador)."""
        with transaccion(self._ruta) as c:
            filas = c.execute("SELECT * FROM socios ORDER BY id").fetchall()
        return [_a_socio(f) for f in filas]

    # ------------------------------- medidas ------------------------------- #

    def guardar_medidas(self, socio_id: int, datos: MedidasIn) -> RegistroMedidas:
        """Inserta o reemplaza las medidas de la fecha."""
        valores = [getattr(datos, c) for c in MEDIDAS_CAMPOS]
        with transaccion(self._ruta) as c:
            c.execute(
                "INSERT INTO medidas (socio_id, fecha, cintura_cm, pecho_cm, brazo_cm, muslo_cm, grasa_pct) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (socio_id, fecha) DO UPDATE SET "
                "cintura_cm = excluded.cintura_cm, pecho_cm = excluded.pecho_cm, brazo_cm = excluded.brazo_cm, "
                "muslo_cm = excluded.muslo_cm, grasa_pct = excluded.grasa_pct",
                (socio_id, datos.fecha.isoformat(), *valores),
            )
        return RegistroMedidas(**datos.model_dump())

    def listar_medidas(self, socio_id: int, limite: int = 120) -> list[RegistroMedidas]:
        """Medidas del socio, más recientes primero."""
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT * FROM medidas WHERE socio_id = ? ORDER BY fecha DESC LIMIT ?", (socio_id, limite)
            ).fetchall()
        return [
            RegistroMedidas(fecha=date.fromisoformat(f["fecha"]), **{k: f[k] for k in MEDIDAS_CAMPOS})
            for f in filas
        ]

    # -------------------------------- fotos -------------------------------- #

    def crear_foto(self, socio_id: int, fecha: date, archivo: str) -> int:
        """Registra una foto ya guardada en disco y devuelve su id."""
        with transaccion(self._ruta) as c:
            cursor = c.execute(
                "INSERT INTO fotos (socio_id, fecha, archivo) VALUES (?, ?, ?)",
                (socio_id, fecha.isoformat(), archivo),
            )
        return int(cursor.lastrowid or 0)

    def listar_fotos(self, socio_id: int) -> list[tuple[int, date, str]]:
        """`(id, fecha, archivo)` de las fotos del socio, más recientes primero."""
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT id, fecha, archivo FROM fotos WHERE socio_id = ? ORDER BY fecha DESC, id DESC",
                (socio_id,),
            ).fetchall()
        return [(f["id"], date.fromisoformat(f["fecha"]), f["archivo"]) for f in filas]

    def obtener_foto(self, socio_id: int, foto_id: int) -> str | None:
        """Nombre del archivo si la foto es del socio."""
        with transaccion(self._ruta) as c:
            fila = c.execute(
                "SELECT archivo FROM fotos WHERE id = ? AND socio_id = ?", (foto_id, socio_id)
            ).fetchone()
        return fila["archivo"] if fila else None

    def borrar_foto(self, socio_id: int, foto_id: int) -> str | None:
        """Elimina el registro y devuelve el nombre del archivo a borrar (o `None`)."""
        archivo = self.obtener_foto(socio_id, foto_id)
        if archivo:
            with transaccion(self._ruta) as c:
                c.execute("DELETE FROM fotos WHERE id = ? AND socio_id = ?", (foto_id, socio_id))
        return archivo

    # ------------------------------- diario -------------------------------- #

    def agregar_comida(self, socio_id: int, datos: ComidaIn) -> ComidaRegistrada:
        """Guarda una comida del diario."""
        with transaccion(self._ruta) as c:
            cursor = c.execute(
                "INSERT INTO comidas (socio_id, fecha, momento, descripcion, kcal, proteina_g) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (socio_id, datos.fecha.isoformat(), datos.momento.value, datos.descripcion, datos.kcal, datos.proteina_g),
            )
        return ComidaRegistrada(id=int(cursor.lastrowid or 0), **datos.model_dump())

    def listar_comidas(self, socio_id: int, fecha: date) -> list[ComidaRegistrada]:
        """Comidas del día, en orden de registro."""
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT * FROM comidas WHERE socio_id = ? AND fecha = ? ORDER BY id",
                (socio_id, fecha.isoformat()),
            ).fetchall()
        return [
            ComidaRegistrada(
                id=f["id"], fecha=date.fromisoformat(f["fecha"]), momento=f["momento"],
                descripcion=f["descripcion"], kcal=f["kcal"], proteina_g=f["proteina_g"],
            )
            for f in filas
        ]

    def borrar_comida(self, socio_id: int, comida_id: int) -> bool:
        """Elimina una comida del socio. Devuelve si existía."""
        with transaccion(self._ruta) as c:
            cursor = c.execute("DELETE FROM comidas WHERE id = ? AND socio_id = ?", (comida_id, socio_id))
        return cursor.rowcount == 1

    def guardar_agua(self, socio_id: int, fecha: date, ml: int) -> None:
        """Fija el total de agua del día."""
        with transaccion(self._ruta) as c:
            c.execute(
                "INSERT INTO agua (socio_id, fecha, ml) VALUES (?, ?, ?) "
                "ON CONFLICT (socio_id, fecha) DO UPDATE SET ml = excluded.ml",
                (socio_id, fecha.isoformat(), ml),
            )

    def obtener_agua(self, socio_id: int, fecha: date) -> int:
        """Agua del día en ml (0 si no hay registro)."""
        with transaccion(self._ruta) as c:
            fila = c.execute(
                "SELECT ml FROM agua WHERE socio_id = ? AND fecha = ?", (socio_id, fecha.isoformat())
            ).fetchone()
        return fila["ml"] if fila else 0

    # ------------------------------- descarga ------------------------------- #

    def iniciar_descarga(self, socio_id: int, inicio: date) -> None:
        """Marca el inicio de una semana de descarga."""
        with transaccion(self._ruta) as c:
            c.execute("INSERT OR REPLACE INTO descargas (socio_id, inicio) VALUES (?, ?)", (socio_id, inicio.isoformat()))

    def cancelar_descargas_desde(self, socio_id: int, desde: date) -> None:
        """Quita las descargas iniciadas desde `desde` (para terminar una en curso)."""
        with transaccion(self._ruta) as c:
            c.execute("DELETE FROM descargas WHERE socio_id = ? AND inicio >= ?", (socio_id, desde.isoformat()))

    def ultima_descarga(self, socio_id: int) -> date | None:
        """Fecha de inicio de la última semana de descarga."""
        with transaccion(self._ruta) as c:
            fila = c.execute("SELECT MAX(inicio) AS i FROM descargas WHERE socio_id = ?", (socio_id,)).fetchone()
        return date.fromisoformat(fila["i"]) if fila and fila["i"] else None

    # ------------------------------- cuentas ------------------------------- #

    def _cuenta(self, columna: str, valor: str | int) -> Cuenta | None:
        with transaccion(self._ruta) as c:  # `columna` es siempre una constante
            fila = c.execute(f"SELECT * FROM cuentas WHERE {columna} = ?", (valor,)).fetchone()  # noqa: S608
        return Cuenta(**dict(fila)) if fila else None

    def cuenta_por_correo(self, correo: str) -> Cuenta | None:
        """Cuenta con ese correo (sin distinguir mayúsculas)."""
        return self._cuenta("correo", correo.lower())

    def cuenta_por_google(self, sub: str) -> Cuenta | None:
        """Cuenta enlazada a esa identidad de Google."""
        return self._cuenta("google_sub", sub)

    def crear_cuenta(
        self, socio_id: int, correo: str, *, clave_hash: str | None = None, google_sub: str | None = None
    ) -> None:
        """Crea las credenciales de un socio."""
        with transaccion(self._ruta) as c:
            c.execute(
                "INSERT INTO cuentas (socio_id, correo, clave_hash, google_sub) VALUES (?, ?, ?, ?)",
                (socio_id, correo.lower(), clave_hash, google_sub),
            )

    def guardar_cuenta(self, socio_id: int, correo: str, clave_hash: str | None) -> None:
        """Crea o actualiza correo y contraseña (script de administración)."""
        with transaccion(self._ruta) as c:
            c.execute(
                "INSERT INTO cuentas (socio_id, correo, clave_hash) VALUES (?, ?, ?) "
                "ON CONFLICT (socio_id) DO UPDATE SET correo = excluded.correo, clave_hash = excluded.clave_hash",
                (socio_id, correo.lower(), clave_hash),
            )

    def rol_de(self, socio_id: int) -> str:
        """Rol de la cuenta del socio (`socio` si no tiene cuenta)."""
        cuenta = self._cuenta("socio_id", socio_id)
        return cuenta.rol if cuenta else "socio"

    def cuenta_de(self, socio_id: int) -> Cuenta | None:
        """Cuenta de un socio, si tiene."""
        return self._cuenta("socio_id", socio_id)

    def permisos_de(self, socio_id: int) -> frozenset[str]:
        """Permisos efectivos del socio según su rol."""
        rol = self.rol_de(socio_id)
        if rol == ROL_ADMIN:
            return TODOS
        datos = self.rol(rol)
        return frozenset(datos["permisos"]) if datos else frozenset()

    def cambiar_rol(self, correo: str, rol: str) -> bool:
        """Asigna un rol existente a una cuenta; `False` si la cuenta no existe."""
        if self.rol(rol) is None:
            raise ValueError("Ese rol no existe.")
        with transaccion(self._ruta) as c:
            return c.execute("UPDATE cuentas SET rol = ? WHERE correo = ?", (rol, correo.lower())).rowcount == 1

    # -------------------------------- roles -------------------------------- #

    def roles(self) -> list[dict]:
        """Todos los roles con sus permisos y cuántas cuentas los usan."""
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT r.nombre, r.descripcion, r.permisos, COUNT(u.socio_id) AS usuarios "
                "FROM roles r LEFT JOIN cuentas u ON u.rol = r.nombre GROUP BY r.nombre ORDER BY r.nombre"
            ).fetchall()
        return [
            {
                **dict(f),
                "permisos": sorted(p for p in f["permisos"].split(",") if p in TODOS),
                "fijo": f["nombre"] in ROLES_FIJOS,
            }
            for f in filas
        ]

    def rol(self, nombre: str) -> dict | None:
        """Un rol por nombre."""
        return next((r for r in self.roles() if r["nombre"] == nombre), None)

    def guardar_rol(self, nombre: str, descripcion: str, permisos: list[str]) -> None:
        """Crea o actualiza un rol."""
        with transaccion(self._ruta) as c:
            c.execute(
                "INSERT INTO roles (nombre, descripcion, permisos) VALUES (?, ?, ?) "
                "ON CONFLICT (nombre) DO UPDATE SET descripcion = excluded.descripcion, permisos = excluded.permisos",
                (nombre, descripcion, ",".join(sorted(set(permisos)))),
            )

    def borrar_rol(self, nombre: str) -> None:
        """Borra un rol."""
        with transaccion(self._ruta) as c:
            c.execute("DELETE FROM roles WHERE nombre = ?", (nombre,))

    def eliminar_socio(self, socio_id: int) -> None:
        """Borra un socio; las claves foráneas borran en cascada todos sus datos."""
        with transaccion(self._ruta) as c:
            c.execute("DELETE FROM socios WHERE id = ?", (socio_id,))

    # ------------------------------ auditoría ------------------------------ #

    def auditar(self, actor: str, accion: str) -> None:
        """Deja constancia de una acción hecha desde el panel."""
        with transaccion(self._ruta) as c:
            c.execute(
                "INSERT INTO auditoria (fecha, actor, accion) VALUES (?, ?, ?)",
                (datetime.now().isoformat(timespec="seconds"), actor, accion),
            )

    def actividad(self, limite: int = 100) -> list[dict]:
        """Últimas acciones del panel, la más reciente primero."""
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT fecha, actor, accion FROM auditoria ORDER BY id DESC LIMIT ?", (limite,)
            ).fetchall()
        return [dict(f) for f in filas]

    def enlazar_google(self, socio_id: int, sub: str) -> None:
        """Asocia la identidad de Google a la cuenta."""
        with transaccion(self._ruta) as c:
            c.execute("UPDATE cuentas SET google_sub = ? WHERE socio_id = ?", (sub, socio_id))
