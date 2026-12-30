"""Migraciones y copias de seguridad."""

from __future__ import annotations

import sqlite3
import zipfile
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

import pytest

from core import copias
from core.db import ESQUEMA, init_db, transaccion
from core.errors import ReglaDeNegocioError
from core.migraciones import MIGRACIONES, VERSION_ACTUAL, migrar, version
from core.models import SocioIn
from core.repositorio import Repositorio
from tests.conftest import datos_socio

FOTO = "a" * 32 + ".jpg"


def _base_antigua(ruta: Path) -> None:
    with closing(sqlite3.connect(ruta)) as c:
        c.executescript(ESQUEMA)
        c.execute(
            "INSERT INTO socios (nombre, edad, peso_kg, altura_cm, nivel, objetivo, dias_disponibles, equipo) "
            "VALUES ('Ana', 30, 60, 165, 'principiante', 'resistencia', '[\"lunes\"]', '[\"peso_corporal\"]')"
        )
        c.commit()


def test_una_base_antigua_migra_sin_perder_datos_y_deja_copia(db_path: Path) -> None:
    _base_antigua(db_path)
    repo = Repositorio(db_path)
    assert repo.obtener_socio(1).nombre == "Ana"  # type: ignore[union-attr]
    with transaccion(db_path) as c:
        assert version(c) == VERSION_ACTUAL
        assert c.execute("SELECT COUNT(*) FROM metas").fetchone()[0] == 0
    assert [p.name.startswith("gymcoach-antes-de-migrar-") for p in copias.listar(db_path)] == [True]
    init_db(db_path)
    assert len(copias.listar(db_path)) == 1  # al día: no repite la copia


def test_una_migracion_que_falla_no_deja_nada_a_medias(db_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    init_db(db_path)
    rota = (*MIGRACIONES, (99, ("CREATE TABLE a_medias (x)", "ESTO NO ES SQL")))
    monkeypatch.setattr("core.migraciones.MIGRACIONES", rota)
    with closing(sqlite3.connect(db_path)) as c:
        with pytest.raises(sqlite3.OperationalError):
            migrar(c)
        assert version(c) == VERSION_ACTUAL
        assert c.execute("SELECT 1 FROM sqlite_master WHERE name = 'a_medias'").fetchone() is None


def test_restaurar_devuelve_datos_y_fotos(repo: Repositorio, db_path: Path) -> None:
    socio = repo.crear_socio(SocioIn(**datos_socio()))
    foto = db_path.parent / "fotos" / str(socio.id) / FOTO
    foto.parent.mkdir(parents=True)
    foto.write_bytes(b"imagen")
    copia = copias.crear(db_path)
    repo.eliminar_socio(socio.id)
    foto.unlink()
    previa = copias.restaurar(copia, db_path)
    assert repo.obtener_socio(socio.id) is not None and foto.read_bytes() == b"imagen"
    copias.restaurar(previa, db_path)  # lo que había antes de restaurar también se recupera
    assert repo.obtener_socio(socio.id) is None


def test_una_copia_manipulada_no_escribe_fuera_ni_cambia_la_base(repo: Repositorio, db_path: Path) -> None:
    repo.crear_socio(SocioIn(**datos_socio()))
    buena = copias.crear(db_path)
    with zipfile.ZipFile(buena, "a") as z:
        z.writestr("fotos/../../fuera.txt", "x")
    copias.restaurar(buena, db_path)
    assert not (db_path.parent.parent / "fuera.txt").exists() and not (db_path.parent / "fuera.txt").exists()
    mala = db_path.parent / "mala.zip"
    with zipfile.ZipFile(mala, "w") as z:
        z.writestr(copias.BASE_EN_ZIP, b"no soy una base")
    with pytest.raises(ReglaDeNegocioError):
        copias.restaurar(mala, db_path)
    assert len(repo.listar_socios()) == 1


def test_la_copia_diaria_se_hace_una_vez_y_se_limpian_las_viejas(repo: Repositorio, db_path: Path) -> None:
    carpeta = copias.carpeta_de(db_path)
    carpeta.mkdir()
    for i in range(1, copias.DIARIAS_MAX + 3):
        dia = date.today() - timedelta(days=i)
        (carpeta / f"gymcoach-diaria-{dia:%Y%m%d}-000000-000000.zip").write_bytes(b"")
    manual = copias.crear(db_path)
    assert copias.diaria(db_path, date.today()) is not None
    assert copias.diaria(db_path, date.today()) is None
    assert len(list(carpeta.glob("gymcoach-diaria-*.zip"))) == copias.DIARIAS_MAX and manual.exists()
