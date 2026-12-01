"""Fixtures compartidas de las pruebas."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from core.models import Socio, SocioIn
from core.repositorio import Repositorio


def datos_socio(**cambios: Any) -> dict[str, Any]:
    """Datos válidos de un socio; `cambios` sobrescribe campos."""
    base: dict[str, Any] = {
        "nombre": "Ana Pérez",
        "edad": 30,
        "peso_kg": 65.5,
        "altura_cm": 165,
        "nivel": "principiante",
        "objetivo": "perder_grasa",
        "dias_disponibles": ["lunes", "miercoles", "viernes"],
        "equipo": ["mancuernas"],
    }
    base.update(cambios)
    return base


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    """Ruta de una base de datos temporal."""
    return tmp_path / "test.db"


@pytest.fixture()
def repo(db_path: Path) -> Repositorio:
    """Repositorio sobre una base temporal con el catálogo cargado."""
    return Repositorio(db_path)


@pytest.fixture()
def socio(repo: Repositorio) -> Socio:
    """Un socio principiante ya creado."""
    return repo.crear_socio(SocioIn(**datos_socio()))
