"""Semana de descarga: reducir el volumen cada cierto tiempo para recuperar.

Se recomienda tras 5 semanas seguidas entrenando (al menos 2 entrenos por semana, o los
que permita su rutina) y no antes de 4 semanas desde la última descarga. Durante la
semana de descarga se sugieren cargas ~10 % menores y la mitad de las series.
"""

from __future__ import annotations

from datetime import date, timedelta

from pydantic import BaseModel, ConfigDict

SEMANAS_PARA_DESCARGA = 5
DIAS_DESCARGA = 7
DIAS_ENTRE_DESCARGAS = 28
ENTRENOS_MIN_SEMANA = 2
MAX_SEMANAS_REVISADAS = 26


class EstadoDescarga(BaseModel):
    """Situación de descarga del socio."""

    model_config = ConfigDict(extra="forbid")

    activa: bool
    hasta: date | None
    semanas_seguidas: int
    recomendada: bool


def _lunes(fecha: date) -> date:
    return fecha - timedelta(days=fecha.weekday())


def semanas_seguidas(
    completados: set[date], hoy: date, dias_rutina: int, ultima_descarga: date | None = None
) -> int:
    """Semanas (lunes–domingo) seguidas con entrenos suficientes, hasta hoy.

    La semana en curso cuenta si ya llegó al mínimo; si no, se empieza en la anterior.
    Las semanas que se solapan con una descarga reciente cortan la cuenta.
    """
    minimo = max(1, min(ENTRENOS_MIN_SEMANA, dias_rutina or ENTRENOS_MIN_SEMANA))
    corte = _lunes(ultima_descarga + timedelta(days=DIAS_DESCARGA)) if ultima_descarga else None

    def entrenos(lunes: date) -> int:
        return sum((lunes + timedelta(days=i)) in completados for i in range(7))

    lunes = _lunes(hoy)
    if entrenos(lunes) < minimo:
        lunes -= timedelta(days=7)
    total = 0
    for _ in range(MAX_SEMANAS_REVISADAS):
        if (corte is not None and lunes < corte) or entrenos(lunes) < minimo:
            break
        total += 1
        lunes -= timedelta(days=7)
    return total


def estado(
    completados: set[date], hoy: date, dias_rutina: int, ultima_descarga: date | None
) -> EstadoDescarga:
    """Calcula si hay descarga activa y si conviene hacer una."""
    hasta = None
    activa = False
    if ultima_descarga is not None:
        fin = ultima_descarga + timedelta(days=DIAS_DESCARGA)
        activa = ultima_descarga <= hoy < fin
        hasta = fin - timedelta(days=1) if activa else None
    semanas = semanas_seguidas(completados, hoy, dias_rutina, ultima_descarga)
    reciente = ultima_descarga is not None and (hoy - ultima_descarga).days < DIAS_ENTRE_DESCARGAS
    return EstadoDescarga(
        activa=activa,
        hasta=hasta,
        semanas_seguidas=semanas,
        recomendada=not activa and not reciente and semanas >= SEMANAS_PARA_DESCARGA,
    )
