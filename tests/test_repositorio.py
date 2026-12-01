"""Pruebas del repositorio SQLite y la semilla de ejercicios (CA-03, CA-08)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from core.catalogo import CATALOGO_SEMILLA
from core.models import (
    Dia,
    DiaRutina,
    Equipo,
    GrupoMuscular,
    ItemRutina,
    Nivel,
    ProgresoIn,
    Socio,
    SocioIn,
)
from core.repositorio import Repositorio
from tests.conftest import datos_socio


def test_semilla_tiene_entre_28_y_40_ejercicios_y_es_idempotente(db_path: Path) -> None:
    Repositorio(db_path)
    repo = Repositorio(db_path)  # segunda inicialización no duplica
    ejercicios = repo.listar_ejercicios()
    assert 28 <= len(ejercicios) <= 40
    assert len(ejercicios) == len(CATALOGO_SEMILLA)


def test_grupos_basicos_tienen_opcion_sin_equipo() -> None:
    con_peso_corporal = {g for _, g, e, _, _ in CATALOGO_SEMILLA if e is Equipo.PESO_CORPORAL}
    for g in (GrupoMuscular.PECHO, GrupoMuscular.PIERNAS, GrupoMuscular.CORE, GrupoMuscular.CARDIO):
        assert g in con_peso_corporal


def test_filtros_de_ejercicios(repo: Repositorio) -> None:
    pecho = repo.listar_ejercicios(grupo=GrupoMuscular.PECHO)
    assert pecho and all(e.grupo_muscular is GrupoMuscular.PECHO for e in pecho)
    barra_avanzada = repo.listar_ejercicios(equipo=Equipo.BARRA, nivel=Nivel.AVANZADO)
    assert barra_avanzada and all(
        e.equipo is Equipo.BARRA and e.nivel is Nivel.AVANZADO for e in barra_avanzada
    )


def test_crear_y_obtener_socio(repo: Repositorio) -> None:
    creado = repo.crear_socio(SocioIn(**datos_socio()))
    assert creado.id >= 1
    assert repo.obtener_socio(creado.id) == creado
    assert repo.obtener_socio(9999) is None


def test_consultas_parametrizadas_no_interpretan_sql(repo: Repositorio) -> None:
    creado = repo.crear_socio(SocioIn(**datos_socio(nombre="Robert O'Neil")))
    assert repo.obtener_socio(creado.id).nombre == "Robert O'Neil"  # type: ignore[union-attr]
    assert repo.obtener_socio("1 OR 1=1") is None  # type: ignore[arg-type]


def test_rutina_se_reemplaza(repo: Repositorio, socio: Socio) -> None:
    ej = repo.listar_ejercicios()
    repo.reemplazar_rutina(
        socio.id,
        [DiaRutina(dia=Dia.LUNES, ejercicios=[ItemRutina(ejercicio_id=ej[0].id, series=3, repeticiones=10)])],
    )
    repo.reemplazar_rutina(
        socio.id,
        [DiaRutina(dia=Dia.VIERNES, ejercicios=[ItemRutina(ejercicio_id=ej[1].id, series=2, repeticiones=12)])],
    )
    rutina = repo.obtener_rutina(socio.id)
    assert [d.dia for d in rutina] == [Dia.VIERNES]
    assert rutina[0].ejercicios[0].nombre == ej[1].nombre
    assert [s.id for s in repo.socios_que_entrenan(Dia.VIERNES)] == [socio.id]
    assert repo.socios_que_entrenan(Dia.LUNES) == []


def test_progreso_upsert_y_orden(repo: Repositorio, socio: Socio) -> None:
    def registrar(fecha: date, peso: float, hecho: bool, notas: str | None = None) -> None:
        repo.guardar_progreso(
            socio.id,
            ProgresoIn(fecha=fecha, peso_kg=peso, entrenamiento_completado=hecho, notas=notas),
        )

    registrar(date(2025, 1, 1), 70, False)
    registrar(date(2025, 1, 3), 69, True)
    registrar(date(2025, 1, 1), 71, True, "ok")  # misma fecha: actualiza
    registros = repo.listar_progreso(socio.id, None, None, 10)
    assert [r.fecha for r in registros] == [date(2025, 1, 3), date(2025, 1, 1)]
    assert registros[1].peso_kg == 71 and registros[1].notas == "ok"
    assert len(repo.listar_progreso(socio.id, date(2025, 1, 2), None, 10)) == 1
