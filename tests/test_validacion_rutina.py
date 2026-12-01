"""Pruebas de las reglas de validación de rutinas (CA-07)."""

from __future__ import annotations

import pytest

from core.errors import ReglaDeNegocioError
from core.models import Dia, DiaRutina, Ejercicio, Equipo, ItemRutina, Nivel, Socio
from core.repositorio import Repositorio
from core.validacion import validar_rutina


def _id(catalogo: dict[int, Ejercicio], *, equipo: Equipo, nivel: Nivel) -> int:
    return next(e.id for e in catalogo.values() if e.equipo is equipo and e.nivel is nivel)


def _dia(dia: Dia, *ids: int, series: int = 3) -> DiaRutina:
    return DiaRutina(dia=dia, ejercicios=[ItemRutina(ejercicio_id=i, series=series, repeticiones=10) for i in ids])


@pytest.fixture()
def catalogo(repo: Repositorio) -> dict[int, Ejercicio]:
    return {e.id: e for e in repo.listar_ejercicios()}


def test_rutina_valida_pasa(socio: Socio, catalogo: dict[int, Ejercicio]) -> None:
    mancuerna = _id(catalogo, equipo=Equipo.MANCUERNAS, nivel=Nivel.PRINCIPIANTE)
    validar_rutina(socio, [_dia(Dia.LUNES, mancuerna)], catalogo)


@pytest.mark.parametrize("caso", ["vacia", "dia_no_disponible", "dia_repetido", "inexistente", "sin_equipo", "nivel_alto", "series", "ejercicio_repetido"])
def test_rutinas_invalidas_se_rechazan(caso: str, socio: Socio, catalogo: dict[int, Ejercicio]) -> None:
    # El socio fixture: principiante, mancuernas, lunes/miércoles/viernes.
    mancuerna = _id(catalogo, equipo=Equipo.MANCUERNAS, nivel=Nivel.PRINCIPIANTE)
    barra = _id(catalogo, equipo=Equipo.BARRA, nivel=Nivel.INTERMEDIO)
    avanzado = _id(catalogo, equipo=Equipo.PESO_CORPORAL, nivel=Nivel.AVANZADO)
    rutinas = {
        "vacia": [],
        "dia_no_disponible": [_dia(Dia.MARTES, mancuerna)],
        "dia_repetido": [_dia(Dia.LUNES, mancuerna), _dia(Dia.LUNES, mancuerna)],
        "inexistente": [_dia(Dia.LUNES, 99999)],
        "sin_equipo": [_dia(Dia.LUNES, barra)],
        "nivel_alto": [_dia(Dia.LUNES, avanzado)],
        "series": [_dia(Dia.LUNES, mancuerna, series=8)],
        "ejercicio_repetido": [_dia(Dia.LUNES, mancuerna, mancuerna)],
    }
    with pytest.raises(ReglaDeNegocioError) as exc:
        validar_rutina(socio, rutinas[caso], catalogo)
    assert str(exc.value)  # mensaje claro y no vacío
