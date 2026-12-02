"""Métricas del panel de entrenador: adherencia, estado de cada socio y totales del gimnasio."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from core.models import Dia, Socio
from core.repositorio import Repositorio
from core.resumen import racha_actual

VENTANA_DIAS = 28
SEMANAS_GRAFICO = 8
DIAS_ACTIVO = 7
DIAS_EN_RIESGO = 14


class EstadoSocio(StrEnum):
    """Qué tan activo está un socio."""

    ACTIVO = "activo"
    EN_RIESGO = "en_riesgo"
    INACTIVO = "inactivo"
    NUEVO = "nuevo"  # aún no registró ningún entreno


class FilaSocio(BaseModel):
    """Resumen de un socio para la tabla del panel."""

    model_config = ConfigDict(extra="forbid")

    id: int
    nombre: str
    nivel: str
    objetivo: str
    dias_rutina: int
    ultimo_entreno: date | None
    dias_sin_entrenar: int | None
    entrenos_7d: int
    entrenos_28d: int
    adherencia_pct: int | None
    racha: int
    estado: EstadoSocio
    telegram: bool
    peso_kg: float
    variacion_peso_kg: float | None


class ResumenGimnasio(BaseModel):
    """Totales del gimnasio."""

    model_config = ConfigDict(extra="forbid")

    total: int
    activos: int
    en_riesgo: int
    inactivos: int
    nuevos: int
    con_telegram: int
    adherencia_media: int | None
    entrenos_por_dia: dict[str, int]
    entrenos_por_semana: list[dict[str, object]]
    por_objetivo: dict[str, int]
    por_nivel: dict[str, int]


def _estado(dias_sin_entrenar: int | None) -> EstadoSocio:
    if dias_sin_entrenar is None:
        return EstadoSocio.NUEVO
    if dias_sin_entrenar <= DIAS_ACTIVO:
        return EstadoSocio.ACTIVO
    if dias_sin_entrenar <= DIAS_EN_RIESGO:
        return EstadoSocio.EN_RIESGO
    return EstadoSocio.INACTIVO


def fila_de(repo: Repositorio, socio: Socio, hoy: date) -> FilaSocio:
    """Calcula la fila de un socio."""
    registros = repo.listar_progreso(socio.id, hoy - timedelta(days=VENTANA_DIAS + 365), hoy, 500)
    completados = sorted({r.fecha for r in registros if r.entrenamiento_completado})
    dias_rutina = {d.dia for d in repo.obtener_rutina(socio.id)}
    ultimo = completados[-1] if completados else None
    sin_entrenar = (hoy - ultimo).days if ultimo else None
    ventana = hoy - timedelta(days=VENTANA_DIAS - 1)
    en_ventana = [f for f in completados if f >= ventana]
    planificados = (VENTANA_DIAS // 7) * len(dias_rutina)
    recientes = [r for r in registros if r.fecha >= ventana]
    variacion = round(recientes[0].peso_kg - recientes[-1].peso_kg, 1) if len(recientes) >= 2 else None
    return FilaSocio(
        id=socio.id,
        nombre=socio.nombre,
        nivel=socio.nivel.value,
        objetivo=socio.objetivo.value,
        dias_rutina=len(dias_rutina),
        ultimo_entreno=ultimo,
        dias_sin_entrenar=sin_entrenar,
        entrenos_7d=sum(f > hoy - timedelta(days=7) for f in completados),
        entrenos_28d=len(en_ventana),
        adherencia_pct=min(100, round(100 * len(en_ventana) / planificados)) if planificados else None,
        racha=racha_actual(set(completados), dias_rutina, hoy),
        estado=_estado(sin_entrenar),
        telegram=bool(socio.telegram_chat_id),
        peso_kg=registros[0].peso_kg if registros else socio.peso_kg,
        variacion_peso_kg=variacion,
    )


def filas(repo: Repositorio, hoy: date) -> list[FilaSocio]:
    """Filas de todos los socios, primero los que más atención necesitan."""
    orden = {EstadoSocio.INACTIVO: 0, EstadoSocio.EN_RIESGO: 1, EstadoSocio.NUEVO: 2, EstadoSocio.ACTIVO: 3}
    todas = [fila_de(repo, s, hoy) for s in repo.listar_socios()]
    return sorted(todas, key=lambda f: (orden[f.estado], -(f.dias_sin_entrenar or 0), f.id))


def resumen(repo: Repositorio, hoy: date) -> ResumenGimnasio:
    """Totales del gimnasio y los entrenos por día de la semana y por semana."""
    lista = filas(repo, hoy)
    por_estado = Counter(f.estado for f in lista)
    adherencias = [f.adherencia_pct for f in lista if f.adherencia_pct is not None]
    por_dia: Counter[str] = Counter({d.value: 0 for d in Dia})
    inicio_semanas = hoy - timedelta(days=hoy.weekday()) - timedelta(weeks=SEMANAS_GRAFICO - 1)
    por_semana: Counter[date] = Counter({inicio_semanas + timedelta(weeks=i): 0 for i in range(SEMANAS_GRAFICO)})
    for socio in repo.listar_socios():
        for r in repo.listar_progreso(socio.id, inicio_semanas, hoy, 400):
            if not r.entrenamiento_completado:
                continue
            por_dia[Dia.de_fecha(r.fecha).value] += 1
            por_semana[r.fecha - timedelta(days=r.fecha.weekday())] += 1
    return ResumenGimnasio(
        total=len(lista),
        activos=por_estado[EstadoSocio.ACTIVO],
        en_riesgo=por_estado[EstadoSocio.EN_RIESGO],
        inactivos=por_estado[EstadoSocio.INACTIVO],
        nuevos=por_estado[EstadoSocio.NUEVO],
        con_telegram=sum(f.telegram for f in lista),
        adherencia_media=round(sum(adherencias) / len(adherencias)) if adherencias else None,
        entrenos_por_dia=dict(por_dia),
        entrenos_por_semana=[{"semana": s.isoformat(), "entrenos": n} for s, n in sorted(por_semana.items())],
        por_objetivo=dict(Counter(f.objetivo for f in lista)),
        por_nivel=dict(Counter(f.nivel for f in lista)),
    )
