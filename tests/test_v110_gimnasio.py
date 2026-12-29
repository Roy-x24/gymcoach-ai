"""v1.10: entrada en recepción, vencimientos, mensajes en dos sentidos, clases repetidas y afluencia."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.asistencia import Asistencias
from core.db import transaccion
from core.errors import ReglaDeNegocioError
from core.gimnasio import Gimnasio
from core.migraciones import MIGRACIONES
from core.models import SocioIn
from core.repositorio import Repositorio
from tests.conftest import datos_socio
from tests.test_roles import entrar, usuario, web  # noqa: F401  (fixture)
from tests.test_web import CSRF, RAIZ_WEB
from web.gimnasio import MENSAJES_POR_HORA

HOY = date.today()


def _socio(repo: Repositorio, nombre: str) -> int:
    return repo.crear_socio(SocioIn(**datos_socio(nombre=nombre))).id


def _recepcion(cliente: TestClient, repo: Repositorio) -> int:
    """Una cuenta que solo registra entradas y otra de socio; deja abierta la primera."""
    repo.guardar_rol("recepcion", "", ["asistencia.registrar"])
    usuario(cliente, repo, "recepcion@example.test", "recepcion")
    ana = usuario(cliente, repo, "ana@example.test")
    entrar(cliente, "recepcion@example.test")
    return ana


# ------------------------------------------------------- RF-30: entrada en recepción


def test_la_recepcion_registra_la_entrada_por_socio_y_la_puede_anular(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    ana = _recepcion(web, repo)
    marcar = lambda: web.post("/api/admin/asistencia", json={"socio_id": ana}, headers=CSRF)  # noqa: E731
    r = marcar().json()
    assert r["nombre"] == "Persona" and r["nueva"] and r["membresia"] == "sin"
    assert marcar().json()["nueva"] is False  # una por día
    vista = web.get("/api/admin/asistencia").json()
    assert [e["socio_id"] for e in vista["entradas"]] == [ana]
    assert set(vista["socios"][0]) == {"id", "nombre", "membresia"}  # nada más del perfil
    ruta = f"/api/admin/asistencia/{ana}"
    assert web.delete(ruta).status_code == 403  # sin anti-CSRF
    assert web.delete(ruta, headers=CSRF).status_code == 200 and web.delete(ruta, headers=CSRF).status_code == 404
    assert any("Anuló la entrada" in a["accion"] for a in repo.actividad())
    assert web.post("/api/admin/asistencia", json={"socio_id": 9999}, headers=CSRF).status_code == 404


def test_un_socio_no_registra_entradas_ni_ve_a_los_demas(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    ana = _recepcion(web, repo)
    entrar(web, "ana@example.test")
    assert web.get("/api/admin/asistencia").status_code == 403
    assert web.post("/api/admin/asistencia", json={"socio_id": ana}, headers=CSRF).status_code == 403
    assert web.delete(f"/api/admin/asistencia/{ana}", headers=CSRF).status_code == 403


def test_ya_no_queda_rastro_del_pase_ni_de_la_camara(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    usuario(web, repo, "ana@example.test")
    entrar(web, "ana@example.test")
    assert web.post("/api/gimnasio/pase", headers=CSRF).status_code in {404, 405}
    assert "camera=()" in web.get("/app").headers["permissions-policy"]
    for archivo in Path(RAIZ_WEB).glob("*.*"):
        if archivo.suffix in {".html", ".js", ".css", ".svg"}:
            texto = archivo.read_text(encoding="utf-8")
            assert "BarcodeDetector" not in texto and "pase-qr" not in texto and "código QR" not in texto, archivo.name


# ------------------------------------------------------------ RF-31: vencimientos


def test_los_vencimientos_listan_lo_cercano_y_el_aviso_no_se_repite(repo: Repositorio) -> None:
    gimnasio = Gimnasio(repo.ruta)
    pronto, vencida, lejos, _sin = (_socio(repo, n) for n in ("Pronto", "Vencida", "Lejos", "Nada"))
    for socio, inicio in ((pronto, 26), (vencida, 31), (lejos, 0)):  # cada mes pagado son 30 días
        gimnasio.registrar_pago(socio, "Mensual", 0, 1, "Jefa", HOY - timedelta(days=inicio))
    assert [(v["nombre"], v["dias"], v["avisado"]) for v in gimnasio.vencimientos(HOY)] == [
        ("Vencida", -2, False), ("Pronto", 3, False),
    ]
    gimnasio.avisar_vencimiento(pronto, "Jefa", HOY)
    assert "vence el" in gimnasio.mensajes(pronto)[0]["texto"]
    with pytest.raises(ReglaDeNegocioError):
        gimnasio.avisar_vencimiento(pronto, "Jefa", HOY)
    with pytest.raises(ReglaDeNegocioError):
        gimnasio.avisar_vencimiento(lejos, "Jefa", HOY)
    # Cuando ya venció es otro aviso, y al renovar deja de aparecer.
    gimnasio.avisar_vencimiento(pronto, "Jefa", HOY + timedelta(days=5))
    gimnasio.registrar_pago(vencida, "Mensual", 0, 1, "Jefa", HOY)
    assert [(v["nombre"], v["avisado"]) for v in gimnasio.vencimientos(HOY)] == [("Pronto", True)]
    estados = {e["nombre"]: e["membresia"] for e in gimnasio.estados(HOY + timedelta(days=5))}
    assert estados == {"Pronto": "vencida", "Vencida": "al_dia", "Lejos": "al_dia", "Nada": "sin"}


def test_avisar_vencimientos_exige_el_permiso_de_pagos(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    usuario(web, repo, "jefa@example.test", "admin")
    usuario(web, repo, "profe@example.test", "entrenador")
    ana = usuario(web, repo, "ana@example.test")
    Gimnasio(repo.ruta).registrar_pago(ana, "Mensual", 0, 1, "Jefa", HOY - timedelta(days=25))
    ruta = f"/api/admin/socios/{ana}/vencimiento"
    entrar(web, "profe@example.test")
    assert web.get("/api/admin/vencimientos").status_code == 403 and web.post(ruta, headers=CSRF).status_code == 403
    entrar(web, "jefa@example.test")
    assert len(web.get("/api/admin/vencimientos").json()["vencimientos"]) == 1
    assert web.post(ruta, headers=CSRF).status_code == 200 and web.post(ruta, headers=CSRF).status_code == 422
    entrar(web, "ana@example.test")
    vista = web.get("/api/gimnasio").json()
    assert vista["membresia"]["dias"] == 4 and vista["sin_leer"] == 1


# ------------------------------------------------------------ RF-32 y 33: mensajes


def test_el_socio_responde_y_solo_lo_lee_quien_puede_contestar(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    usuario(web, repo, "profe@example.test", "entrenador")
    repo.guardar_rol("consulta", "", ["socios.ver"])
    usuario(web, repo, "consulta@example.test", "consulta")
    ana = usuario(web, repo, "ana@example.test")
    entrar(web, "ana@example.test")
    assert web.post("/api/gimnasio/mensajes", json={"texto": "¿Hay clase hoy?"}).status_code == 403
    assert web.post("/api/gimnasio/mensajes", json={"texto": "¿Hay clase hoy?"}, headers=CSRF).status_code == 201
    assert web.post("/api/gimnasio/mensajes", json={"texto": "x", "socio_id": 1}, headers=CSRF).status_code == 422
    assert web.get("/api/gimnasio").json()["sin_leer"] == 0  # lo propio no cuenta como pendiente
    web.post("/api/gimnasio/mensajes/leidos", headers=CSRF)

    entrar(web, "consulta@example.test")
    assert web.get("/api/admin/mensajes").status_code == 403
    assert web.get(f"/api/admin/socios/{ana}/gimnasio").json()["mensajes"] == []

    entrar(web, "profe@example.test")
    (charla,) = web.get("/api/admin/mensajes").json()["conversaciones"]
    assert charla["socio_id"] == ana and charla["sin_leer"] == 1 and charla["texto"] == "¿Hay clase hoy?"
    assert web.post(f"/api/admin/socios/{ana}/mensajes/leidos", headers=CSRF).status_code == 200
    assert web.get("/api/admin/mensajes").json()["conversaciones"][0]["sin_leer"] == 0
    web.post(f"/api/admin/socios/{ana}/mensajes", json={"texto": "Sí, a las 6"}, headers=CSRF)
    hilo = web.get(f"/api/admin/socios/{ana}/mensajes").json()["mensajes"]
    assert [(m["texto"], m["del_socio"]) for m in hilo] == [("Sí, a las 6", 0), ("¿Hay clase hoy?", 1)]
    entrar(web, "ana@example.test")
    assert web.get("/api/gimnasio").json()["sin_leer"] == 1


def test_el_socio_no_puede_inundar_de_mensajes(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    usuario(web, repo, "ana@example.test")
    entrar(web, "ana@example.test")
    codigos = [web.post("/api/gimnasio/mensajes", json={"texto": "hola"}, headers=CSRF).status_code
               for _ in range(MENSAJES_POR_HORA + 1)]
    assert codigos == [201] * MENSAJES_POR_HORA + [429]


def test_un_aviso_llega_a_todos_los_socios(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    usuario(web, repo, "jefa@example.test", "admin")
    ana, beto = usuario(web, repo, "ana@example.test"), usuario(web, repo, "beto@example.test")
    entrar(web, "ana@example.test")
    assert web.post("/api/admin/mensajes", json={"texto": "Hola"}, headers=CSRF).status_code == 403
    entrar(web, "jefa@example.test")
    r = web.post("/api/admin/mensajes", json={"texto": "Mañana abrimos a las 8"}, headers=CSRF)
    assert r.json() == {"enviados": 3}
    gimnasio = Gimnasio(repo.ruta)
    assert all(gimnasio.mensajes(s)[0]["texto"] == "Mañana abrimos a las 8" for s in (ana, beto))
    assert gimnasio.conversaciones() == []  # un aviso no abre conversaciones


# ------------------------------------------------------- RF-34: clases que se repiten


def test_una_clase_se_repite_cada_semana(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    usuario(web, repo, "jefa@example.test", "admin")
    entrar(web, "jefa@example.test")
    inicio = (datetime.now() + timedelta(days=1)).replace(second=0, microsecond=0)
    clase = {"nombre": "Yoga", "inicio": inicio.isoformat(), "cupo": 5, "semanas": 3}
    assert web.post("/api/admin/clases", json=clase, headers=CSRF).status_code == 201
    fechas = [datetime.fromisoformat(c["inicio"]) for c in Gimnasio(repo.ruta).clases()]
    assert fechas == [inicio + timedelta(weeks=n) for n in range(3)]
    for semanas in (0, 13):
        assert web.post("/api/admin/clases", json={**clase, "semanas": semanas}, headers=CSRF).status_code == 422


# ------------------------------------------------------- RF-35: visitas y afluencia


def test_visitas_del_mes_y_del_anterior(repo: Repositorio) -> None:
    asistencias, ana, otra = Asistencias(repo.ruta), _socio(repo, "Ana"), _socio(repo, "Otra")
    for dia in ("2026-01-31", "2026-02-01", "2026-02-28", "2026-03-01", "2026-03-10"):
        asistencias.registrar(ana, datetime.fromisoformat(f"{dia}T08:00"), "Jefa")
    asistencias.registrar(otra, datetime(2026, 3, 9, 8), "Jefa")
    assert asistencias.visitas(ana, date(2026, 3, 10)) == {"este_mes": 2, "mes_anterior": 2}
    assert asistencias.visitas(ana, date(2026, 1, 31)) == {"este_mes": 1, "mes_anterior": 0}  # cruza el año


def test_la_afluencia_promedia_el_mismo_dia_de_la_semana(repo: Repositorio) -> None:
    asistencias, ids, martes = Asistencias(repo.ruta), [_socio(repo, n) for n in ("Ana", "Beto", "Caro")], date(2026, 3, 24)
    assert asistencias.afluencia(martes) == []

    def entra(socio: int, dia: date, hora: int) -> None:
        asistencias.registrar(socio, datetime(dia.year, dia.month, dia.day, hora, 30), "Jefa")

    for socio in ids:
        entra(socio, martes - timedelta(weeks=1), 7)
    entra(ids[0], martes - timedelta(weeks=2), 9)
    entra(ids[0], martes - timedelta(days=1), 12)  # lunes: no cuenta
    entra(ids[1], martes, 7)  # hoy todavía no termina
    entra(ids[2], martes - timedelta(weeks=5), 20)  # demasiado antiguo
    assert asistencias.afluencia(martes) == [
        {"hora": 7, "media": 1.5}, {"hora": 8, "media": 0.0}, {"hora": 9, "media": 0.5},
    ]


# ------------------------------------------------------------------- migración


def test_una_base_de_la_version_anterior_conserva_sus_mensajes(tmp_path: Path) -> None:
    ruta = tmp_path / "vieja.db"
    repo = Repositorio(ruta)
    ana = _socio(repo, "Ana")
    Gimnasio(ruta).enviar_mensaje(ana, "Profe", "Hola")
    with transaccion(ruta) as c:  # se deja como estaba antes de la migración 4
        c.execute("ALTER TABLE mensajes DROP COLUMN del_socio")
        c.execute("PRAGMA user_version = 3")
    Repositorio(ruta)
    (mensaje,) = Gimnasio(ruta).mensajes(ana)
    assert mensaje["texto"] == "Hola" and mensaje["del_socio"] == 0 and MIGRACIONES[-1][0] >= 4


# ------------------------------------------------------------- RF-29: pantalla «Hoy»


def test_la_app_abre_en_hoy_y_una_parte_que_falla_no_tapa_las_demas(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    usuario(web, repo, "ana@example.test")
    entrar(web, "ana@example.test")
    html = web.get("/app").text
    assert re.search(r'id="tab-hoy" aria-selected="true"', html) and re.search(r'id="panel-hoy" class="panel"[^>]*(?<!hidden)>', html)
    assert "cambiarPanel('hoy')" in (RAIZ_WEB / "app.js").read_text(encoding="utf-8")
    assert "Promise.allSettled" in (RAIZ_WEB / "hoy.js").read_text(encoding="utf-8")
    datos = web.get("/api/gimnasio").json()  # todo lo que la pantalla necesita del gimnasio
    assert {"membresia", "clases", "visitas", "sin_leer"} <= set(datos) and "dias" in datos["membresia"]


@pytest.mark.parametrize("pagina", ["index.html", "admin.html", "landing.html"])
def test_los_scripts_de_una_pagina_no_repiten_nombres(pagina: str) -> None:
    """Dos `const` globales con el mismo nombre dejan la página sin funcionar y `node --check` no lo ve por archivo."""
    html = (RAIZ_WEB / pagina).read_text(encoding="utf-8")
    vistos: dict[str, str] = {}
    for script in re.findall(r'<script src="/static/([^"]+)"', html):
        codigo = (RAIZ_WEB / script).read_text(encoding="utf-8")
        for nombre in re.findall(r"^(?:const|let|function|async function)\s+([\w$]+)", codigo, re.M):
            assert nombre not in vistos, f"{nombre} está en {vistos[nombre]} y en {script}"
            vistos[nombre] = script


def test_la_ficha_del_panel_dice_en_que_se_mide_cada_record(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    ana = usuario(web, repo, "ana@example.test")
    usuario(web, repo, "jefa@example.test", "admin")
    entrar(web, "ana@example.test")
    dia = web.post("/api/rutina/generar", headers=CSRF).json()["dias"][0]
    tiempo = next(e for d in web.get("/api/rutina").json()["dias"] for e in d["ejercicios"] if e["medida"] == "segundos")
    serie = {"ejercicio_id": tiempo["ejercicio_id"], "serie": 1, "repeticiones": 30}
    assert dia and web.post("/api/series", json={"fecha": HOY.isoformat(), "series": [serie]}, headers=CSRF).status_code < 300
    entrar(web, "jefa@example.test")
    (record,) = web.get(f"/api/admin/socios/{ana}").json()["records"]
    assert record["medida"] == "segundos" and record["records"]["carga"] is None
