"""Gimnasio de ejemplo para el modo demostración. Personas y datos inventados."""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from pathlib import Path

from core.asistencia import Asistencias
from core.db import transaccion
from core.gimnasio import Gimnasio
from core.metas import MetaIn, Metas, TipoMeta
from core.models import AguaIn, ComidaIn, Dia, DiaRutina, Medida, MedidasIn, ProgresoIn, SerieIn, SocioIn
from core.planner import construir_rutina
from core.repositorio import Repositorio

SEMANAS = 10
PLAN = "de ejemplo"
CUENTAS = {"admin": "duena@demo.invalid", "entrenador": "entrenador@demo.invalid", "socio": "socio@demo.invalid"}
SEMANA_BASE = ["lunes", "miercoles", "viernes"]

# nombre, edad, peso, altura, nivel, objetivo, días, equipo, constancia, último día activo (hace N días)
PERSONAS: tuple[tuple[str, int, float, int, str, str, list[str], list[str], float, int], ...] = (
    ("Dueña de ejemplo", 41, 64, 166, "intermedio", "mantenimiento", ["martes", "jueves"], ["mancuernas"], .8, 0),
    ("Entrenador de ejemplo", 33, 78, 178, "avanzado", "ganar_musculo", SEMANA_BASE, ["barra", "mancuernas"], .9, 0),
    ("Socia de ejemplo", 29, 70, 168, "intermedio", "perder_grasa",
     ["lunes", "martes", "jueves", "viernes"], ["mancuernas", "maquina", "polea"], .92, 0),
    ("Marta Ejemplo", 36, 82, 160, "principiante", "perder_grasa", SEMANA_BASE, ["maquina"], .85, 1),
    ("Luis Ejemplo", 24, 68, 175, "principiante", "ganar_musculo", SEMANA_BASE, ["barra", "maquina"], .75, 2),
    ("Nora Ejemplo", 52, 71, 158, "principiante", "mantenimiento", ["martes", "sabado"], ["banda"], .7, 3),
    ("Iván Ejemplo", 31, 91, 182, "intermedio", "perder_grasa", SEMANA_BASE, ["polea", "maquina"], .6, 10),
    ("Sara Ejemplo", 27, 59, 163, "avanzado", "resistencia", ["lunes", "miercoles", "sabado"], ["kettlebell"], .8, 12),
    ("Tomás Ejemplo", 45, 88, 171, "principiante", "resistencia", SEMANA_BASE, ["maquina"], .5, 24),
    ("Eva Ejemplo", 22, 57, 165, "principiante", "ganar_musculo", SEMANA_BASE, ["mancuernas"], 0, 0),
)


def sembrar(ruta: Path) -> None:
    """Llena una base vacía con el gimnasio de ejemplo (siempre el mismo, con fechas de hoy)."""
    azar = random.Random(19)  # noqa: S311 - datos de ejemplo, no seguridad
    repo, hoy = Repositorio(ruta), date.today()
    ids = [_persona(repo, azar, hoy, *p) for p in PERSONAS]
    for socio_id, rol in zip(ids[:3], CUENTAS, strict=True):
        repo.crear_cuenta(socio_id, CUENTAS[rol])  # sin contraseña: nadie puede entrar con ellas
        repo.cambiar_rol(CUENTAS[rol], rol)
    _gimnasio(repo, ids, hoy)
    _socia(repo, ids[2], hoy)


