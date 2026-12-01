"""Pruebas de la lógica de generación de rutinas (CA-04, CA-05, CA-06)."""

from __future__ import annotations

import pytest

from core.errors import ReglaDeNegocioError
from core.models import Dia, Equipo, GrupoMuscular, Medida, Nivel, Socio, SocioIn
from core.planner import construir_rutina, elegir_dias, tipos_de_sesion
from core.repositorio import Repositorio
from core.validacion import MAX_DIAS_ENTRENO, validar_rutina
from tests.conftest import datos_socio

TODOS_LOS_DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]


def _socio(repo: Repositorio, **cambios: object) -> Socio:
    return repo.crear_socio(SocioIn(**datos_socio(**cambios)))


def test_principiante_solo_peso_corporal_no_recibe_barra_ni_nivel_superior(repo: Repositorio) -> None:
    socio = _socio(repo, equipo=[], dias_disponibles=["martes", "jueves"])
    catalogo = repo.listar_ejercicios()
    por_id = {e.id: e for e in catalogo}
    rutina = construir_rutina(socio, catalogo)
    assert [d.dia for d in rutina] == [Dia.MARTES, Dia.JUEVES]
    for sesion in rutina:
        for item in sesion.ejercicios:
            e = por_id[item.ejercicio_id]
            assert e.equipo is Equipo.PESO_CORPORAL
            assert e.nivel is Nivel.PRINCIPIANTE
    validar_rutina(socio, rutina, por_id)


@pytest.mark.parametrize("num_dias", [1, 2, 3, 4, 5])
def test_numero_de_dias_coincide_con_disponibles(repo: Repositorio, num_dias: int) -> None:
    socio = _socio(repo, nivel="avanzado", equipo=["barra", "mancuernas", "polea"], dias_disponibles=TODOS_LOS_DIAS[:num_dias])
    rutina = construir_rutina(socio, repo.listar_ejercicios())
    assert len(rutina) == num_dias
    validar_rutina(socio, rutina, {e.id: e for e in repo.listar_ejercicios()})


@pytest.mark.parametrize("nivel", list(Nivel))
def test_maximo_de_dias_por_nivel(repo: Repositorio, nivel: Nivel) -> None:
    socio = _socio(repo, nivel=nivel.value, dias_disponibles=TODOS_LOS_DIAS)
    rutina = construir_rutina(socio, repo.listar_ejercicios())
    assert len(rutina) == MAX_DIAS_ENTRENO[nivel]
    assert len({d.dia for d in rutina}) == len(rutina)


def test_elegir_dias_espacia_los_dias() -> None:
    dias = elegir_dias(list(Dia), Nivel.PRINCIPIANTE)
    assert dias == [Dia.LUNES, Dia.MIERCOLES, Dia.VIERNES, Dia.DOMINGO]


def test_tipos_de_sesion_segun_dias_y_nivel() -> None:
    assert tipos_de_sesion(3, Nivel.PRINCIPIANTE) == ["cuerpo_completo"] * 3
    assert tipos_de_sesion(3, Nivel.AVANZADO) == ["empuje", "traccion", "pierna"]
    assert len(tipos_de_sesion(6, Nivel.AVANZADO)) == 6


def test_objetivo_cambia_repeticiones_y_agrega_cardio(repo: Repositorio) -> None:
    catalogo = repo.listar_ejercicios()
    por_id = {e.id: e for e in catalogo}
    comunes = {"equipo": ["mancuernas"], "nivel": "intermedio"}
    musculo = construir_rutina(_socio(repo, objetivo="ganar_musculo", **comunes), catalogo)
    grasa = construir_rutina(_socio(repo, objetivo="perder_grasa", **comunes), catalogo)

    def reps(rutina: list, medida: Medida = Medida.REPETICIONES) -> set[int]:
        return {i.repeticiones for d in rutina for i in d.ejercicios if por_id[i.ejercicio_id].medida is medida}

    def grupos(rutina: list) -> set[GrupoMuscular]:
        return {por_id[i.ejercicio_id].grupo_muscular for d in rutina for i in d.ejercicios}

    assert reps(musculo) == {10}
    assert reps(grasa) == {15}
    assert GrupoMuscular.CARDIO not in grupos(musculo)
    assert GrupoMuscular.CARDIO in grupos(grasa)


def test_series_aumentan_con_el_nivel(repo: Repositorio) -> None:
    catalogo = repo.listar_ejercicios()
    series = {}
    for nivel in Nivel:
        socio = _socio(repo, nivel=nivel.value, equipo=["barra", "mancuernas"])
        series[nivel] = max(i.series for d in construir_rutina(socio, catalogo) for i in d.ejercicios)
    assert series[Nivel.PRINCIPIANTE] < series[Nivel.INTERMEDIO] < series[Nivel.AVANZADO]


def test_ejercicios_de_segundos_usan_segundos(repo: Repositorio) -> None:
    catalogo = repo.listar_ejercicios()
    por_id = {e.id: e for e in catalogo}
    socio = _socio(repo, equipo=[])
    for d in construir_rutina(socio, catalogo):
        for i in d.ejercicios:
            if por_id[i.ejercicio_id].medida is Medida.SEGUNDOS:
                assert i.repeticiones == 30


def test_es_determinista_y_sin_ejercicios_repetidos_por_dia(repo: Repositorio) -> None:
    catalogo = repo.listar_ejercicios()
    socio = _socio(repo, nivel="avanzado", equipo=["barra", "mancuernas", "polea", "maquina"], dias_disponibles=TODOS_LOS_DIAS[:5])
    r1, r2 = construir_rutina(socio, catalogo), construir_rutina(socio, catalogo)
    assert r1 == r2
    for sesion in r1:
        ids = [i.ejercicio_id for i in sesion.ejercicios]
        assert len(ids) == len(set(ids))


def test_sin_catalogo_compatible_lanza_error(repo: Repositorio) -> None:
    socio = _socio(repo)
    with pytest.raises(ReglaDeNegocioError):
        construir_rutina(socio, [])
