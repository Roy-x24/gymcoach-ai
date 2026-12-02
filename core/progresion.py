"""Récords personales y sobrecarga progresiva a partir de las series registradas.

Reglas (deterministas y explicables, sin LLM):
- **Subir** la carga un incremento si en la última sesión se completaron todas las series
  con las repeticiones objetivo.
- **Mantener** si faltaron repeticiones.
- **Bajar** ~10 % (descarga) si faltaron repeticiones dos sesiones seguidas con la misma carga.
- Sin carga (peso corporal, banda) o por tiempo, la progresión es en repeticiones o segundos.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from core.models import Ejercicio, Equipo, GrupoMuscular, Medida, SerieRegistrada

INCREMENTO_KG: dict[Equipo, float] = {
    Equipo.BARRA: 2.5,
    Equipo.MAQUINA: 2.5,
    Equipo.POLEA: 2.5,
    Equipo.MANCUERNAS: 2.0,
    Equipo.KETTLEBELL: 4.0,
}
INCREMENTO_REPETICIONES = 2
INCREMENTO_SEGUNDOS = 5
FACTOR_DESCARGA = 0.9
REPS_MAX_E1RM = 15  # la fórmula de Epley pierde precisión con series muy largas
SESIONES_HISTORIAL = 12
REDONDEO_KG = 0.5


class Accion(StrEnum):
    """Qué hacer en la próxima sesión."""

    EMPEZAR = "empezar"
    SUBIR = "subir"
    MANTENER = "mantener"
    BAJAR = "bajar"
    DESCARGA = "descarga"


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Sesion(_Base):
    """Resumen de un ejercicio en una fecha."""

    fecha: date
    series: int
    carga_max: float | None
    repeticiones_max: int
    volumen_kg: float
    e1rm: float | None
    cumplio: bool | None


class Marca(_Base):
    """Un récord personal."""

    valor: float
    repeticiones: int | None = None
    fecha: date


class Records(_Base):
    """Récords de un ejercicio."""

    carga: Marca | None = None
    e1rm: Marca | None = None
    repeticiones: Marca | None = None


class Sugerencia(_Base):
    """Propuesta para la próxima sesión."""

    accion: Accion
    carga_kg: float | None
    repeticiones: int | None
    texto: str


class ProgresionEjercicio(_Base):
    """Historial, récords y sugerencia de un ejercicio."""

    ejercicio_id: int
    nombre: str
    grupo_muscular: GrupoMuscular
    equipo: Equipo
    medida: Medida
    objetivo_series: int | None
    objetivo_repeticiones: int | None
    sesiones: list[Sesion]
    records: Records
    sugerencia: Sugerencia


class RecordNuevo(_Base):
    """Récord batido en un entreno."""

    ejercicio_id: int
    nombre: str
    texto: str


def e1rm(carga: float, repeticiones: int) -> float:
    """1RM estimado con la fórmula de Epley."""
    return round(carga * (1 + min(repeticiones, REPS_MAX_E1RM) / 30), 1)


def _redondear(kg: float) -> float:
    """Redondea a múltiplos de 0,5 kg (los discos y mancuernas reales)."""
    return round(round(kg / REDONDEO_KG) * REDONDEO_KG, 1)


def _kg(valor: float) -> str:
    """Formato corto de kilos: 60 → '60', 62.5 → '62,5'."""
    return f"{valor:g}".replace(".", ",")


def _sesion(fecha: date, series: list[SerieRegistrada], objetivo: int | None) -> Sesion:
    """Resume las series de un ejercicio en una fecha."""
    cargas = [s.carga_kg for s in series if s.carga_kg]
    estimados = [e1rm(s.carga_kg, s.repeticiones) for s in series if s.carga_kg]
    return Sesion(
        fecha=fecha,
        series=len(series),
        carga_max=max(cargas) if cargas else None,
        repeticiones_max=max(s.repeticiones for s in series),
        volumen_kg=round(sum((s.carga_kg or 0) * s.repeticiones for s in series), 1),
        e1rm=max(estimados) if estimados else None,
        cumplio=None if objetivo is None else all(s.repeticiones >= objetivo for s in series),
    )


def _records(por_fecha: dict[date, list[SerieRegistrada]]) -> Records:
    """Mejor carga, mejor 1RM estimado y más repeticiones en una serie."""
    records = Records()
    for fecha in sorted(por_fecha):
        for s in por_fecha[fecha]:
            if s.carga_kg:
                actual = records.carga
                if actual is None or (s.carga_kg, s.repeticiones) > (actual.valor, actual.repeticiones or 0):
                    records.carga = Marca(valor=s.carga_kg, repeticiones=s.repeticiones, fecha=fecha)
                estimado = e1rm(s.carga_kg, s.repeticiones)
                if records.e1rm is None or estimado > records.e1rm.valor:
                    records.e1rm = Marca(valor=estimado, fecha=fecha)
            if records.repeticiones is None or s.repeticiones > records.repeticiones.valor:
                records.repeticiones = Marca(valor=s.repeticiones, repeticiones=s.repeticiones, fecha=fecha)
    return records


def sugerir(
    ejercicio: Ejercicio, sesiones: list[Sesion], objetivo: int | None, descarga: bool = False
) -> Sugerencia:
    """Aplica las reglas de sobrecarga progresiva a las sesiones (más antigua primero)."""
    por_tiempo = ejercicio.medida is Medida.SEGUNDOS
    unidad = "s" if por_tiempo else "repeticiones"
    if not sesiones:
        if por_tiempo:
            texto = f"Primera vez: aguanta {objetivo or 20} s con buena postura."
        elif ejercicio.equipo in INCREMENTO_KG:
            texto = (
                f"Primera vez: elige una carga con la que hagas {objetivo or 10} repeticiones "
                "con buena técnica y te sobren 2."
            )
        else:
            texto = f"Primera vez: haz {objetivo or 10} repeticiones con buena técnica."
        return Sugerencia(accion=Accion.EMPEZAR, carga_kg=None, repeticiones=objetivo, texto=texto)

    ultima = sesiones[-1]
    meta = objetivo or ultima.repeticiones_max
    if descarga:
        carga = _redondear(ultima.carga_max * FACTOR_DESCARGA) if ultima.carga_max and ejercicio.equipo in INCREMENTO_KG else None
        dato = f"usa {_kg(carga)} kg (−10 %)" if carga else "baja el esfuerzo (deja 3 repeticiones en reserva)"
        return Sugerencia(
            accion=Accion.DESCARGA, carga_kg=carga, repeticiones=meta,
            texto=f"Semana de descarga: {dato} y haz la mitad de las series.",
        )
    cumplio = ultima.cumplio if ultima.cumplio is not None else True
    incremento = INCREMENTO_KG.get(ejercicio.equipo)

    if ultima.carga_max and incremento:
        carga = ultima.carga_max
        if cumplio:
            nueva = _redondear(carga + incremento)
            return Sugerencia(
                accion=Accion.SUBIR, carga_kg=nueva, repeticiones=meta,
                texto=f"Completaste todo con {_kg(carga)} kg: sube a {_kg(nueva)} kg.",
            )
        previa = sesiones[-2] if len(sesiones) >= 2 else None
        if previa and previa.carga_max == carga and previa.cumplio is False:
            nueva = _redondear(carga * FACTOR_DESCARGA)
            return Sugerencia(
                accion=Accion.BAJAR, carga_kg=nueva, repeticiones=meta,
                texto=f"Dos sesiones sin completar con {_kg(carga)} kg: baja a {_kg(nueva)} kg y vuelve a subir.",
            )
        return Sugerencia(
            accion=Accion.MANTENER, carga_kg=carga, repeticiones=meta,
            texto=f"Mantén {_kg(carga)} kg hasta completar {meta} {unidad} en todas las series.",
        )

    if cumplio:
        paso = INCREMENTO_SEGUNDOS if por_tiempo else INCREMENTO_REPETICIONES
        nueva_meta = max(meta, ultima.repeticiones_max) + paso
        return Sugerencia(
            accion=Accion.SUBIR, carga_kg=None, repeticiones=nueva_meta,
            texto=f"¡Lo completaste! Intenta {nueva_meta} {unidad} por serie.",
        )
    return Sugerencia(
        accion=Accion.MANTENER, carga_kg=None, repeticiones=meta,
        texto=f"Sigue con {meta} {unidad} hasta completarlas en todas las series.",
    )


def calcular_progresion(
    series: list[SerieRegistrada],
    catalogo: dict[int, Ejercicio],
    objetivos: dict[int, tuple[int, int]],
    descarga: bool = False,
) -> list[ProgresionEjercicio]:
    """Progresión de cada ejercicio con series registradas o presente en la rutina.

    Args:
        series: Series del socio (cualquier orden).
        catalogo: Ejercicios por id.
        objetivos: `(series, repeticiones)` objetivo de la rutina actual, por ejercicio.
        descarga: Si hay una semana de descarga en curso (cargas −10 %).

    Returns:
        Ejercicios ordenados del entrenado más recientemente al menos; después, los de la
        rutina aún sin registrar.
    """
    agrupado: dict[int, dict[date, list[SerieRegistrada]]] = defaultdict(lambda: defaultdict(list))
    for s in series:
        agrupado[s.ejercicio_id][s.fecha].append(s)

    resultado: list[ProgresionEjercicio] = []
    for ejercicio_id in [*agrupado, *(e for e in objetivos if e not in agrupado)]:
        ejercicio = catalogo.get(ejercicio_id)
        if ejercicio is None:
            continue
        objetivo_series, objetivo_reps = objetivos.get(ejercicio_id, (None, None))
        por_fecha = agrupado.get(ejercicio_id, {})
        sesiones = [_sesion(f, por_fecha[f], objetivo_reps) for f in sorted(por_fecha)]
        resultado.append(
            ProgresionEjercicio(
                ejercicio_id=ejercicio_id,
                nombre=ejercicio.nombre,
                grupo_muscular=ejercicio.grupo_muscular,
                equipo=ejercicio.equipo,
                medida=ejercicio.medida,
                objetivo_series=objetivo_series,
                objetivo_repeticiones=objetivo_reps,
                sesiones=sesiones[-SESIONES_HISTORIAL:],
                records=_records(por_fecha),
                sugerencia=sugerir(ejercicio, sesiones, objetivo_reps, descarga),
            )
        )
    resultado.sort(key=lambda p: p.sesiones[-1].fecha if p.sesiones else date.min, reverse=True)
    return resultado


def records_nuevos(
    antes: dict[int, Records], despues: list[ProgresionEjercicio]
) -> list[RecordNuevo]:
    """Récords batidos respecto a `antes` (la primera sesión de un ejercicio no cuenta)."""
    nuevos: list[RecordNuevo] = []
    for p in despues:
        previo = antes.get(p.ejercicio_id)
        if previo is None or previo.repeticiones is None:
            continue
        r = p.records
        if r.carga and previo.carga and r.carga.valor > previo.carga.valor:
            texto = f"{p.nombre}: {_kg(r.carga.valor)} kg × {r.carga.repeticiones}"
        elif r.e1rm and previo.e1rm and r.e1rm.valor > previo.e1rm.valor:
            texto = f"{p.nombre}: 1RM estimado {_kg(r.e1rm.valor)} kg"
        elif r.carga is None and r.repeticiones and r.repeticiones.valor > previo.repeticiones.valor:
            unidad = "s" if p.medida is Medida.SEGUNDOS else "repeticiones"
            texto = f"{p.nombre}: {int(r.repeticiones.valor)} {unidad} en una serie"
        else:
            continue
        nuevos.append(RecordNuevo(ejercicio_id=p.ejercicio_id, nombre=p.nombre, texto=texto))
    return nuevos
