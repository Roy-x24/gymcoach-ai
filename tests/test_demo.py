"""Modo demostración: aislado de los datos reales y solo para el dueño."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.datos_demo import sembrar
from core.repositorio import Repositorio
from tests.test_roles import entrar, usuario, web  # noqa: F401  (fixture)
from tests.test_web import CSRF


@pytest.fixture(scope="module")
def sembrada(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Crear los datos de ejemplo tarda unos segundos: se hace una vez y cada prueba usa una copia."""
    ruta = tmp_path_factory.mktemp("demo") / "demo.db"
    sembrar(ruta)
    return ruta


@pytest.fixture(autouse=True)
def _copiar_sembrada(sembrada: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("web.demo.sembrar", lambda destino: shutil.copy(sembrada, _con_carpeta(destino)))


def _con_carpeta(destino: Path) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    return destino


@pytest.fixture()
def dueno(web: TestClient, repo: Repositorio) -> Iterator[TestClient]:  # noqa: F811
    usuario(web, repo, "jefa@example.test", "admin")
    usuario(web, repo, "ana@example.test")
    entrar(web, "jefa@example.test")
    yield web


def _abrir(cliente: TestClient, rol: str) -> int:
    return cliente.post("/api/demo/entrar", json={"rol": rol}, headers=CSRF).status_code


def test_solo_el_dueno_abre_la_demostracion(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    assert _abrir(web, "admin") == 401
    usuario(web, repo, "ana@example.test")
    usuario(web, repo, "profe@example.test", "entrenador")
    for correo in ("ana@example.test", "profe@example.test"):
        entrar(web, correo)
        assert _abrir(web, "admin") == 403
    assert web.post("/api/demo/entrar", json={"rol": "admin"}).status_code == 403


def test_la_demostracion_no_ve_ni_toca_los_datos_reales(dueno: TestClient, repo: Repositorio) -> None:
    reales = [s.model_dump() for s in repo.listar_socios()]
    assert _abrir(dueno, "admin") == 200
    demo = dueno.get("/api/admin/socios").json()["socios"]
    assert len(demo) == 10 and all("jemplo" in s["nombre"] for s in demo)
    for s in demo[:3]:
        dueno.delete(f"/api/admin/socios/{s['id']}", headers=CSRF)
    assert len(dueno.get("/api/admin/socios").json()["socios"]) < 10
    assert [s.model_dump() for s in repo.listar_socios()] == reales and repo.actividad() == []
    assert dueno.post("/api/demo/reiniciar", headers=CSRF).status_code == 200
    assert len(dueno.get("/api/admin/socios").json()["socios"]) == 10
    assert dueno.post("/api/demo/salir", headers=CSRF).status_code == 200
    assert dueno.get("/api/yo").json()["nombre"] == "Persona"  # la sesión real sigue abierta


def test_cada_rol_ve_todos_sus_modulos_con_datos(dueno: TestClient) -> None:
    assert _abrir(dueno, "socio") == 200
    yo = dueno.get("/api/yo").json()
    assert yo["nombre"] == "Socia de ejemplo" and yo["permisos"] == []
    assert dueno.get("/api/admin/socios").status_code == 403  # el rol se respeta también aquí
    assert dueno.get("/api/rutina").json()["dias"] and dueno.get("/api/rutina/historial").json()["rutinas"]
    assert dueno.get("/api/progreso").json()["registros"] and dueno.get("/api/cargas").json()["ejercicios"]
    assert len(dueno.get("/api/metas").json()["metas"]) == 2 and dueno.get("/api/diario").json()["comidas"]
    gimnasio = dueno.get("/api/gimnasio").json()
    assert gimnasio["clases"] and gimnasio["mensajes"] and gimnasio["entradas"]
    assert _abrir(dueno, "entrenador") == 200
    assert dueno.get("/api/admin/yo").json()["rol"] == "entrenador"


def test_una_demostracion_vencida_nunca_cae_en_los_datos_reales(dueno: TestClient) -> None:
    dueno.cookies.set("gc_demo", "inventada")
    r = dueno.get("/api/admin/socios")
    assert r.status_code == 401 and "gc_demo" in r.headers["set-cookie"]
    dueno.cookies.set("gc_demo", "inventada")
    assert dueno.post("/api/salir", headers=CSRF).status_code == 200  # pero no impide salir ni volver a entrar


def test_la_pagina_de_demostracion_abierta_no_pasa_a_los_datos_reales(dueno: TestClient) -> None:
    """La primera respuesta 401 borra la cookie; el siguiente clic de esa página no debe tocar lo real."""
    pagina = {**CSRF, "X-GymCoach-Demo": "1"}
    assert dueno.get("/api/yo").status_code == 200  # hay una sesión real abierta
    assert dueno.get("/api/admin/socios", headers=pagina).status_code == 401
    assert dueno.post("/api/progreso", json={"entrenamiento_completado": True}, headers=pagina).status_code == 401


@pytest.mark.parametrize("ajena", ['{"x":1}=2', "otra=a b", 'a:b/c={"k":"v"}', "sola"])
def test_una_cookie_ajena_rara_no_saca_de_la_demostracion(dueno: TestClient, ajena: str) -> None:
    _abrir(dueno, "admin")
    cookies = "; ".join([ajena, *(f"{k}={v}" for k, v in dueno.cookies.items())])
    dueno.cookies.clear()
    assert dueno.get("/api/yo", headers={"Cookie": cookies}).json()["nombre"] == "Dueña de ejemplo"


def test_dentro_de_la_demostracion_no_se_toca_la_cuenta_real(dueno: TestClient) -> None:
    _abrir(dueno, "admin")
    for ruta in ("/api/salir", "/api/entrar", "/api/registro", "/api/recuperar"):
        assert dueno.post(ruta, json={}, headers=CSRF).status_code == 409
