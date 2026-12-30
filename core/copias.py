"""Copias de seguridad: base de datos y fotos en un solo `.zip`.

La base se copia con la API de respaldo de SQLite, así que es coherente aunque la app esté en uso.
"""

from __future__ import annotations

import re
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

from core.errors import NoEncontradoError, ReglaDeNegocioError

CARPETA = "copias"
BASE_EN_ZIP = "base.db"
DIARIAS_MAX = 14
_FOTO = re.compile(r"fotos/\d+/[0-9a-f]{32}\.(jpg|png|webp)")


def carpeta_de(ruta_db: Path | str) -> Path:
    """Carpeta de copias, junto a la base de datos."""
    return Path(ruta_db).parent / CARPETA


def _comprobar(ruta: Path) -> None:
    """Falla si el archivo no es una base de GymCoach íntegra."""
    try:
        with closing(sqlite3.connect(ruta)) as base:
            integra = base.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            tiene_socios = base.execute("SELECT 1 FROM sqlite_master WHERE name = 'socios'").fetchone()
    except sqlite3.DatabaseError:
        integra, tiene_socios = False, None
    if not integra or not tiene_socios:
        raise ReglaDeNegocioError("La copia está dañada o no es de GymCoach.")


def _clonar(origen: Path, destino: Path) -> None:
    with closing(sqlite3.connect(origen)) as a, closing(sqlite3.connect(destino)) as b:
        a.backup(b)


def crear(ruta_db: Path | str, tipo: str = "manual") -> Path:
    """Crea y comprueba una copia; devuelve su ruta."""
    ruta, carpeta = Path(ruta_db), carpeta_de(ruta_db)
    if not ruta.is_file():
        raise NoEncontradoError("Todavía no hay una base de datos que copiar.")
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / f"gymcoach-{tipo}-{datetime.now():%Y%m%d-%H%M%S-%f}.zip"
    parcial = destino.with_suffix(".parcial")
    with tempfile.TemporaryDirectory() as temporal:
        base = Path(temporal) / BASE_EN_ZIP
        _clonar(ruta, base)
        _comprobar(base)
        try:
            with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED) as paquete:
                paquete.write(base, BASE_EN_ZIP)
                for foto in sorted((ruta.parent / "fotos").glob("*/*")):
                    nombre = foto.relative_to(ruta.parent).as_posix()
                    if _FOTO.fullmatch(nombre):
                        paquete.write(foto, nombre)
            parcial.replace(destino)  # una copia a medias nunca parece terminada
        finally:
            parcial.unlink(missing_ok=True)
    return destino


def listar(ruta_db: Path | str) -> list[Path]:
    """Copias disponibles, de la más reciente a la más antigua."""
    return sorted(carpeta_de(ruta_db).glob("gymcoach-*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)


def diaria(ruta_db: Path | str, hoy: date) -> Path | None:
    """Hace la copia de hoy si falta y conserva solo las últimas diarias."""
    carpeta = carpeta_de(ruta_db)
    if any(carpeta.glob(f"gymcoach-diaria-{hoy:%Y%m%d}-*.zip")):
        return None
    nueva = crear(ruta_db, "diaria")
    for vieja in sorted(carpeta.glob("gymcoach-diaria-*.zip"), reverse=True)[DIARIAS_MAX:]:
        vieja.unlink()
    return nueva


def restaurar(copia: Path | str, ruta_db: Path | str) -> Path:
    """Restaura una copia. Antes guarda el estado actual y devuelve la ruta de esa copia previa."""
    origen, ruta = Path(copia), Path(ruta_db)
    if not origen.is_file():
        raise NoEncontradoError("No existe esa copia.")
    with tempfile.TemporaryDirectory() as temporal:
        base = Path(temporal) / BASE_EN_ZIP
        try:
            with zipfile.ZipFile(origen) as paquete:
                if paquete.testzip() is not None:
                    raise ReglaDeNegocioError("La copia está dañada o no es de GymCoach.")
                base.write_bytes(paquete.read(BASE_EN_ZIP))
                _comprobar(base)
                previa = crear(ruta, "antes-de-restaurar")
                # Solo nombres con la forma que genera la app: un zip manipulado no escribe fuera de `fotos/`.
                for nombre in filter(_FOTO.fullmatch, paquete.namelist()):
                    destino = ruta.parent / nombre
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    destino.write_bytes(paquete.read(nombre))
        except (zipfile.BadZipFile, KeyError) as error:
            raise ReglaDeNegocioError("La copia está dañada o no es de GymCoach.") from error
        _clonar(base, ruta)
    return previa