def _persona(
    repo: Repositorio, azar: random.Random, hoy: date, nombre: str, edad: int, peso: float, altura: int,
    nivel: str, objetivo: str, dias: list[str], equipo: list[str], constancia: float, ausente: int,
) -> int:
    socio = repo.crear_socio(SocioIn.model_validate({
        "nombre": nombre, "edad": edad, "peso_kg": peso, "altura_cm": altura, "nivel": nivel, "objetivo": objetivo,
        "dias_disponibles": dias, "equipo": equipo,
    }))
    rutina = construir_rutina(socio, repo.listar_ejercicios())
    repo.reemplazar_rutina(socio.id, rutina)
    sesiones = {d.dia: d for d in rutina}
    catalogo = {e.id: e for e in repo.listar_ejercicios()}
    cambio = {"perder_grasa": -.06, "ganar_musculo": .04}.get(objetivo, 0)
    for atras in range(SEMANAS * 7, max(ausente, 1) - 1, -1):
        fecha = hoy - timedelta(days=atras)
        sesion = sesiones.get(Dia.de_fecha(fecha))
        if sesion is None or azar.random() > constancia:
            continue
        kilos = round(peso + cambio * (SEMANAS * 7 - atras) + azar.uniform(-.3, .3), 1)
        repo.guardar_progreso(socio.id, ProgresoIn(fecha=fecha, peso_kg=kilos, entrenamiento_completado=True))
        semana = SEMANAS - atras // 7
        series = [
            SerieIn(ejercicio_id=e.ejercicio_id, serie=n, repeticiones=e.repeticiones,
                    carga_kg=None if _sin_carga(catalogo[e.ejercicio_id]) else 10 + 2.5 * (semana // 2))
            for e in sesion.ejercicios for n in range(1, e.series + 1)
        ]
        repo.guardar_series(socio.id, fecha, series)
        Asistencias(repo.ruta).registrar(socio.id, datetime(fecha.year, fecha.month, fecha.day, 7 + atras % 11, 15), nombre)
    return socio.id


def _sin_carga(ejercicio) -> bool:  # type: ignore[no-untyped-def]
    return ejercicio.medida is Medida.SEGUNDOS or ejercicio.equipo.value in {"peso_corporal", "banda"}


def _gimnasio(repo: Repositorio, ids: list[int], hoy: date) -> None:
    gimnasio = Gimnasio(repo.ruta)
    for i, socio_id in enumerate(ids[2:-1]):  # la última persona aún no tiene membresía
        # Monto 0: la demostración no sugiere precios.
        gimnasio.registrar_pago(socio_id, PLAN, 0, 1, "Dueña de ejemplo", hoy - timedelta(days=5 * i))
    manana = datetime.combine(hoy + timedelta(days=1), datetime.min.time())
    for nombre, dias, hora, cupo in (("Ciclismo", 0, 18, 3), ("Yoga", 1, 7, 12), ("Funcional", 2, 19, 8), ("Ciclismo", 7, 18, 3)):
        gimnasio.crear_clase(nombre, manana + timedelta(days=dias, hours=hora), cupo)
    llena, yoga, *_ = (c["id"] for c in gimnasio.clases())
    for socio_id in ids[3:6]:
        gimnasio.reservar(llena, socio_id)
    gimnasio.entrar_en_espera(llena, ids[6])
    gimnasio.reservar(yoga, ids[2])
    gimnasio.reservar(yoga, ids[7])
    gimnasio.enviar_mensaje(ids[2], "Entrenador de ejemplo", "Buen ritmo esta semana. El jueves revisamos tu técnica de remo.")
    gimnasio.responder(ids[3], "Marta Ejemplo", "Hola, ¿el viernes puedo entrenar por la tarde?")
    for socio_id in ids[3:5]:
        Asistencias(repo.ruta).registrar(socio_id, datetime.now(), "Dueña de ejemplo")


def _socia(repo: Repositorio, socio_id: int, hoy: date) -> None:
    """Datos extra de la socia con la que se recorre la app."""
    dias = [DiaRutina.model_validate(d.model_dump(include={"dia": True, "ejercicios": {
        "__all__": {"ejercicio_id", "series", "repeticiones"}}})) for d in repo.obtener_rutina(socio_id)]
    repo.reemplazar_rutina(socio_id, dias[:2])
    repo.reemplazar_rutina(socio_id, dias)  # deja dos rutinas en el historial
    for atras in (56, 28, 0):
        repo.guardar_medidas(socio_id, MedidasIn(
            fecha=hoy - timedelta(days=atras), cintura_cm=76 + atras / 14, pecho_cm=92, brazo_cm=29 - atras / 56, muslo_cm=55,
        ))
    comidas = (("desayuno", "Avena con fruta", 350, 12), ("almuerzo", "Arroz, pollo y ensalada", 620, 42))
    for momento, texto, kcal, proteina in comidas:
        repo.agregar_comida(socio_id, ComidaIn.model_validate(
            {"fecha": hoy, "momento": momento, "descripcion": texto, "kcal": kcal, "proteina_g": proteina}))
    agua = AguaIn(fecha=hoy, ml=1000)
    repo.guardar_agua(socio_id, agua.fecha, agua.ml)
    metas, inicio = Metas(repo.ruta), hoy - timedelta(days=28)
    limite = hoy + timedelta(days=45)
    metas.crear(socio_id, MetaIn(tipo=TipoMeta.PESO, objetivo=64, limite=limite), 68.3, inicio)
    metas.crear(socio_id, MetaIn(tipo=TipoMeta.CONSTANCIA, objetivo=36, limite=limite), 0, inicio)


def necesita_sembrar(ruta: Path) -> bool:
    """Falta la base o es de otro día y ya no quedan clases futuras."""
    if not ruta.is_file():
        return True
    with transaccion(ruta) as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name = 'clases'").fetchone():
            return True
        proxima = c.execute("SELECT MIN(inicio) FROM clases").fetchone()[0]
    return proxima is None or proxima < datetime.now().isoformat(timespec="minutes")
