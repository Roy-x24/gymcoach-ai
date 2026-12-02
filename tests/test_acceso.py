"""Cuentas con correo y contraseña, sexo en el perfil y «Continuar con Google» (sin red real)."""

from __future__ import annotations

import base64
import json
import sqlite3
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

import web.acceso as modulo
from api.main import create_app
from core.cuentas import cifrar, verificar
from core.errors import ReglaDeNegocioError
from core.models import SocioIn
from core.repositorio import Repositorio
from tests.conftest import datos_socio
from web.acceso import ConfigGoogle, leer_id_token
from web.seguridad import CABECERA_CSRF, VALOR_CSRF

H = {CABECERA_CSRF: VALOR_CSRF}
CLIENTE = "cliente.apps.googleusercontent.com"


def _token(**cambios: object) -> str:
    datos = {"iss": "https://accounts.google.com", "aud": CLIENTE, "exp": time.time() + 600, "sub": "g-1",
             "email": "nueva@gmail.com", "email_verified": True, "name": "Nueva Persona", "nonce": "n"} | cambios
    cuerpo = base64.urlsafe_b64encode(json.dumps(datos).encode()).decode().rstrip("=")
    return f"x.{cuerpo}.y"


@pytest.fixture()
def web(repo: Repositorio) -> Iterator[TestClient]:
    app = create_app(repo, "k", bot=False, admin_clave="", google=ConfigGoogle(CLIENTE, "secreto"))
    with TestClient(app) as cliente:
        yield cliente


def _registrar(cliente: TestClient, correo: str = "Ana@Ejemplo.com", clave: str = "una-clave-larga", **extra: object):  # type: ignore[no-untyped-def]
    return cliente.post("/api/registro", json=datos_socio(**extra) | {"correo": correo, "clave": clave}, headers=H)


def test_la_clave_se_guarda_como_hash_con_sal() -> None:
    a, b = cifrar("una-clave-larga"), cifrar("una-clave-larga")
    assert a != b and "una-clave-larga" not in a
    assert verificar("una-clave-larga", a) and not verificar("otra-clave", a) and not verificar("x", None)


def test_registro_guarda_sexo_y_permite_volver_a_entrar(web: TestClient, repo: Repositorio) -> None:
    r = _registrar(web, sexo="mujer")
    assert r.status_code == 201 and r.json()["sexo"] == "mujer"
    assert web.get("/api/nutricion").json()["sexo"] == "mujer"
    web.post("/api/salir", headers=H)
    assert web.get("/api/yo").status_code == 401
    r = web.post("/api/entrar", json={"correo": "ana@ejemplo.com", "clave": "una-clave-larga"}, headers=H)
    assert r.status_code == 200 and web.get("/api/yo").status_code == 200
    cuenta = repo.cuenta_por_correo("ANA@ejemplo.com")
    assert cuenta and cuenta.clave_hash and cuenta.clave_hash.startswith("scrypt$")


def test_mismo_mensaje_si_falla_el_correo_o_la_clave(web: TestClient) -> None:
    _registrar(web)
    web.post("/api/salir", headers=H)
    mala = web.post("/api/entrar", json={"correo": "ana@ejemplo.com", "clave": "mala"}, headers=H)
    nadie = web.post("/api/entrar", json={"correo": "nadie@ejemplo.com", "clave": "mala"}, headers=H)
    assert mala.status_code == nadie.status_code == 401 and mala.json() == nadie.json()


def test_ya_no_se_entra_solo_con_el_id(web: TestClient, repo: Repositorio) -> None:
    socio = repo.crear_socio(SocioIn(**datos_socio()))
    assert web.post("/api/entrar", json={"socio_id": socio.id}, headers=H).status_code == 422


@pytest.mark.parametrize("correo,clave", [("sin-arroba", "una-clave-larga"), ("a@b.com", "corta"), ("", "")])
def test_registro_con_credenciales_invalidas(web: TestClient, correo: str, clave: str) -> None:
    r = _registrar(web, correo, clave)
    assert r.status_code == 422 and (not clave or clave not in r.text)


def test_no_se_repite_el_correo(web: TestClient, repo: Repositorio) -> None:
    assert _registrar(web).status_code == 201
    assert _registrar(web, "ana@ejemplo.com").status_code == 422
    assert len(repo.listar_socios()) == 1


