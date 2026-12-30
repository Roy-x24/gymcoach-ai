"""Migraciones del esquema. La versión aplicada se guarda en `PRAGMA user_version`.

La versión 1 es el esquema base de `core.db`. Cada cambio posterior se añade al final: una
migración ya publicada no se edita, porque puede estar aplicada en la base de un gimnasio.
"""

from __future__ import annotations

import sqlite3

VERSION_BASE = 1

MIGRACIONES: tuple[tuple[int, tuple[str, ...]], ...] = (
    (2, (
        """CREATE TABLE rutinas_historial (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
            archivada TEXT NOT NULL,
            dias TEXT NOT NULL
        )""",
        "CREATE INDEX idx_historial_socio ON rutinas_historial (socio_id, id DESC)",
        """CREATE TABLE metas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
            tipo TEXT NOT NULL CHECK (tipo IN ('peso', 'carga', 'constancia')),
            ejercicio_id INTEGER REFERENCES ejercicios(id),
            inicial REAL NOT NULL,
            objetivo REAL NOT NULL,
            creada TEXT NOT NULL,
            limite TEXT NOT NULL
        )""",
        "CREATE INDEX idx_metas_socio ON metas (socio_id)",
    )),
    (3, (
        """CREATE TABLE lista_espera (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            clase_id INTEGER NOT NULL REFERENCES clases(id) ON DELETE CASCADE,
            socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
            UNIQUE (clase_id, socio_id)
        )""",
        """CREATE TABLE asistencias (
            socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
            fecha TEXT NOT NULL,
            hora TEXT NOT NULL,
            registrada_por TEXT NOT NULL,
            PRIMARY KEY (socio_id, fecha)
        )""",
        "CREATE INDEX idx_asistencias_fecha ON asistencias (fecha)",
    )),
    # El socio puede responder: `del_socio` dice quién escribió y `leido`, si lo leyó la otra parte.
    (4, ("ALTER TABLE mensajes ADD COLUMN del_socio INTEGER NOT NULL DEFAULT 0",)),
)
VERSION_ACTUAL = MIGRACIONES[-1][0]


def version(conexion: sqlite3.Connection) -> int:
    """Versión del esquema de la base abierta (0 si es anterior a las migraciones)."""
    return int(conexion.execute("PRAGMA user_version").fetchone()[0])


def migrar(conexion: sqlite3.Connection) -> None:
    """Aplica lo que falte. Cada versión entra completa o no entra."""
    for numero, sentencias in ((VERSION_BASE, ()), *MIGRACIONES):
        conexion.commit()
        # El bloqueo va antes de leer la versión: la web y los servidores MCP pueden arrancar a la vez.
        conexion.execute("BEGIN IMMEDIATE")
        try:
            if version(conexion) < numero:
                for sentencia in sentencias:
                    conexion.execute(sentencia)
                conexion.execute(f"PRAGMA user_version = {numero:d}")
            conexion.commit()
        except BaseException:
            conexion.rollback()
            raise
