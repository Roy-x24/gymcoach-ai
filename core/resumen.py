"""Racha de entrenos y resumen semanal (lo envían n8n y el bot de Telegram)."""

from __future__ import annotations

from datetime import date, timedelta

from pydantic import BaseModel, ConfigDict

from core.models import Dia, Socio
from core.progresion import calcular_progresion, records_nuevos
from core.repositorio import Repositorio

DIAS_SEMANA = 7
HISTORIAL_RACHA = 400


def racha_actual(completados: set[date], dias_rutina: set[Dia], hoy: date) -> int:
    """Días de entreno consecutivos cumplidos.

    Los días de descanso no rompen la racha; un día de rutina sin entrenar sí. Hoy, si
    aún no entrenaste, no cuenta como fallo (misma regla que la web).
    """
    racha = 0
    fecha = hoy if hoy in completados else hoy - timedelta(days=1)
    for _ in range(HISTORIAL_RACHA):
        if fecha in completados:
            racha += 1
        elif Dia.de_fecha(fecha) in dias_rutina:
            break
        fecha -= timedelta(days=1)
    return racha


class ResumenSemanal(BaseModel):
    """Resumen de los últimos 7 días de un socio."""

    model_config = ConfigDict(extra="forbid")

    socio_id: int
    nombre: str
    telegram_chat_id: str | None
    desde: date
    hasta: date
    entrenos: int
    planificados: int
    racha: int
    variacion_peso_kg: float | None
    records: list[str]
    mensaje: str


def _dias_rutina(repo: Repositorio, socio_id: int) -> set[Dia]:
    return {d.dia for d in repo.obtener_rutina(socio_id)}


def racha_de(repo: Repositorio, socio: Socio, hoy: date) -> int:
    """Racha actual del socio."""
    registros = repo.listar_progreso(socio.id, hoy - timedelta(days=HISTORIAL_RACHA), hoy, HISTORIAL_RACHA)
    completados = {r.fecha for r in registros if r.entrenamiento_completado}
    return racha_actual(completados, _dias_rutina(repo, socio.id), hoy)


def _records_semana(repo: Repositorio, socio_id: int, desde: date) -> list[str]:
    """Récords batidos entre `desde` y hoy (comparando con lo registrado antes)."""
    catalogo = {e.id: e for e in repo.listar_ejercicios()}
    series = repo.listar_series(socio_id)
    previas = [s for s in series if s.fecha < desde]
    antes = {p.ejercicio_id: p.records for p in calcular_progresion(previas, catalogo, {})}
    return [r.texto for r in records_nuevos(antes, calcular_progresion(series, catalogo, {}))]


def _kg(valor: float) -> str:
    signo = "+" if valor > 0 else ("−" if valor < 0 else "")
    return f"{signo}{abs(valor):g} kg".replace(".", ",")


def _cierre(entrenos: int, planificados: int) -> str:
    if planificados and entrenos >= planificados:
        return "¡Semana perfecta! Sigue así. 🏆"
    if entrenos == 0:
        return "Esta semana no hubo entrenos. Mañana es un buen día para volver. 💪"
    return "Buen trabajo. La próxima semana, a por todos los días. 💪"


def componer_resumen(r: ResumenSemanal) -> str:
    """Texto plano (sin marcado) del resumen."""
    lineas = [
        f"📊 Tu semana, {r.nombre}",
        "",
        f"✅ Entrenos: {r.entrenos} de {r.planificados} planificados",
        f"🔥 Racha: {r.racha} {'día' if r.racha == 1 else 'días'}",
    ]
    if r.variacion_peso_kg is not None:
        lineas.append(f"⚖️ Peso: {_kg(r.variacion_peso_kg)} esta semana")
    if r.records:
        lineas.append("🏆 Récords: " + "; ".join(r.records))
    lineas += ["", _cierre(r.entrenos, r.planificados)]
    return "\n".join(lineas)


def resumen_semanal(repo: Repositorio, socio: Socio, hoy: date) -> ResumenSemanal:
    """Resumen de los 7 días que terminan en `hoy` (incluido)."""
    desde = hoy - timedelta(days=DIAS_SEMANA - 1)
    registros = repo.listar_progreso(socio.id, desde, hoy, DIAS_SEMANA)
    dias_rutina = _dias_rutina(repo, socio.id)
    planificados = sum(
        Dia.de_fecha(desde + timedelta(days=i)) in dias_rutina for i in range(DIAS_SEMANA)
    )
    variacion = None
    if len(registros) >= 2:
        variacion = round(registros[0].peso_kg - registros[-1].peso_kg, 1)
    resumen = ResumenSemanal(
        socio_id=socio.id,
        nombre=socio.nombre,
        telegram_chat_id=socio.telegram_chat_id,
        desde=desde,
        hasta=hoy,
        entrenos=sum(r.entrenamiento_completado for r in registros),
        planificados=planificados,
        racha=racha_de(repo, socio, hoy),
        variacion_peso_kg=variacion,
        records=_records_semana(repo, socio.id, desde),
        mensaje="",
    )
    resumen.mensaje = componer_resumen(resumen)
    return resumen


def resumenes_semanales(repo: Repositorio, hoy: date) -> list[ResumenSemanal]:
    """Resúmenes de todos los socios con Telegram vinculado."""
    return [resumen_semanal(repo, s, hoy) for s in repo.socios_con_telegram()]
