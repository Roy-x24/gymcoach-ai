"""Récords y sobrecarga progresiva (core/progresion.py) y su servicio."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from core.errors import AccesoDenegadoError, ReglaDeNegocioError
from core.models import (
    EntrenoIn,
    Ejercicio,
    Equipo,
    GrupoMuscular,
    Medida,
    Nivel,
    SerieIn,
    SerieRegistrada,
    SocioIn,
)
from core.progresion import Accion, calcular_progresion, e1rm, records_nuevos, sugerir
from core.repositorio import Repositorio
from mcp_server.services import GymService
from tests.conftest import datos_socio

HOY = date(2026, 6, 15)
BANCA = Ejercicio(id=1, nombre="Press de banca con barra", grupo_muscular=GrupoMuscular.PECHO,
                  equipo=Equipo.BARRA, nivel=Nivel.INTERMEDIO)
CURL = Ejercicio(id=2, nombre="Curl con mancuernas", grupo_muscular=GrupoMuscular.BICEPS,
                 equipo=Equipo.MANCUERNAS, nivel=Nivel.PRINCIPIANTE)
FLEXIONES = Ejercicio(id=3, nombre="Flexiones de brazos", grupo_muscular=GrupoMuscular.PECHO,
                      equipo=Equipo.PESO_CORPORAL, nivel=Nivel.PRINCIPIANTE)
PLANCHA = Ejercicio(id=4, nombre="Plancha", grupo_muscular=GrupoMuscular.CORE,
                    equipo=Equipo.PESO_CORPORAL, nivel=Nivel.PRINCIPIANTE, medida=Medida.SEGUNDOS)
CATALOGO = {e.id: e for e in (BANCA, CURL, FLEXIONES, PLANCHA)}


def sesion(dias_atras: int, ejercicio: int, reps: list[int], carga: float | None) -> list[SerieRegistrada]:
    fecha = HOY - timedelta(days=dias_atras)
    return [
        SerieRegistrada(fecha=fecha, ejercicio_id=ejercicio, serie=i, repeticiones=r, carga_kg=carga)
        for i, r in enumerate(reps, start=1)
    ]


def progresion(series: list[SerieRegistrada], ejercicio: int = 1, objetivo: tuple[int, int] = (3, 8)):  # type: ignore[no-untyped-def]
    resultado = calcular_progresion(series, CATALOGO, {ejercicio: objetivo})
    return next(p for p in resultado if p.ejercicio_id == ejercicio)


def test_e1rm_usa_epley_y_limita_las_repeticiones() -> None:
    assert e1rm(100, 5) == 116.7
    assert e1rm(100, 30) == e1rm(100, 15)  # series largas no inflan el 1RM


# --------------------------------------------------------------- sobrecarga progresiva


def test_sin_registros_sugiere_empezar_sin_inventar_cargas() -> None:
    p = progresion([])
    assert p.sugerencia.accion is Accion.EMPEZAR and p.sugerencia.carga_kg is None and p.sesiones == []


def test_completar_todo_sube_la_carga_un_incremento_segun_el_equipo() -> None:
    assert progresion(sesion(7, 1, [8, 8, 8], 60)).sugerencia.carga_kg == 62.5  # barra: +2,5
    assert progresion(sesion(7, 2, [8, 8, 8], 10), 2).sugerencia.carga_kg == 12  # mancuernas: +2


def test_faltar_repeticiones_mantiene_la_carga() -> None:
    s = progresion(sesion(7, 1, [8, 7, 6], 60)).sugerencia
    assert s.accion is Accion.MANTENER and s.carga_kg == 60


def test_dos_sesiones_seguidas_sin_completar_con_la_misma_carga_baja_un_10_por_ciento() -> None:
    series = sesion(14, 1, [8, 6, 5], 60) + sesion(7, 1, [8, 7, 5], 60)
    s = progresion(series).sugerencia
    assert s.accion is Accion.BAJAR and s.carga_kg == 54


def test_si_cambio_la_carga_no_se_baja_aunque_fallara_antes() -> None:
    series = sesion(14, 1, [8, 6, 5], 55) + sesion(7, 1, [8, 7, 5], 60)
    assert progresion(series).sugerencia.accion is Accion.MANTENER


def test_sin_carga_progresa_en_repeticiones() -> None:
    s = progresion(sesion(7, 3, [12, 12, 12], None), 3, (3, 12)).sugerencia
    assert s.accion is Accion.SUBIR and s.carga_kg is None and s.repeticiones == 14


def test_por_tiempo_progresa_en_segundos() -> None:
    s = progresion(sesion(7, 4, [30, 30], None), 4, (2, 30)).sugerencia
    assert s.accion is Accion.SUBIR and s.repeticiones == 35 and "s" in s.texto


# ---------------------------------------------------------------------- récords


def test_records_de_carga_e1rm_y_repeticiones() -> None:
    series = sesion(14, 1, [8, 8, 8], 60) + sesion(7, 1, [6, 5, 5], 70)
    r = progresion(series).records
    assert r.carga and r.carga.valor == 70 and r.carga.repeticiones == 6
    assert r.e1rm and r.e1rm.valor == e1rm(70, 6)
    assert r.repeticiones and r.repeticiones.valor == 8


def test_a_igual_carga_el_record_es_el_de_mas_repeticiones() -> None:
    series = sesion(14, 1, [5, 5], 60) + sesion(7, 1, [8, 4], 60)
    assert progresion(series).records.carga.repeticiones == 8  # type: ignore[union-attr]


def test_la_primera_sesion_no_cuenta_como_record_nuevo() -> None:
    antes: dict = {}
    despues = calcular_progresion(sesion(0, 1, [8], 60), CATALOGO, {})
    assert records_nuevos(antes, despues) == []


def test_superar_la_mejor_carga_es_record_nuevo_y_repetirla_no() -> None:
    antes = {p.ejercicio_id: p.records for p in calcular_progresion(sesion(7, 1, [8], 60), CATALOGO, {})}
    mejor = calcular_progresion(sesion(7, 1, [8], 60) + sesion(0, 1, [8], 62.5), CATALOGO, {})
    nuevos = records_nuevos(antes, mejor)
    assert len(nuevos) == 1 and "62,5 kg" in nuevos[0].texto and "Press de banca" in nuevos[0].texto
    igual = calcular_progresion(sesion(7, 1, [8], 60) + sesion(0, 1, [8], 60), CATALOGO, {})
    assert records_nuevos(antes, igual) == []


def test_record_de_repeticiones_sin_carga() -> None:
    antes = {p.ejercicio_id: p.records for p in calcular_progresion(sesion(7, 3, [10], None), CATALOGO, {})}
    despues = calcular_progresion(sesion(7, 3, [10], None) + sesion(0, 3, [14], None), CATALOGO, {})
    assert "14 repeticiones" in records_nuevos(antes, despues)[0].texto


# ------------------------------------------------------------------- validación


def test_la_carga_debe_ser_positiva_y_acotada() -> None:
    for carga in (0, -5, 501):
        with pytest.raises(ValidationError):
            SerieIn(ejercicio_id=1, serie=1, repeticiones=8, carga_kg=carga)


def test_no_se_aceptan_series_repetidas_ni_fechas_futuras() -> None:
    serie = {"ejercicio_id": 1, "serie": 1, "repeticiones": 8}
    with pytest.raises(ValidationError):
        EntrenoIn(fecha=date.today(), series=[serie, serie])
    with pytest.raises(ValidationError):
        EntrenoIn(fecha=date.today() + timedelta(days=1), series=[serie])


# ----------------------------------------------------------------------- servicio


@pytest.fixture()
def servicio(repo: Repositorio) -> tuple[GymService, int, int]:
    a = repo.crear_socio(SocioIn(**datos_socio())).id
    b = repo.crear_socio(SocioIn(**datos_socio(nombre="Beto Gómez"))).id
    return GymService(repo, a), a, b


def _id(repo_servicio: GymService, nombre: str) -> int:
    return next(e["id"] for e in repo_servicio.listar_ejercicios(None, None, None)["ejercicios"] if e["nombre"] == nombre)


def test_el_servicio_guarda_series_y_avisa_de_records(servicio: tuple[GymService, int, int]) -> None:
    svc, a, _ = servicio
    ej = _id(svc, "Press con mancuernas en banco")
    primero = EntrenoIn(fecha=date.today() - timedelta(days=7),
                        series=[SerieIn(ejercicio_id=ej, serie=1, repeticiones=10, carga_kg=10)])
    assert svc.registrar_series(a, primero) == {"guardadas": 1, "records_nuevos": []}
    segundo = EntrenoIn(fecha=date.today(), series=[SerieIn(ejercicio_id=ej, serie=1, repeticiones=10, carga_kg=12)])
    resultado = svc.registrar_series(a, segundo)
    assert len(resultado["records_nuevos"]) == 1
    cargas = svc.consultar_cargas(a, "press con mancuernas")["ejercicios"]
    assert len(cargas) == 1 and cargas[0]["records"]["carga"]["valor"] == 12
    assert len(cargas[0]["sesiones"]) == 2


def test_guardar_dos_veces_el_mismo_dia_reemplaza_en_vez_de_duplicar(servicio: tuple[GymService, int, int]) -> None:
    svc, a, _ = servicio
    ej = _id(svc, "Press con mancuernas en banco")
    for carga in (10, 14):
        svc.registrar_series(a, EntrenoIn(fecha=date.today(),
                                          series=[SerieIn(ejercicio_id=ej, serie=1, repeticiones=8, carga_kg=carga)]))
    sesiones = svc.consultar_cargas(a)["ejercicios"][0]["sesiones"]
    assert len(sesiones) == 1 and sesiones[0]["carga_max"] == 14


def test_ejercicio_inexistente_se_rechaza(servicio: tuple[GymService, int, int]) -> None:
    svc, a, _ = servicio
    with pytest.raises(ReglaDeNegocioError):
        svc.registrar_series(a, EntrenoIn(fecha=date.today(), series=[SerieIn(ejercicio_id=9999, serie=1, repeticiones=5)]))


def test_las_cargas_son_privadas_por_socio(servicio: tuple[GymService, int, int]) -> None:
    svc, a, b = servicio
    ej = _id(svc, "Press con mancuernas en banco")
    svc.registrar_series(a, EntrenoIn(fecha=date.today(),
                                      series=[SerieIn(ejercicio_id=ej, serie=1, repeticiones=8, carga_kg=20)]))
    with pytest.raises(AccesoDenegadoError):
        svc.consultar_cargas(b)
    with pytest.raises(AccesoDenegadoError):
        svc.registrar_series(b, EntrenoIn(fecha=date.today(), series=[SerieIn(ejercicio_id=ej, serie=1, repeticiones=1)]))


def test_la_rutina_aporta_el_objetivo_aunque_no_haya_series(repo: Repositorio) -> None:
    from core.planner import construir_rutina
    from core.models import Socio
    socio = repo.crear_socio(SocioIn(**datos_socio()))
    svc = GymService(repo, socio.id)
    svc.guardar_rutina(socio.id, construir_rutina(Socio(**svc.obtener_socio(socio.id)), repo.listar_ejercicios()))
    ejercicios = svc.consultar_cargas(socio.id)["ejercicios"]
    assert ejercicios and all(e["sesiones"] == [] and e["sugerencia"]["accion"] == "empezar" for e in ejercicios)
