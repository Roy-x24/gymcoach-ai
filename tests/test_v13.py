"""v1.3: descarga, cambio de ejercicio, medidas, fotos, diario, panel de entrenador y estáticos."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.main import create_app
from core import panel
from core.alternativas import alternativas
from core.catalogo import CATALOGO_SEMILLA
from core.descarga import estado, semanas_seguidas
from core.errors import AccesoDenegadoError, ReglaDeNegocioError
from core.models import (
    CambioEjercicioIn,
    ComidaIn,
    Dia,
    Ejercicio,
    Equipo,
    GrupoMuscular,
    MedidasIn,
    Nivel,
    ProgresoIn,
    Socio,
    SocioIn,
)
from core.planner import construir_rutina
from core.progresion import Accion, calcular_progresion
from core.repositorio import Repositorio
from mcp_server.services import GymService
from tests.conftest import acceso, datos_socio
from tests.test_web import CSRF, Entorno, entorno  # noqa: F401  (fixture)
from web.admin import SesionesAdmin

RAIZ_WEB = Path(__file__).resolve().parent.parent / "web" / "static"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 32
HOY = date(2026, 6, 15)  # lunes


def _con_rutina(repo: Repositorio, **cambios: object) -> Socio:
    s = repo.crear_socio(SocioIn(**datos_socio(equipo=["mancuernas", "barra"], nivel="intermedio", dias_disponibles=["lunes", "miercoles", "viernes"], **cambios)))
    svc = GymService(repo, s.id)
    svc.guardar_rutina(s.id, construir_rutina(Socio(**svc.obtener_socio(s.id)), repo.listar_ejercicios()))
    return s


# ===================================================================== descarga


def _semanas(n: int, desde: date = HOY, por_semana: int = 2) -> set[date]:
    lunes = desde - timedelta(days=desde.weekday())
    return {lunes - timedelta(weeks=s, days=-d) for s in range(n) for d in range(por_semana)}


def test_cuenta_semanas_seguidas_y_se_corta_con_una_semana_floja() -> None:
    hechos = _semanas(6)
    assert semanas_seguidas(hechos, HOY + timedelta(days=1), 3) == 6
    hechos.discard(HOY - timedelta(weeks=2))  # una semana con 1 solo entreno
    hechos.discard(HOY - timedelta(weeks=2) + timedelta(days=1))
    assert semanas_seguidas(hechos, HOY + timedelta(days=1), 3) == 2


def test_la_semana_en_curso_no_penaliza_si_aun_no_llega_al_minimo() -> None:
    hechos = _semanas(5, HOY - timedelta(weeks=1))  # 5 semanas completas ya pasadas; esta, vacía
    assert semanas_seguidas(hechos, HOY, 3) == 5


def test_se_recomienda_descarga_tras_5_semanas_y_no_si_hay_una_reciente() -> None:
    hechos = _semanas(6)
    assert estado(hechos, HOY, 3, None).recomendada
    assert not estado(_semanas(4), HOY, 3, None).recomendada
    reciente = estado(hechos, HOY, 3, HOY - timedelta(days=20))
    assert not reciente.recomendada


def test_descarga_activa_dura_7_dias() -> None:
    e = estado(set(), HOY, 3, HOY - timedelta(days=3))
    assert e.activa and e.hasta == HOY + timedelta(days=3) and not e.recomendada
    assert not estado(set(), HOY, 3, HOY - timedelta(days=7)).activa


def test_las_semanas_de_antes_de_una_descarga_no_cuentan() -> None:
    hechos = _semanas(8)
    e = estado(hechos, HOY, 3, HOY - timedelta(days=21))  # descarga del 25 al 31 de mayo
    assert e.semanas_seguidas == 3 and not e.recomendada  # solo cuentan desde el 1 de junio


def test_en_descarga_la_sugerencia_baja_la_carga_un_10_por_ciento() -> None:
    barra = Ejercicio(id=1, nombre="Press de banca con barra", grupo_muscular=GrupoMuscular.PECHO, equipo=Equipo.BARRA, nivel=Nivel.INTERMEDIO)
    from core.models import SerieRegistrada
    series = [SerieRegistrada(fecha=HOY, ejercicio_id=1, serie=i, repeticiones=8, carga_kg=60) for i in (1, 2, 3)]
    p = calcular_progresion(series, {1: barra}, {1: (3, 8)}, descarga=True)[0]
    assert p.sugerencia.accion is Accion.DESCARGA and p.sugerencia.carga_kg == 54


def test_servicio_inicia_y_termina_la_descarga(repo: Repositorio) -> None:
    s = _con_rutina(repo)
    svc = GymService(repo, s.id)
    assert not svc.estado_descarga(s.id).activa
    assert svc.iniciar_descarga(s.id)["activa"] is True
    assert svc.terminar_descarga(s.id)["activa"] is False


# ========================================================== cambio de ejercicio


def _catalogo(repo: Repositorio) -> list[Ejercicio]:
    return repo.listar_ejercicios()


def test_las_alternativas_respetan_grupo_equipo_nivel_y_dia(repo: Repositorio) -> None:
    socio = Socio(id=1, **datos_socio(equipo=["mancuernas"], nivel="principiante"))
    cat = _catalogo(repo)
    press = next(e for e in cat if e.nombre == "Press con mancuernas en banco")
    alts = alternativas(socio, press, cat, {press.id})
    assert alts and all(a.grupo_muscular is press.grupo_muscular for a in alts)
    assert all(a.equipo in {Equipo.MANCUERNAS, Equipo.PESO_CORPORAL} for a in alts)
    assert all(a.nivel.rango <= socio.nivel.rango and a.id != press.id for a in alts)
    bloqueado = alternativas(socio, press, cat, {press.id, alts[0].id})
    assert alts[0].id not in {a.id for a in bloqueado}


def test_cambiar_ejercicio_guarda_una_rutina_valida(repo: Repositorio) -> None:
    s = _con_rutina(repo)
    svc = GymService(repo, s.id)
    dia = svc.obtener_rutina(s.id)["dias"][0]
    viejo = dia["ejercicios"][0]
    nuevo = svc.alternativas(s.id, dia["dia"], viejo["ejercicio_id"])["alternativas"][0]
    rutina = svc.cambiar_ejercicio(s.id, CambioEjercicioIn(dia=dia["dia"], ejercicio_id=viejo["ejercicio_id"], nuevo_id=nuevo["id"]))
    ids = [e["ejercicio_id"] for e in rutina["dias"][0]["ejercicios"]]
    assert nuevo["id"] in ids and viejo["ejercicio_id"] not in ids
    assert ids.index(nuevo["id"]) == 0  # ocupa el mismo lugar


def test_no_se_puede_cambiar_por_un_ejercicio_que_no_es_alternativa(repo: Repositorio) -> None:
    s = _con_rutina(repo)
    svc = GymService(repo, s.id)
    dia = svc.obtener_rutina(s.id)["dias"][0]
    viejo = dia["ejercicios"][0]
    otro_grupo = next(e for e in _catalogo(repo) if e.grupo_muscular.value != viejo["grupo_muscular"] and e.equipo in {Equipo.PESO_CORPORAL})
    for nuevo_id in (otro_grupo.id, 99999, viejo["ejercicio_id"]):
        with pytest.raises(ReglaDeNegocioError):
            svc.cambiar_ejercicio(s.id, CambioEjercicioIn(dia=dia["dia"], ejercicio_id=viejo["ejercicio_id"], nuevo_id=nuevo_id))


def test_cambio_de_ejercicio_por_la_web_y_aislamiento(entorno: Entorno) -> None:  # noqa: F811
    entorno.entrar(entorno.a)
    entorno.post("/api/rutina/generar")
    dia = entorno.cliente.get("/api/rutina").json()["dias"][0]
    for ejercicio in dia["ejercicios"]:  # el primero con equivalentes (hay grupos con un solo ejercicio posible)
        viejo = ejercicio["ejercicio_id"]
        r = entorno.cliente.get("/api/rutina/alternativas", params={"dia": dia["dia"], "ejercicio_id": viejo})
        assert r.status_code == 200
        if r.json()["alternativas"]:
            break
    else:
        pytest.fail("ningún ejercicio tiene alternativas")
    nuevo = r.json()["alternativas"][0]["id"]
    assert entorno.post("/api/rutina/cambiar", json={"dia": dia["dia"], "ejercicio_id": viejo, "nuevo_id": nuevo}).status_code == 200
    # un ejercicio que no está en tu rutina de ese día → 404; sin CSRF → 403; sin sesión → 401
    assert entorno.cliente.get("/api/rutina/alternativas", params={"dia": dia["dia"], "ejercicio_id": 9999}).status_code == 404
    assert entorno.cliente.post("/api/rutina/cambiar", json={"dia": dia["dia"], "ejercicio_id": nuevo, "nuevo_id": viejo}).status_code == 403
    entorno.cliente.post("/api/salir", headers=CSRF)
    assert entorno.cliente.get("/api/descarga").status_code == 401


# =================================================================== medidas


def test_las_medidas_se_validan() -> None:
    with pytest.raises(ValidationError):
        MedidasIn(fecha=date.today())  # ninguna medida
    for campo, valor in (("cintura_cm", 10), ("grasa_pct", 90), ("brazo_cm", -3)):
        with pytest.raises(ValidationError):
            MedidasIn(fecha=date.today(), **{campo: valor})
    with pytest.raises(ValidationError):
        MedidasIn(fecha=date.today() + timedelta(days=1), cintura_cm=80)


def test_medidas_por_la_web_con_imc(entorno: Entorno) -> None:  # noqa: F811
    entorno.entrar(entorno.a)
    assert entorno.post("/api/medidas", json={"fecha": (date.today() - timedelta(days=7)).isoformat(), "cintura_cm": 82}).status_code == 200
    assert entorno.post("/api/medidas", json={"fecha": date.today().isoformat(), "cintura_cm": 80, "brazo_cm": 31.5}).status_code == 200
    datos = entorno.cliente.get("/api/medidas").json()
    assert [m["cintura_cm"] for m in datos["medidas"]] == [80, 82]  # más recientes primero
    assert datos["imc"] == round(65.5 / 1.65**2, 1)
    # reemplazar la misma fecha no duplica
    entorno.post("/api/medidas", json={"fecha": date.today().isoformat(), "cintura_cm": 79})
    assert len(entorno.cliente.get("/api/medidas").json()["medidas"]) == 2
    assert entorno.post("/api/medidas", json={"fecha": date.today().isoformat()}).status_code == 422
    entorno.entrar(entorno.b)
    assert entorno.cliente.get("/api/medidas").json()["medidas"] == []


# ===================================================================== fotos


def _subir(e: Entorno, datos: bytes, tipo: str = "image/png", **params: str):  # type: ignore[no-untyped-def]
    return e.cliente.post("/api/fotos", content=datos, params=params, headers={**CSRF, "Content-Type": tipo})


def test_subir_ver_y_borrar_una_foto(entorno: Entorno) -> None:  # noqa: F811
    entorno.entrar(entorno.a)
    for datos, tipo in ((PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp")):
        assert _subir(entorno, datos, tipo).status_code == 201
    lista = entorno.cliente.get("/api/fotos").json()
    assert len(lista["fotos"]) == 3
    foto = lista["fotos"][-1]["id"]
    r = entorno.cliente.get(f"/api/fotos/{foto}")
    assert r.status_code == 200 and r.content in {PNG, JPEG, WEBP} and r.headers["cache-control"] == "no-store"
    assert r.headers["content-type"] in {"image/png", "image/jpeg", "image/webp"}
    carpeta = Path(entorno.repo.ruta).parent / "fotos" / str(entorno.a)
    assert len(list(carpeta.iterdir())) == 3
    assert entorno.cliente.delete(f"/api/fotos/{foto}", headers=CSRF).status_code == 200
    assert len(list(carpeta.iterdir())) == 2 and entorno.cliente.get(f"/api/fotos/{foto}").status_code == 404


def test_las_fotos_de_un_socio_no_las_ve_ni_borra_otro(entorno: Entorno) -> None:  # noqa: F811
    entorno.entrar(entorno.a)
    foto = _subir(entorno, PNG).json()["id"]
    entorno.entrar(entorno.b)
    assert entorno.cliente.get(f"/api/fotos/{foto}").status_code == 404
    assert entorno.cliente.delete(f"/api/fotos/{foto}", headers=CSRF).status_code == 404
    assert entorno.cliente.get("/api/fotos").json()["fotos"] == []
    entorno.entrar(entorno.a)
    assert entorno.cliente.get(f"/api/fotos/{foto}").status_code == 200  # sigue intacta


def test_solo_se_aceptan_imagenes_reales_aunque_mientan_el_tipo(entorno: Entorno) -> None:  # noqa: F811
    entorno.entrar(entorno.a)
    for falso in (b"<script>alert(1)</script>", b"GIF89a" + b"\x00" * 20, b"MZ" + b"\x00" * 50, b""):
        r = _subir(entorno, falso, "image/png")
        assert r.status_code == 422, falso
    assert entorno.cliente.get("/api/fotos").json()["fotos"] == []


def test_limites_de_tamano_fecha_y_cantidad(entorno: Entorno) -> None:  # noqa: F811
    entorno.entrar(entorno.a)
    assert _subir(entorno, PNG + b"\x00" * (6 * 1024 * 1024)).status_code == 422
    assert _subir(entorno, PNG, fecha=(date.today() + timedelta(days=2)).isoformat()).status_code == 422
    assert _subir(entorno, PNG, fecha="1999-01-01").status_code == 422
    assert entorno.cliente.post("/api/fotos", content=PNG, headers={"Content-Type": "image/png"}).status_code == 403  # sin CSRF


def test_maximo_de_fotos_por_socio(entorno: Entorno, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    import web.rutas_extra as extra
    monkeypatch.setattr(extra, "FOTOS_MAX", 2)
    entorno.entrar(entorno.a)
    assert _subir(entorno, PNG).status_code == 201 and _subir(entorno, PNG).status_code == 201
    assert _subir(entorno, PNG).status_code == 422


def test_el_nombre_del_archivo_lo_decide_el_servidor(entorno: Entorno) -> None:  # noqa: F811
    entorno.entrar(entorno.a)
    r = entorno.cliente.post("/api/fotos?fecha=2026-01-01", content=PNG, headers={**CSRF, "Content-Type": "image/png",
                                                                                   "Content-Disposition": 'attachment; filename="../../x.png"'})
    assert r.status_code == 201
    carpeta = Path(entorno.repo.ruta).parent / "fotos"
    nombres = [p.name for p in carpeta.rglob("*") if p.is_file()]
    assert len(nombres) == 1 and re.fullmatch(r"[0-9a-f]{32}\.png", nombres[0])
    assert not (carpeta.parent / "x.png").exists()


def test_las_fotos_exigen_sesion(entorno: Entorno) -> None:  # noqa: F811
    assert entorno.cliente.get("/api/fotos").status_code == 401
    assert entorno.cliente.get("/api/fotos/1").status_code == 401


# ===================================================================== diario


def test_diario_de_comidas_y_agua(entorno: Entorno) -> None:  # noqa: F811
    entorno.entrar(entorno.a)
    hoy = date.today().isoformat()
    r = entorno.post("/api/diario/comida", json={"fecha": hoy, "momento": "desayuno", "descripcion": "Avena con leche", "kcal": 320, "proteina_g": 12})
    assert r.status_code == 201 and r.json()["kcal"] == 320
    entorno.post("/api/diario/comida", json={"fecha": hoy, "momento": "cena", "descripcion": "Pollo con arroz", "kcal": 600, "proteina_g": 40.5})
    d = entorno.cliente.put("/api/diario/agua", json={"fecha": hoy, "ml": 750}, headers=CSRF).json()
    assert d["kcal"] == 920 and d["proteina_g"] == 52.5 and d["agua_ml"] == 750 and len(d["comidas"]) == 2
    quitar = d["comidas"][0]["id"]
    d = entorno.cliente.delete(f"/api/diario/comida/{quitar}", params={"fecha": hoy}, headers=CSRF).json()
    assert d["kcal"] == 600 and len(d["comidas"]) == 1
    assert entorno.cliente.get("/api/diario", params={"fecha": (date.today() - timedelta(days=1)).isoformat()}).json()["comidas"] == []


def test_el_diario_es_privado_y_no_se_borra_lo_de_otro(entorno: Entorno) -> None:  # noqa: F811
    entorno.entrar(entorno.a)
    hoy = date.today().isoformat()
    cid = entorno.post("/api/diario/comida", json={"fecha": hoy, "momento": "otro", "descripcion": "Snack", "kcal": 100}).json()["comidas"][0]["id"]
    entorno.entrar(entorno.b)
    assert entorno.cliente.get("/api/diario").json()["comidas"] == []
    assert entorno.cliente.delete(f"/api/diario/comida/{cid}", params={"fecha": hoy}, headers=CSRF).status_code == 404
    entorno.entrar(entorno.a)
    assert len(entorno.cliente.get("/api/diario").json()["comidas"]) == 1


@pytest.mark.parametrize("cambios", [
    {"kcal": -1}, {"kcal": 99999}, {"descripcion": ""}, {"descripcion": "   "}, {"momento": "madrugada"},
    {"proteina_g": 9999}, {"fecha": (date.today() + timedelta(days=3)).isoformat()}, {"socio_id": 2},
])
def test_comidas_invalidas_se_rechazan(entorno: Entorno, cambios: dict) -> None:  # noqa: F811
    entorno.entrar(entorno.a)
    cuerpo = {"fecha": date.today().isoformat(), "momento": "cena", "descripcion": "Algo", "kcal": 100} | cambios
    assert entorno.post("/api/diario/comida", json=cuerpo).status_code == 422


def test_agua_se_limita_y_las_descripciones_se_limpian() -> None:
    with pytest.raises(ValidationError):
        ComidaIn(fecha=date.today(), momento="cena", descripcion="x" * 121, kcal=1)
    assert ComidaIn(fecha=date.today(), momento="cena", descripcion="Arroz\x00\x07 \n con pollo", kcal=1).descripcion == "Arroz con pollo"


def test_agua_fuera_de_rango_se_rechaza(entorno: Entorno) -> None:  # noqa: F811
    entorno.entrar(entorno.a)
    for ml in (-1, 20000):
        assert entorno.cliente.put("/api/diario/agua", json={"fecha": date.today().isoformat(), "ml": ml}, headers=CSRF).status_code == 422


# ============================================================ panel de entrenador


def _socio_activo(repo: Repositorio, nombre: str, dias_atras: list[int]) -> Socio:
    s = _con_rutina(repo, nombre=nombre)
    for d in dias_atras:
        repo.guardar_progreso(s.id, ProgresoIn(fecha=date.today() - timedelta(days=d), peso_kg=70, entrenamiento_completado=True))
    return s


def test_estados_de_los_socios(repo: Repositorio) -> None:
    a = _socio_activo(repo, "Ana", [1, 3])
    b = _socio_activo(repo, "Beto", [10])
    c = _socio_activo(repo, "Carla", [30])
    d = _con_rutina(repo, nombre="Diego")
    por_id = {f.id: f for f in panel.filas(repo, date.today())}
    assert por_id[a.id].estado == "activo" and por_id[b.id].estado == "en_riesgo"
    assert por_id[c.id].estado == "inactivo" and por_id[d.id].estado == "nuevo"
    orden = [f.estado for f in panel.filas(repo, date.today())]
    assert orden == ["inactivo", "en_riesgo", "nuevo", "activo"]  # primero quien necesita atención


def test_adherencia_y_totales(repo: Repositorio) -> None:
    s = _socio_activo(repo, "Ana", [1, 2, 8, 9, 15, 16])  # 6 de 12 planificados (3 días × 4 semanas)
    fila = panel.fila_de(repo, s, date.today())
    assert fila.adherencia_pct == 50 and fila.entrenos_28d == 6 and fila.dias_rutina == 3
    r = panel.resumen(repo, date.today())
    assert r.total == 1 and r.activos == 1 and r.adherencia_media == 50 and sum(r.entrenos_por_dia.values()) == 6
    assert len(r.entrenos_por_semana) == 8 and r.con_telegram == 0


def test_la_adherencia_no_pasa_de_100(repo: Repositorio) -> None:
    s = _socio_activo(repo, "Ana", list(range(0, 28)))
    assert panel.fila_de(repo, s, date.today()).adherencia_pct == 100


@pytest.fixture()
def admin(repo: Repositorio):  # type: ignore[no-untyped-def]
    socio = _socio_activo(repo, "Ana Pérez", [1, 2])
    repo.actualizar_telegram(socio.id, "123456")
    with TestClient(create_app(repo, "k", bot=False, admin_clave="clave-del-gimnasio")) as cliente:
        yield cliente, socio


def _entrar_admin(cliente: TestClient, clave: str = "clave-del-gimnasio"):  # type: ignore[no-untyped-def]
    return cliente.post("/api/admin/entrar", json={"clave": clave}, headers=CSRF)


def test_el_panel_exige_la_clave(admin) -> None:  # type: ignore[no-untyped-def]
    cliente, socio = admin
    for ruta in ("/api/admin/resumen", "/api/admin/socios", f"/api/admin/socios/{socio.id}"):
        assert cliente.get(ruta).status_code == 401
    assert _entrar_admin(cliente, "equivocada").status_code == 401
    assert cliente.get("/api/admin/resumen").status_code == 401
    assert cliente.post("/api/admin/entrar", json={"clave": "clave-del-gimnasio"}).status_code == 403  # sin CSRF
    assert _entrar_admin(cliente).status_code == 200
    assert cliente.get("/api/admin/resumen").json()["total"] == 1


def test_la_sesion_de_socio_no_abre_el_panel(admin, repo: Repositorio) -> None:  # type: ignore[no-untyped-def]
    cliente, socio = admin
    cliente.post("/api/entrar", json=acceso(repo, socio.id), headers=CSRF)
    assert cliente.get("/api/admin/socios").status_code == 401
    _entrar_admin(cliente)
    cliente.post("/api/salir", headers=CSRF)  # salir como socio no cierra la sesión de entrenador
    assert cliente.get("/api/admin/socios").status_code == 200
    cliente.post("/api/admin/salir", headers=CSRF)
    assert cliente.get("/api/admin/socios").status_code == 401


def test_la_cookie_de_entrenador_esta_acotada(admin) -> None:  # type: ignore[no-untyped-def]
    cliente, _ = admin
    cookie = _entrar_admin(cliente).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api/admin" in cookie


def test_intentos_de_clave_limitados_por_ip(admin) -> None:  # type: ignore[no-untyped-def]
    cliente, _ = admin
    for _ in range(5):
        assert _entrar_admin(cliente, "mala").status_code == 401
    assert _entrar_admin(cliente, "mala").status_code == 429
    assert _entrar_admin(cliente).status_code == 429  # ni con la buena durante el bloqueo


def test_el_panel_no_expone_el_telegram_ni_permite_escribir(admin) -> None:  # type: ignore[no-untyped-def]
    cliente, socio = admin
    _entrar_admin(cliente)
    detalle = cliente.get(f"/api/admin/socios/{socio.id}")
    assert detalle.status_code == 200 and "123456" not in detalle.text and "telegram_chat_id" not in detalle.text
    fila = cliente.get("/api/admin/socios").json()["socios"][0]
    assert fila["telegram"] is True and "123456" not in json.dumps(fila)
    for metodo in ("post", "put", "delete"):
        assert getattr(cliente, metodo)(f"/api/admin/socios/{socio.id}", headers=CSRF).status_code in {404, 405}
    assert cliente.get("/api/admin/socios/9999").status_code == 404


def test_sin_clave_configurada_el_panel_esta_deshabilitado(repo: Repositorio) -> None:
    with TestClient(create_app(repo, "k", bot=False, admin_clave="")) as cliente:
        assert cliente.get("/api/admin/estado").json() == {"configurado": False, "sesion": False}
        assert cliente.post("/api/admin/entrar", json={"clave": ""}, headers=CSRF).status_code in {422, 503}
        assert cliente.post("/api/admin/entrar", json={"clave": "x"}, headers=CSRF).status_code == 503
        assert cliente.get("/api/admin/resumen").status_code == 503


def test_la_sesion_de_entrenador_expira() -> None:
    ahora = [0.0]
    sesiones = SesionesAdmin(reloj=lambda: ahora[0])
    token = sesiones.crear()
    ahora[0] = 29 * 60
    assert sesiones.valida(token)  # se renueva con el uso
    ahora[0] += 31 * 60
    assert not sesiones.valida(token) and not sesiones.valida(None) and not sesiones.valida("inventado")


def test_la_pagina_del_panel_se_sirve_con_csp(entorno: Entorno) -> None:  # noqa: F811
    r = entorno.cliente.get("/admin")
    assert r.status_code == 200 and "Panel de entrenador" in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"] and "'unsafe-inline'" not in r.headers["content-security-policy"]


# ================================================================== estáticos


def test_hay_calentamiento_y_estiramientos_para_cada_grupo_muscular() -> None:
    datos = json.loads((RAIZ_WEB / "calentamiento.json").read_text(encoding="utf-8"))
    assert datos["general"]
    for grupo in GrupoMuscular:
        bloque = datos["grupos"][grupo.value]
        assert bloque["calentamiento"] and bloque["estiramientos"], grupo
        for item in bloque["calentamiento"] + bloque["estiramientos"] + datos["general"]:
            assert item["nombre"] and 10 <= item["segundos"] <= 120 and len(item["detalle"]) >= 20


def test_el_catalogo_de_alimentos_es_valido() -> None:
    alimentos = json.loads((RAIZ_WEB / "alimentos.json").read_text(encoding="utf-8"))
    nombres = [a["nombre"] for a in alimentos]
    assert len(alimentos) >= 30 and len(set(nombres)) == len(nombres)
    for a in alimentos:
        assert 0 <= a["kcal"] <= 1500 and 0 <= a["proteina"] <= 100 and a["porcion"]


@pytest.mark.parametrize("pagina", ["index.html", "landing.html", "admin.html"])
def test_el_html_no_traga_el_resto_de_la_pagina_con_un_comentario_sin_cerrar(pagina: str) -> None:
    html = (RAIZ_WEB / pagina).read_text(encoding="utf-8")
    assert html.count("<!--") == html.count("-->")
    sin_comentarios = re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)
    for script in re.findall(r'<script src="([^"]+)"', html):
        assert script in sin_comentarios, script


def test_todos_los_scripts_de_la_app_estan_enlazados_y_en_orden() -> None:
    html = (RAIZ_WEB / "index.html").read_text(encoding="utf-8")
    orden = ["app.js", "animaciones.js", "entreno.js", "logros.js", "fuerza.js", "inteligente.js", "medidas.js", "diario.js", "nutricion.js", "telegram.js", "pwa.js"]
    posiciones = [html.index(f'src="/static/{s}"') for s in orden]
    assert posiciones == sorted(posiciones)
    # Los scripts de la app no pueden faltar en el HTML: cada .js (salvo los de otras páginas) está enlazado.
    otros = {"landing.js", "admin.js", "sw.js"}
    for js in RAIZ_WEB.glob("*.js"):
        if js.name not in otros:
            assert f'src="/static/{js.name}"' in html, js.name


def test_el_service_worker_precarga_lo_nuevo_y_no_guarda_fotos_ni_admin() -> None:
    sw = (RAIZ_WEB / "sw.js").read_text(encoding="utf-8")
    for archivo in ("inteligente.js", "medidas.js", "diario.js", "calentamiento.json", "alimentos.json"):
        assert f"/static/{archivo}" in sw
    ofline = re.search(r"API_OFFLINE = \[(.*?)\];", sw, re.DOTALL).group(1)  # type: ignore[union-attr]
    assert "fotos" not in ofline and "admin" not in ofline and "telegram" not in ofline
    assert "/api/descarga" in ofline and "/api/diario" in ofline


def test_las_fotos_no_se_cargan_desde_otros_origenes(entorno: Entorno) -> None:  # noqa: F811
    csp = entorno.cliente.get("/app").headers["content-security-policy"]
    assert "img-src 'self' data:" in csp


def test_catalogo_semilla_sigue_intacto() -> None:
    assert len(CATALOGO_SEMILLA) >= 38 and {d.value for d in Dia} >= {"lunes", "domingo"}
    _ = AccesoDenegadoError  # (se importa para documentar el error de aislamiento)


def test_cada_movimiento_de_calentamiento_y_estiramiento_tiene_animacion() -> None:
    datos = json.loads((RAIZ_WEB / "calentamiento.json").read_text(encoding="utf-8"))
    nombres = {i["nombre"] for i in datos["general"]}
    for bloque in datos["grupos"].values():
        nombres |= {i["nombre"] for i in bloque["calentamiento"] + bloque["estiramientos"]}
    js = (RAIZ_WEB / "animaciones.js").read_text(encoding="utf-8")
    con_demo = set(re.findall(r"^  '([^']+)': \['\w+'", js, re.M))
    assert not nombres - con_demo, nombres - con_demo
