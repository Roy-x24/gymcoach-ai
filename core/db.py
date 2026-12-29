"""Conexión SQLite, esquema y carga del catálogo semilla."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from core import copias
from core.catalogo import CATALOGO_SEMILLA
from core.migraciones import VERSION_ACTUAL, migrar, version
from core.permisos import ROLES_SEMILLA

ESQUEMA = """
CREATE TABLE IF NOT EXISTS socios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    edad INTEGER NOT NULL,
    peso_kg REAL NOT NULL,
    altura_cm REAL NOT NULL,
    nivel TEXT NOT NULL,
    objetivo TEXT NOT NULL,
    dias_disponibles TEXT NOT NULL,
    equipo TEXT NOT NULL,
    telegram_chat_id TEXT,
    sexo TEXT NOT NULL DEFAULT 'no_indicar'
);
CREATE TABLE IF NOT EXISTS cuentas (
    socio_id INTEGER PRIMARY KEY REFERENCES socios(id) ON DELETE CASCADE,
    correo TEXT NOT NULL UNIQUE,
    clave_hash TEXT,
    google_sub TEXT UNIQUE,
    rol TEXT NOT NULL DEFAULT 'socio'
);
CREATE TABLE IF NOT EXISTS mensajes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
    autor TEXT NOT NULL,
    texto TEXT NOT NULL,
    fecha TEXT NOT NULL,
    leido INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pagos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
    plan TEXT NOT NULL,
    monto REAL NOT NULL,
    desde TEXT NOT NULL,
    hasta TEXT NOT NULL,
    registrado_por TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    inicio TEXT NOT NULL,
    cupo INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS reservas (
    clase_id INTEGER NOT NULL REFERENCES clases(id) ON DELETE CASCADE,
    socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
    PRIMARY KEY (clase_id, socio_id)
);
CREATE TABLE IF NOT EXISTS roles (
    nombre TEXT PRIMARY KEY,
    descripcion TEXT NOT NULL DEFAULT '',
    permisos TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS auditoria (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    actor TEXT NOT NULL,
    accion TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ejercicios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL UNIQUE,
    grupo_muscular TEXT NOT NULL,
    equipo TEXT NOT NULL,
    nivel TEXT NOT NULL,
    medida TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rutina_ejercicios (
    socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
    dia TEXT NOT NULL,
    orden INTEGER NOT NULL,
    ejercicio_id INTEGER NOT NULL REFERENCES ejercicios(id),
    series INTEGER NOT NULL,
    repeticiones INTEGER NOT NULL,
    PRIMARY KEY (socio_id, dia, orden)
);
CREATE TABLE IF NOT EXISTS progreso (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    peso_kg REAL NOT NULL,
    entrenamiento_completado INTEGER NOT NULL,
    notas TEXT,
    UNIQUE (socio_id, fecha)
);
CREATE TABLE IF NOT EXISTS series (
    socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    ejercicio_id INTEGER NOT NULL REFERENCES ejercicios(id),
    serie INTEGER NOT NULL,
    repeticiones INTEGER NOT NULL,
    carga_kg REAL,
    PRIMARY KEY (socio_id, fecha, ejercicio_id, serie)
);
CREATE TABLE IF NOT EXISTS medidas (
    socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    cintura_cm REAL, pecho_cm REAL, brazo_cm REAL, muslo_cm REAL, grasa_pct REAL,
    PRIMARY KEY (socio_id, fecha)
);
CREATE TABLE IF NOT EXISTS fotos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    archivo TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS comidas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    momento TEXT NOT NULL,
    descripcion TEXT NOT NULL,
    kcal INTEGER NOT NULL,
    proteina_g REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_comidas_socio_fecha ON comidas (socio_id, fecha);
CREATE TABLE IF NOT EXISTS agua (
    socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    ml INTEGER NOT NULL,
    PRIMARY KEY (socio_id, fecha)
);
CREATE TABLE IF NOT EXISTS descargas (
    socio_id INTEGER NOT NULL REFERENCES socios(id) ON DELETE CASCADE,
    inicio TEXT NOT NULL,
    PRIMARY KEY (socio_id, inicio)
);
CREATE INDEX IF NOT EXISTS idx_series_socio_ejercicio ON series (socio_id, ejercicio_id, fecha);
CREATE INDEX IF NOT EXISTS idx_progreso_socio_fecha ON progreso (socio_id, fecha DESC);
"""


def conectar(ruta: Path | str) -> sqlite3.Connection:
    """Abre una conexión con filas tipo diccionario y claves foráneas activas."""
    conexion = sqlite3.connect(str(ruta))
    conexion.row_factory = sqlite3.Row
    conexion.execute("PRAGMA foreign_keys = ON")
    return conexion


@contextmanager
def transaccion(ruta: Path | str) -> Iterator[sqlite3.Connection]:
    """Abre una conexión, confirma al salir y revierte ante cualquier excepción."""
    conexion = conectar(ruta)
    try:
        with conexion:
            yield conexion
    finally:
        conexion.close()


def _copiar_antes_de_migrar(ruta: Path) -> None:
    """Guarda una copia si la base tiene socios y su esquema es antiguo."""
    if not ruta.is_file():
        return
    with transaccion(ruta) as conexion:
        existe = conexion.execute("SELECT 1 FROM sqlite_master WHERE name = 'socios'").fetchone()
        pendiente = bool(existe) and version(conexion) < VERSION_ACTUAL
        con_datos = pendiente and conexion.execute("SELECT 1 FROM socios LIMIT 1").fetchone()
    if con_datos:
        copias.crear(ruta, "antes-de-migrar")


def init_db(ruta: Path | str) -> None:
    """Crea el esquema, aplica las migraciones y carga el catálogo semilla (idempotente)."""
    if str(ruta) != ":memory:":
        Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        _copiar_antes_de_migrar(Path(ruta))
    with transaccion(ruta) as conexion:
        conexion.executescript(ESQUEMA)
        # Bases creadas antes de guardar el sexo en el perfil.
        if "sexo" not in {f["name"] for f in conexion.execute("PRAGMA table_info(socios)")}:
            conexion.execute("ALTER TABLE socios ADD COLUMN sexo TEXT NOT NULL DEFAULT 'no_indicar'")
        # Bases creadas antes de que las cuentas tuvieran rol.
        if "rol" not in {f["name"] for f in conexion.execute("PRAGMA table_info(cuentas)")}:
            conexion.execute("ALTER TABLE cuentas ADD COLUMN rol TEXT NOT NULL DEFAULT 'socio'")
        migrar(conexion)
        # Los roles de ejemplo solo se crean la primera vez: lo que se borre no reaparece.
        if not conexion.execute("SELECT 1 FROM roles LIMIT 1").fetchone():
            conexion.executemany(
                "INSERT INTO roles (nombre, descripcion, permisos) VALUES (?, ?, ?)",
                [(n, d, ",".join(p)) for n, d, p in ROLES_SEMILLA],
            )
        conexion.executemany(
            "INSERT OR IGNORE INTO ejercicios (nombre, grupo_muscular, equipo, nivel, medida) "
            "VALUES (?, ?, ?, ?, ?)",
            [(n, g.value, e.value, nv.value, m.value) for n, g, e, nv, m in CATALOGO_SEMILLA],
        )
