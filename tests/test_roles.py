"""Roles y permisos: cada ruta exige su permiso y no se puede escalar privilegios."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from core.permisos import TODOS
from core.repositorio import Repositorio
from tests.conftest import datos_socio
from tests.test_web import CSRF
from web.admin import _celda

CLAVE = "clave-de-prueba-1"


@pytest.fixture()
def web(repo: Repositorio):  # type: ignore[no-untyped-def]
    with TestClient(create_app(repo, "k", bot=False)) as cliente:
        yield cliente


def perfil(nombre: str = "Persona") -> dict:
    datos = datos_socio(nombre=nombre)
    datos.pop("telegram_chat_id", None)
    return datos


def usuario(cliente: TestClient, repo: Repositorio, correo: str, rol: str = "socio") -> int:
    r = cliente.post("/api/registro", json={**perfil(), "correo": correo, "clave": CLAVE}, headers=CSRF)
    assert r.status_code == 201, r.text
    repo.cambiar_rol(correo, rol)
    cliente.cookies.clear()
    return r.json()["id"]


def entrar(cliente: TestClient, correo: str, clave: str = CLAVE) -> int:
    cliente.cookies.clear()
    return cliente.post("/api/entrar", json={"correo": correo, "clave": clave}, headers=CSRF).status_code


def test_crear_un_rol_y_asignarlo_cambia_lo_que_se_puede_hacer(web: TestClient, repo: Repositorio) -> None:
    usuario(web, repo, "jefa@example.test", "admin")
    ana = usuario(web, repo, "ana@example.test")
    entrar(web, "jefa@example.test")
    nuevo = {"nombre": "Recepcion", "permisos": ["panel.ver", "socios.ver"]}
    assert web.post("/api/admin/roles", json=nuevo, headers=CSRF).status_code == 201
    assert web.put(f"/api/admin/usuarios/{ana}/rol", json={"rol": "recepcion"}, headers=CSRF).status_code == 200

    entrar(web, "ana@example.test")
    assert web.get("/api/yo").json()["permisos"] == ["panel.ver", "socios.ver"]
    assert web.get("/api/admin/socios").status_code == 200
    for ruta in ("/api/admin/usuarios", "/api/admin/roles", "/api/admin/actividad", "/api/admin/socios.csv"):
        assert web.get(ruta).status_code == 403, ruta
    assert web.delete("/api/admin/socios/1", headers=CSRF).status_code == 403


def test_nadie_puede_darse_ni_dar_mas_permisos_de_los_que_tiene(web: TestClient, repo: Repositorio) -> None:
    jefa = usuario(web, repo, "jefa@example.test", "admin")
    repo.guardar_rol("gestor", "", ["panel.ver", "socios.ver", "usuarios.gestionar", "roles.gestionar"])
    gestor = usuario(web, repo, "gestor@example.test", "gestor")
    otro = usuario(web, repo, "otro@example.test")
    entrar(web, "gestor@example.test")
    assert web.put(f"/api/admin/usuarios/{otro}/rol", json={"rol": "admin"}, headers=CSRF).status_code == 403
    assert web.put(f"/api/admin/usuarios/{gestor}/rol", json={"rol": "socio"}, headers=CSRF).status_code == 403
    assert web.put(f"/api/admin/usuarios/{jefa}/acceso", json={"clave": "otra-clave-99"}, headers=CSRF).status_code == 403
    todo = {"nombre": "super", "permisos": sorted(TODOS)}
    assert web.post("/api/admin/roles", json=todo, headers=CSRF).status_code == 403
    assert web.put("/api/admin/roles/gestor", json={"permisos": ["socios.eliminar"]}, headers=CSRF).status_code == 403
    nuevo = {**perfil(), "correo": "x@example.test", "clave": CLAVE, "rol": "admin"}
    assert web.post("/api/admin/usuarios", json=nuevo, headers=CSRF).status_code == 403


def test_roles_fijos_y_en_uso_no_se_borran(web: TestClient, repo: Repositorio) -> None:
    usuario(web, repo, "jefa@example.test", "admin")
    usuario(web, repo, "ana@example.test", "entrenador")
    entrar(web, "jefa@example.test")
    for nombre in ("admin", "socio", "entrenador"):
        assert web.delete(f"/api/admin/roles/{nombre}", headers=CSRF).status_code == 422, nombre


def test_crear_cambiar_clave_y_eliminar_usuarios(web: TestClient, repo: Repositorio) -> None:
    jefa = usuario(web, repo, "jefa@example.test", "admin")
    entrar(web, "jefa@example.test")
    nuevo = {**perfil("Nueva"), "correo": "n@example.test", "clave": CLAVE, "rol": "entrenador"}
    r = web.post("/api/admin/usuarios", json=nuevo, headers=CSRF)
    assert r.status_code == 201, r.text
    socio_id = r.json()["socio_id"]
    ruta = f"/api/admin/usuarios/{socio_id}/acceso"
    assert web.put(ruta, json={"clave": "otra-clave-99"}, headers=CSRF).status_code == 200
    assert web.delete(f"/api/admin/socios/{jefa}", headers=CSRF).status_code == 403  # a sí misma no
    assert entrar(web, "n@example.test") == 401 and entrar(web, "n@example.test", "otra-clave-99") == 200

    entrar(web, "jefa@example.test")
    assert web.delete(f"/api/admin/socios/{socio_id}").status_code == 403  # sin CSRF
    assert web.delete(f"/api/admin/socios/{socio_id}", headers=CSRF).status_code == 200
    assert repo.obtener_socio(socio_id) is None and repo.cuenta_por_correo("n@example.test") is None
    assert any("Eliminó" in a["accion"] for a in web.get("/api/admin/actividad").json()["actividad"])


def test_el_csv_neutraliza_formulas_y_queda_registrado(web: TestClient, repo: Repositorio) -> None:
    assert [_celda(v) for v in ("=1+1", "@x", "Ana", -3)] == ["'=1+1", "'@x", "Ana", -3]
    usuario(web, repo, "jefa@example.test", "admin")
    entrar(web, "jefa@example.test")
    r = web.get("/api/admin/socios.csv")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"] and "Persona" in r.text
    assert repo.actividad()[0]["accion"] == "Exportó la lista de socios"


def test_un_rol_borrado_no_reaparece(repo: Repositorio) -> None:
    repo.borrar_rol("entrenador")
    Repositorio(repo.ruta)
    assert repo.rol("entrenador") is None
