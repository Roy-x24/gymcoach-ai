"""v1.9: historial de rutinas, metas, lista de espera y pase de entrada."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from core.asistencia import VIGENCIA_SEGUNDOS, Pases, matriz_qr
from core.db import transaccion
from core.errors import AccesoDenegadoError, NoEncontradoError, ReglaDeNegocioError
from core.gimnasio import Gimnasio
from core.metas import MetaIn
from core.models import EntrenoIn, ProgresoIn, SocioIn
from core.planner import construir_rutina
from core.repositorio import Repositorio
from mcp_server.services import GymService
from tests.conftest import datos_socio
from tests.test_roles import entrar, usuario, web  # noqa: F401  (fixture)
from tests.test_web import CSRF

HOY = date.today()


def _con_rutina(repo: Repositorio, **cambios) -> tuple[GymService, int]:  # type: ignore[no-untyped-def]
    socio = repo.crear_socio(SocioIn(**datos_socio(**cambios)))
    servicio = GymService(repo, socio.id)
    servicio.guardar_rutina(socio.id, construir_rutina(socio, repo.listar_ejercicios()))
    return servicio, socio.id


# ------------------------------------------------------------------ historial


def test_la_rutina_anterior_se_archiva_y_se_puede_restaurar(repo: Repositorio) -> None:
    servicio, yo = _con_rutina(repo)
    original = servicio.obtener_rutina(yo)
    dias = repo.obtener_rutina(yo)
    servicio.guardar_rutina(yo, dias)  # igual: no ensucia el historial
    assert servicio.historial_rutinas(yo)["rutinas"] == []
    servicio.guardar_rutina(yo, dias[:1])
    (archivada,) = servicio.historial_rutinas(yo)["rutinas"]
    assert servicio.restaurar_rutina(yo, archivada["id"]) == original
    assert len(servicio.historial_rutinas(yo)["rutinas"]) == 2


def test_restaurar_vuelve_a_validar_y_respeta_al_dueno(repo: Repositorio) -> None:
    servicio, yo = _con_rutina(repo)
    servicio.guardar_rutina(yo, repo.obtener_rutina(yo)[:1])
    vieja = servicio.historial_rutinas(yo)["rutinas"][0]["id"]
    otro, el = _con_rutina(repo)
    with pytest.raises(NoEncontradoError):
        otro.restaurar_rutina(el, vieja)
    with pytest.raises(AccesoDenegadoError):
        otro.historial_rutinas(yo)
    repo.actualizar_socio(yo, SocioIn(**datos_socio(dias_disponibles=["domingo"])))
    actual = servicio.obtener_rutina(yo)
    with pytest.raises(ReglaDeNegocioError):
        servicio.restaurar_rutina(yo, vieja)
    assert servicio.obtener_rutina(yo) == actual


# ---------------------------------------------------------------------- metas


def _pesar(repo: Repositorio, socio_id: int, kilos: float, completo: bool = True) -> None:
    repo.guardar_progreso(socio_id, ProgresoIn(fecha=HOY, peso_kg=kilos, entrenamiento_completado=completo))


def test_las_metas_avanzan_con_los_datos_reales(repo: Repositorio) -> None:
    servicio, yo = _con_rutina(repo)  # 65.5 kg
    ejercicio = repo.listar_ejercicios()[0].id
    limite = HOY + timedelta(days=60)
    servicio.crear_meta(yo, MetaIn(tipo="peso", objetivo=61.5, limite=limite))
    servicio.crear_meta(yo, MetaIn(tipo="constancia", objetivo=10, limite=limite))
    servicio.crear_meta(yo, MetaIn(tipo="carga", objetivo=40, limite=limite, ejercicio_id=ejercicio))
    _pesar(repo, yo, 63.5)
    series = [{"ejercicio_id": ejercicio, "serie": 1, "repeticiones": 8, "carga_kg": 40}]
    servicio.registrar_series(yo, EntrenoIn(fecha=HOY, series=series))
    metas = {m["tipo"]: m for m in servicio.listar_metas(yo)["metas"]}
    assert metas["peso"]["porcentaje"] == 50 and metas["peso"]["estado"] == "activa"
    assert metas["constancia"]["actual"] == 1 and metas["constancia"]["porcentaje"] == 10
    assert metas["carga"]["estado"] == "cumplida" and metas["carga"]["porcentaje"] == 100
    with transaccion(repo.ruta) as c:
        c.execute("UPDATE metas SET creada = '2020-01-01', limite = '2020-02-01'")
    assert {m["estado"] for m in servicio.listar_metas(yo)["metas"]} == {"vencida"}


@pytest.mark.parametrize("meta,perfil", [
    ({"tipo": "peso", "objetivo": 45, "limite": HOY + timedelta(days=700)}, {}),  # bajo peso
    ({"tipo": "peso", "objetivo": 58, "limite": HOY + timedelta(days=14)}, {}),  # demasiado rápido
    ({"tipo": "peso", "objetivo": 64, "limite": HOY + timedelta(days=90)}, {"edad": 15}),  # menor de edad
    ({"tipo": "constancia", "objetivo": 50, "limite": HOY + timedelta(days=7)}, {}),
    ({"tipo": "constancia", "objetivo": 5, "limite": HOY}, {}),
    ({"tipo": "carga", "objetivo": 50, "limite": HOY + timedelta(days=30)}, {}),  # sin ejercicio
])
def test_metas_peligrosas_o_imposibles_se_rechazan(repo: Repositorio, meta: dict, perfil: dict) -> None:
    servicio, yo = _con_rutina(repo, **perfil)
    with pytest.raises(ReglaDeNegocioError):
        servicio.crear_meta(yo, MetaIn(**meta))
    assert servicio.listar_metas(yo)["metas"] == []


def test_nadie_ve_ni_borra_metas_ajenas(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    usuario(web, repo, "ana@example.test")
    usuario(web, repo, "beto@example.test")
    entrar(web, "ana@example.test")
    cuerpo = {"tipo": "constancia", "objetivo": 5, "limite": (HOY + timedelta(days=30)).isoformat()}
    meta = web.post("/api/metas", json=cuerpo, headers=CSRF).json()["metas"][0]["id"]
    assert web.post("/api/metas", json=cuerpo).status_code == 403  # sin anti-CSRF
    entrar(web, "beto@example.test")
    assert web.get("/api/metas").json()["metas"] == []
    assert web.delete(f"/api/metas/{meta}", headers=CSRF).status_code == 404
    entrar(web, "ana@example.test")
    assert web.delete(f"/api/metas/{meta}", headers=CSRF).json()["metas"] == []


# ------------------------------------------------------------- lista de espera


def _clase(repo: Repositorio, cupo: int, personas: int) -> tuple[Gimnasio, int, list[int]]:
    gimnasio = Gimnasio(repo.ruta)
    gimnasio.crear_clase("Spinning", datetime.now() + timedelta(days=1), cupo)
    ids = [repo.crear_socio(SocioIn(**datos_socio(nombre=f"Socio {i}"))).id for i in range(personas)]
    return gimnasio, gimnasio.clases()[0]["id"], ids


def test_al_cancelar_entra_el_primero_de_la_espera(repo: Repositorio) -> None:
    gimnasio, clase, (a, b, c, d) = _clase(repo, 1, 4)
    with pytest.raises(ReglaDeNegocioError):
        gimnasio.entrar_en_espera(clase, b)  # todavía hay lugar
    gimnasio.reservar(clase, a)
    gimnasio.entrar_en_espera(clase, b)
    gimnasio.entrar_en_espera(clase, c)
    with pytest.raises(ReglaDeNegocioError):
        gimnasio.entrar_en_espera(clase, b)
    assert gimnasio.clases(c)[0]["turno"] == 2 and gimnasio.clases(d)[0]["turno"] == 0
    gimnasio.cancelar(clase, a)
    assert gimnasio.inscritos(clase) == ["Socio 1"]
    assert "Spinning" in gimnasio.mensajes(b)[0]["texto"] and gimnasio.mensajes(c) == []
    repo.eliminar_socio(b)
    with pytest.raises(ReglaDeNegocioError):
        gimnasio.reservar(clase, d)  # hay hueco, pero c estaba antes
    gimnasio.asignar_libres()
    assert gimnasio.inscritos(clase) == ["Socio 2"]


def test_reservas_y_cancelaciones_a_la_vez_no_superan_el_cupo(repo: Repositorio) -> None:
    gimnasio, clase, ids = _clase(repo, 3, 12)

    def intentar(socio: int) -> None:
        try:
            gimnasio.reservar(clase, socio)
        except ReglaDeNegocioError:
            gimnasio.entrar_en_espera(clase, socio)

    with ThreadPoolExecutor(6) as grupo:
        list(grupo.map(intentar, ids))
        list(grupo.map(lambda s: gimnasio.cancelar(clase, s), ids[:4]))
    estado = gimnasio.clases()[0]
    assert estado["ocupados"] == 3
    with transaccion(repo.ruta) as c:
        assert c.execute(
            "SELECT COUNT(*) FROM reservas r JOIN lista_espera e USING (clase_id, socio_id)"
        ).fetchone()[0] == 0


# ------------------------------------------------------------- pase de entrada


def test_el_pase_es_de_un_solo_uso_y_caduca() -> None:
    ahora = [0.0]
    pases = Pases(lambda: ahora[0])
    viejo, nuevo = pases.emitir(1), pases.emitir(1)
    assert pases.canjear(viejo) is None  # pedir otro invalida el anterior
    assert pases.canjear(f"{nuevo[:4].lower()}-{nuevo[4:]}") == 1 and pases.canjear(nuevo) is None
    tarde = pases.emitir(2)
    ahora[0] = VIGENCIA_SEGUNDOS + 1
    assert pases.canjear(tarde) is None
    filas = matriz_qr(nuevo)
    assert len(filas) == len(filas[0]) and set("".join(filas)) == {"0", "1"}


def test_registrar_la_entrada_exige_permiso_y_un_pase_valido(web: TestClient, repo: Repositorio) -> None:  # noqa: F811
    usuario(web, repo, "jefa@example.test", "admin")
    usuario(web, repo, "ana@example.test")
    entrar(web, "ana@example.test")
    pase = web.post("/api/gimnasio/pase", headers=CSRF).json()
    assert web.post("/api/admin/asistencia", json={"codigo": pase["codigo"]}, headers=CSRF).status_code == 403
    entrar(web, "jefa@example.test")
    enviar = lambda codigo: web.post("/api/admin/asistencia", json={"codigo": codigo}, headers=CSRF)  # noqa: E731
    r = enviar(pase["codigo"])
    assert r.status_code == 200 and r.json()["nueva"] and r.json()["membresia"] == "sin"
    assert enviar(pase["codigo"]).status_code == 422
    assert [e["nombre"] for e in web.get("/api/admin/asistencia").json()["entradas"]] == ["Persona"]
    entrar(web, "ana@example.test")
    assert len(web.get("/api/gimnasio").json()["entradas"]) == 1
    assert web.get("/api/admin/asistencia").status_code == 403
