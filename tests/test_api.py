"""Pruebas de la API de recordatorios (CA-17)."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from core.models import Dia, Socio, SocioIn
from core.planner import construir_rutina
from core.repositorio import Repositorio
from tests.conftest import datos_socio

CLAVE = "clave-de-prueba-123"
LUNES = date(2025, 1, 6)
MARTES = date(2025, 1, 7)


@pytest.fixture()
def cliente(repo: Repositorio) -> TestClient:
    def con_rutina(**cambios: object) -> Socio:
        s = repo.crear_socio(SocioIn(**datos_socio(**cambios)))
        repo.reemplazar_rutina(s.id, construir_rutina(s, repo.listar_ejercicios()))
        return s

    con_rutina(nombre="Ana Pérez", telegram_chat_id="12345")  # lunes, miércoles, viernes
    con_rutina(nombre="Beto Gómez", dias_disponibles=["martes"])
    repo.crear_socio(SocioIn(**datos_socio(nombre="Carla Sin Rutina")))
    return TestClient(create_app(repo, CLAVE))


def test_sin_api_key_es_401(cliente: TestClient) -> None:
    assert cliente.get("/recordatorios/hoy").status_code == 401
    assert cliente.get("/recordatorios/hoy", headers={"X-API-Key": "otra"}).status_code == 401


def test_sin_clave_configurada_falla_cerrado(repo: Repositorio) -> None:
    cliente = TestClient(create_app(repo, ""))
    assert cliente.get("/recordatorios/hoy", headers={"X-API-Key": ""}).status_code == 503


def test_devuelve_solo_socios_que_entrenan_ese_dia(cliente: TestClient) -> None:
    r = cliente.get("/recordatorios/hoy", params={"fecha": str(LUNES)}, headers={"X-API-Key": CLAVE})
    assert r.status_code == 200
    datos = r.json()
    assert [d["nombre"] for d in datos] == ["Ana Pérez"]
    assert datos[0]["dia"] == "lunes" and datos[0]["telegram_chat_id"] == "12345"
    assert datos[0]["ejercicios"] and "toca entrenar" in datos[0]["mensaje"]

    martes = cliente.get("/recordatorios/hoy", params={"fecha": str(MARTES)}, headers={"X-API-Key": CLAVE}).json()
    assert [d["nombre"] for d in martes] == ["Beto Gómez"] and martes[0]["telegram_chat_id"] is None


def test_hoy_por_defecto_y_fecha_invalida(cliente: TestClient) -> None:
    cabeceras = {"X-API-Key": CLAVE}
    hoy = cliente.get("/recordatorios/hoy", headers=cabeceras)
    assert hoy.status_code == 200
    esperados = {"Ana Pérez"} if Dia.de_fecha(date.today()) in {Dia.LUNES, Dia.MIERCOLES, Dia.VIERNES} else set()
    if Dia.de_fecha(date.today()) is Dia.MARTES:
        esperados = {"Beto Gómez"}
    assert {d["nombre"] for d in hoy.json()} == esperados
    assert cliente.get("/recordatorios/hoy", params={"fecha": "ayer"}, headers=cabeceras).status_code == 422


def test_la_documentacion_publica_esta_deshabilitada(cliente: TestClient) -> None:
    for ruta in ("/docs", "/redoc", "/openapi.json"):
        assert cliente.get(ruta).status_code == 404
