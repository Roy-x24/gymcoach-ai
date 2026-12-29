"""Confirmación de cambios del agente y avance en vivo del chat."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from agent.agent import limpiar_argumentos
from agent.propuestas import CANCELADA, DESACTUALIZADA, es_no, es_si
from core.models import ProgresoIn
from core.repositorio import Repositorio
from tests.fakes import llamar, texto
from tests.test_multiagente import anyio_backend, sistema  # noqa: F401  (fixture)
from tests.test_web import CSRF, Entorno, entorno  # noqa: F401  (fixture)

PESE = "hoy pesé 70 y completé mi entreno"


def registrar():  # type: ignore[no-untyped-def]
    return llamar("registrar_progreso", peso_kg=70, entrenamiento_completado=True)


@pytest.mark.parametrize("mensaje,si,no", [
    ("sí", True, False), ("Sí, confirmo.", True, False), ("dale", True, False), ("ok gracias", True, False),
    ("no", False, True), ("No, gracias", False, True), ("cancela", False, True),
    ("sí, pero cambia el lunes", False, False), ("no sé, ¿qué me recomiendas?", False, False),
    ("si peso 80 qué pasa", False, False), ("sí y borra lo de ayer", False, False),
])
def test_solo_un_si_o_un_no_claros_cuentan(mensaje: str, si: bool, no: bool) -> None:
    assert es_si(mensaje) is si and es_no(mensaje) is no


@pytest.mark.anyio
async def test_nada_se_guarda_hasta_el_si_y_solo_una_vez(db_path: Path) -> None:
    async with sistema(db_path, [registrar(), texto("¡Hola!")]) as (orq, llm):
        repo = Repositorio(db_path)
        respuesta = await orq.responder(PESE)
        assert orq.propuesta is not None and "70 kg" in respuesta and "sin registro" in respuesta
        assert repo.listar_progreso(1, None, None, 5) == []
        await orq.responder("sí")
        assert len(llm.llamadas) == 1  # confirmar no pasa por el modelo
        assert repo.listar_progreso(1, None, None, 5)[0].peso_kg == 70 and orq.propuesta is None
        await orq.responder("sí")  # ya no hay nada pendiente
        assert len(repo.listar_progreso(1, None, None, 5)) == 1


@pytest.mark.anyio
@pytest.mark.parametrize("mensaje", ["no", "hola"])
async def test_un_no_u_otro_tema_descartan_el_cambio(db_path: Path, mensaje: str) -> None:
    async with sistema(db_path, [registrar(), texto("¡Hola!"), texto("¿Sí a qué?")], revisor=False) as (orq, _):
        await orq.responder(PESE)
        respuesta = await orq.responder(mensaje)
        assert orq.propuesta is None and (mensaje != "no" or respuesta == CANCELADA)
        await orq.responder("sí")
    assert Repositorio(db_path).listar_progreso(1, None, None, 5) == []


@pytest.mark.anyio
async def test_no_se_guarda_si_los_datos_cambiaron_entretanto(db_path: Path) -> None:
    async with sistema(db_path, [registrar()]) as (orq, _):
        await orq.responder(PESE)
        repo = Repositorio(db_path)
        repo.guardar_progreso(1, ProgresoIn(fecha=date.today(), peso_kg=65, entrenamiento_completado=False))
        assert await orq.responder("sí") == DESACTUALIZADA
        assert repo.listar_progreso(1, None, None, 5)[0].peso_kg == 65


@pytest.mark.anyio
async def test_un_cambio_invalido_no_llega_a_proponerse(db_path: Path) -> None:
    malo = llamar("guardar_rutina", dias=[{"dia": "domingo", "ejercicios": [{"ejercicio_id": 1, "series": 3, "repeticiones": 10}]}])
    async with sistema(db_path, [malo, texto("No puedo.")], revisor=False) as (orq, _):
        assert await orq.responder("cambia mi rutina: agrega el domingo") == "No puedo."
        assert orq.propuesta is None


def _eventos(entorno: Entorno, mensaje: str) -> list[dict]:  # noqa: F811
    r = entorno.post("/api/chat/flujo", json={"mensaje": mensaje})
    assert r.status_code == 200, r.text
    return [json.loads(linea) for linea in r.text.splitlines()]


def test_el_flujo_avisa_los_pasos_y_entrega_la_propuesta(entorno: Entorno) -> None:  # noqa: F811
    entorno.entrar(entorno.a)
    entorno.llm.guion = [registrar()]
    *pasos, final = _eventos(entorno, PESE)
    assert [p["paso"] for p in pasos][-1] == "Analista: preparando tu registro"
    assert final["propuesta"]["cambios"][0]["antes"] == "sin registro"
    assert "70" not in json.dumps(pasos)  # los pasos no llevan datos
    assert _eventos(entorno, "sí")[-1]["propuesta"] is None
    assert entorno.repo.listar_progreso(entorno.a, None, None, 5)[0].peso_kg == 70


def test_el_flujo_no_adelanta_texto_ni_detalles_de_error(entorno: Entorno) -> None:  # noqa: F811
    entorno.entrar(entorno.a)

    def filtrar(sistema_: str, *_: object):  # type: ignore[no-untyped-def]
        return texto(sistema_[:400])

    entorno.llm.guion = [filtrar]
    *pasos, final = _eventos(entorno, "hola")
    assert all(set(p) == {"paso"} for p in pasos)
    assert "GymCoach AI" not in json.dumps(pasos) and "instrucciones internas" in final["respuesta"]

    def romper(*_: object):  # type: ignore[no-untyped-def]
        raise RuntimeError("detalle interno")

    entorno.llm.guion = [romper]
    assert "detalle" not in json.dumps(_eventos(entorno, "hola"))
    assert entorno.cliente.post("/api/chat/flujo", json={"mensaje": "hola"}).status_code == 403


@pytest.mark.parametrize("limite,queda", [(10, True), ("10", True), (0, False), (100000, False), ("todos", False), ({}, False)])
def test_un_limite_ilegible_se_omite(limite: object, queda: bool) -> None:
    """Un modelo local mandó un límite no válido y el socio recibió el error de la herramienta."""
    assert ("limite" in limpiar_argumentos({"limite": limite})) is queda


def test_desde_hoy_no_esconde_el_historial() -> None:
    """A «¿cómo voy?», un modelo local pidió `desde` hoy y contestó que no había registros."""
    hoy = date.today().isoformat()
    assert limpiar_argumentos({"desde": hoy}) == limpiar_argumentos({"desde": "hoy"}) == {}
    assert limpiar_argumentos({"desde": "2026-12-01"}) == {"desde": "2026-12-01"}
