"""Rutina asignada, mensajes, membresías, clases y recuperación de contraseña."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from api.main import create_app
from core.gimnasio import Gimnasio
from core.repositorio import Repositorio
from tests.test_roles import CLAVE, entrar, usuario, web  # noqa: F401  (fixture)
from tests.test_web import CSRF


def preparar(cliente: TestClient, repo: Repositorio) -> int:
    usuario(cliente, repo, "jefa@example.test", "admin")
    socio = usuario(cliente, repo, "ana@example.test")
    entrar(cliente, "jefa@example.test")
    return socio


def test_el_entrenador_asigna_una_rutina_valida(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    socio = preparar(web, repo)
    datos = web.get(f"/api/admin/socios/{socio}/ejercicios").json()
    item = {"ejercicio_id": datos["ejercicios"][0]["id"], "series": 3, "repeticiones": 10}
    ruta = f"/api/admin/socios/{socio}/rutina"
    ok = {"dias": [{"dia": datos["dias"][0], "ejercicios": [item]}]}
    assert web.put(ruta, json=ok, headers=CSRF).status_code == 200
    assert len(web.get(f"/api/admin/socios/{socio}").json()["rutina"]) == 1
    demasiado = {"dias": [{"dia": datos["dias"][0], "ejercicios": [{**item, "series": 6}]}]}
    assert web.put(ruta, json=demasiado, headers=CSRF).status_code == 422  # principiante: máximo 4


def test_mensajes_y_membresia_llegan_solo_al_socio(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    socio = preparar(web, repo)
    base = f"/api/admin/socios/{socio}"
    assert web.post(f"{base}/mensajes", json={"texto": "Te esperamos"}, headers=CSRF).status_code == 200
    pago = {"plan": "Mensual", "monto": 30, "meses": 1}
    primero = web.post(f"{base}/pagos", json=pago, headers=CSRF).json()["hasta"]
    segundo = web.post(f"{base}/pagos", json=pago, headers=CSRF).json()["hasta"]
    assert segundo > primero  # se suma a continuación, no se pisa

    entrar(web, "ana@example.test")
    vista = web.get("/api/gimnasio").json()
    assert vista["sin_leer"] == 1 and vista["membresia"]["estado"] == "al_dia"
    assert web.post("/api/gimnasio/mensajes/leidos", headers=CSRF).status_code == 200
    assert web.get("/api/gimnasio").json()["sin_leer"] == 0
    assert web.post(f"{base}/pagos", json=pago, headers=CSRF).status_code == 403


def test_las_clases_respetan_el_cupo(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    preparar(web, repo)
    manana = (datetime.now() + timedelta(days=1)).isoformat(timespec="minutes")
    clase = {"nombre": "Spinning", "inicio": manana, "cupo": 1}
    assert web.post("/api/admin/clases", json=clase, headers=CSRF).status_code == 201
    ayer = {**clase, "inicio": "2020-01-01T10:00"}
    assert web.post("/api/admin/clases", json=ayer, headers=CSRF).status_code == 422
    clase_id = Gimnasio(repo.ruta).clases()[0]["id"]
    ruta = f"/api/gimnasio/clases/{clase_id}/reserva"
    entrar(web, "ana@example.test")
    assert web.post(ruta, headers=CSRF).status_code == 200
    assert web.post(ruta, headers=CSRF).status_code == 422  # repetida
    entrar(web, "jefa@example.test")
    assert web.post(ruta, headers=CSRF).status_code == 422  # llena
    assert web.get("/api/admin/clases").json()["clases"][0]["inscritos"] == ["Persona"]
    entrar(web, "ana@example.test")
    assert web.delete(ruta, headers=CSRF).status_code == 200
    assert Gimnasio(repo.ruta).clases()[0]["ocupados"] == 0


def test_recuperar_la_clave_con_el_codigo_del_correo(repo: Repositorio) -> None:
    enviados: list[tuple[str, str]] = []
    app = create_app(repo, "k", bot=False, enviar_correo=lambda d, a, c: enviados.append((d, c)))
    with TestClient(app) as cliente:
        usuario(cliente, repo, "ana@example.test")
        pedir = lambda correo: cliente.post("/api/recuperar", json={"correo": correo}, headers=CSRF)  # noqa: E731
        desconocido = pedir("nadie@example.test")
        conocido = pedir("ana@example.test")
        assert desconocido.json() == conocido.json() and [d for d, _ in enviados] == ["ana@example.test"]
        codigo = re.search(r"\d{8}", enviados[0][1]).group()  # type: ignore[union-attr]
        cambio = {"correo": "ana@example.test", "codigo": codigo, "clave": "clave-nueva-123"}
        malo = {**cambio, "codigo": "00000000" if codigo != "00000000" else "11111111"}
        assert cliente.post("/api/restablecer", json=malo, headers=CSRF).status_code == 422
        assert cliente.post("/api/restablecer", json=cambio, headers=CSRF).status_code == 200
        assert cliente.post("/api/restablecer", json=cambio, headers=CSRF).status_code == 422  # un solo uso
        assert entrar(cliente, "ana@example.test", CLAVE) == 401
        assert entrar(cliente, "ana@example.test", "clave-nueva-123") == 200


def test_sin_correo_configurado_se_avisa(web: TestClient) -> None:  # noqa: F811
    r = web.post("/api/recuperar", json={"correo": "a@example.test"}, headers=CSRF)
    assert r.status_code == 503
