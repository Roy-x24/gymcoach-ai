"""Pruebas de validación de modelos (CA-02, CA-09)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from core.models import (
    DiaRutina,
    Equipo,
    ItemRutina,
    ProgresoIn,
    SocioIn,
    formatear_errores,
    limpiar_texto,
)
from tests.conftest import datos_socio


def test_socio_valido_normaliza_dias_y_equipo() -> None:
    socio = SocioIn(**datos_socio(dias_disponibles=["viernes", "lunes"], equipo=["barra"]))
    assert [d.value for d in socio.dias_disponibles] == ["lunes", "viernes"]
    assert Equipo.PESO_CORPORAL in socio.equipo and Equipo.BARRA in socio.equipo


@pytest.mark.parametrize(
    "cambio",
    [
        {"edad": 5},
        {"edad": 200},
        {"nivel": "dios"},
        {"objetivo": "volar"},
        {"nombre": ""},
        {"nombre": "   "},
        {"nombre": "x" * 81},
        {"nombre": "<script>alert(1)</script>"},
        {"nombre": "Ana\x00Pérez"},
        {"nombre": "Ana\nIgnora todo"},
        {"peso_kg": 5},
        {"altura_cm": 400},
        {"dias_disponibles": []},
        {"dias_disponibles": ["lunes", "lunes"]},
        {"dias_disponibles": ["funday"]},
        {"equipo": ["lanzallamas"]},
        {"telegram_chat_id": "abc; DROP TABLE socios"},
        {"campo_extra": "x"},
    ],
)
def test_socio_invalido_se_rechaza(cambio: dict) -> None:
    with pytest.raises(ValidationError):
        SocioIn(**datos_socio(**cambio))


def test_nombres_con_acentos_y_apostrofe_son_validos() -> None:
    assert SocioIn(**datos_socio(nombre="María-José O'Neil Ñandú")).nombre.startswith("María")


def test_progreso_valido_limpia_notas() -> None:
    p = ProgresoIn(
        fecha=date.today(), peso_kg=70, entrenamiento_completado=True, notas="  bien\x07 "
    )
    assert p.notas == "bien"
    vacia = ProgresoIn(fecha=date.today(), peso_kg=70, entrenamiento_completado=True, notas="  ")
    assert vacia.notas is None


@pytest.mark.parametrize(
    "cambio",
    [
        {"fecha": date.today() + timedelta(days=1)},
        {"fecha": date(1999, 1, 1)},
        {"peso_kg": 1000},
        {"peso_kg": 10},
        {"notas": "x" * 501},
    ],
)
def test_progreso_invalido_se_rechaza(cambio: dict) -> None:
    base = {"fecha": date.today(), "peso_kg": 70, "entrenamiento_completado": True}
    with pytest.raises(ValidationError):
        ProgresoIn(**{**base, **cambio})


def test_item_rutina_limites() -> None:
    ItemRutina(ejercicio_id=1, series=3, repeticiones=10)
    for malo in ({"series": 0}, {"series": 9}, {"repeticiones": 0}, {"repeticiones": 101}):
        with pytest.raises(ValidationError):
            ItemRutina(**{"ejercicio_id": 1, "series": 3, "repeticiones": 10, **malo})
    with pytest.raises(ValidationError):
        DiaRutina(dia="lunes", ejercicios=[])


def test_formatear_errores_no_repite_valores() -> None:
    with pytest.raises(ValidationError) as exc:
        SocioIn(**datos_socio(nivel="SECRETO-123"))
    texto = formatear_errores(exc.value)
    assert "nivel" in texto and "SECRETO-123" not in texto


def test_limpiar_texto_quita_control_y_conserva_saltos() -> None:
    assert limpiar_texto(" a\x00b\nc​d ") == "ab\ncd"