def test_una_base_antigua_gana_la_columna_sexo(tmp_path: Path) -> None:
    ruta = tmp_path / "vieja.db"
    with sqlite3.connect(ruta) as c:
        c.execute("CREATE TABLE socios (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, edad INTEGER NOT NULL, "
                  "peso_kg REAL NOT NULL, altura_cm REAL NOT NULL, nivel TEXT NOT NULL, objetivo TEXT NOT NULL, "
                  "dias_disponibles TEXT NOT NULL, equipo TEXT NOT NULL, telegram_chat_id TEXT)")
        c.execute("INSERT INTO socios VALUES (1,'Ana',30,65,165,'principiante','perder_grasa','[\"lunes\"]','[]',NULL)")
    c.close()
    assert Repositorio(ruta).obtener_socio(1).sexo == "no_indicar"  # type: ignore[union-attr]


# ------------------------------------------------------------------- Google


def _ir(cliente: TestClient) -> tuple[str, str]:
    r = cliente.get("/api/google/entrar", follow_redirects=False)
    assert r.status_code == 303
    consulta = parse_qs(urlsplit(r.headers["location"]).query)
    assert consulta["code_challenge_method"] == ["S256"] and consulta["client_id"] == [CLIENTE]
    return consulta["state"][0], consulta["nonce"][0]


def _volver(cliente: TestClient, monkeypatch: pytest.MonkeyPatch, **identidad: object) -> str:
    state, nonce = _ir(cliente)
    monkeypatch.setattr(modulo, "canjear_codigo", lambda *_: _token(nonce=nonce, **identidad))
    r = cliente.get("/api/google/callback", params={"code": "c", "state": state}, follow_redirects=False)
    return r.headers["location"]


def test_socio_nuevo_con_google_completa_el_perfil_y_vuelve_a_entrar(web: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _volver(web, monkeypatch) == "/app#completar"
    assert web.get("/api/google/estado").json()["pendiente"] == {"nombre": "Nueva Persona", "correo": "nueva@gmail.com"}
    r = web.post("/api/google/completar", json=datos_socio(sexo="hombre"), headers=H)
    assert r.status_code == 201 and web.get("/api/yo").json()["sexo"] == "hombre"
    web.post("/api/salir", headers=H)
    assert _volver(web, monkeypatch) == "/app" and web.get("/api/yo").json()["id"] == r.json()["id"]


def test_completar_sin_haber_pasado_por_google_falla(web: TestClient) -> None:
    assert web.post("/api/google/completar", json=datos_socio(), headers=H).status_code == 422


def test_state_falso_no_abre_sesion(web: TestClient) -> None:
    _ir(web)
    r = web.get("/api/google/callback", params={"code": "c", "state": "inventado"}, follow_redirects=False)
    assert r.headers["location"] == "/app#google-error" and web.get("/api/yo").status_code == 401


def test_google_no_se_apropia_de_una_cuenta_con_clave(web: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _registrar(web, "nueva@gmail.com")
    web.post("/api/salir", headers=H)
    assert _volver(web, monkeypatch) == "/app#google-correo-usado"
    assert web.get("/api/yo").status_code == 401


def test_google_enlaza_una_cuenta_preparada_por_el_administrador(web: TestClient, repo: Repositorio, monkeypatch: pytest.MonkeyPatch) -> None:
    socio = repo.crear_socio(SocioIn(**datos_socio()))
    repo.guardar_cuenta(socio.id, "nueva@gmail.com", None)
    assert _volver(web, monkeypatch) == "/app" and web.get("/api/yo").json()["id"] == socio.id


@pytest.mark.parametrize("cambios", [{"aud": "otra"}, {"iss": "https://malo.com"}, {"exp": 1}, {"email_verified": False}, {"nonce": "otro"}])
def test_id_token_invalido(cambios: dict) -> None:
    with pytest.raises(ReglaDeNegocioError):
        leer_id_token(_token(**cambios), CLIENTE, "n")


def test_sin_credenciales_google_queda_desactivado(repo: Repositorio) -> None:
    with TestClient(create_app(repo, "k", bot=False, google=ConfigGoogle())) as cliente:
        assert cliente.get("/api/google/estado").json() == {"activo": False, "pendiente": None}
        assert cliente.get("/api/google/entrar", follow_redirects=False).status_code == 503
