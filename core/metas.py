"""Metas del socio: peso, carga en un ejercicio o constancia, siempre con fecha límite."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from core.db import transaccion
from core.errors import NoEncontradoError, ReglaDeNegocioError
from core.models import Socio

METAS_ACTIVAS_MAX = 5
PLAZO_MAX_DIAS = 730
IMC_MINIMO = 18.5
MAYORIA_DE_EDAD = 18
CAMBIO_SEMANAL_MAX = 0.01  # 1 % del peso por semana
SUGERIR_PROFESIONAL = "Para un objetivo así, consulta a un nutricionista o médico."


class TipoMeta(StrEnum):
    """Qué se mide."""

    PESO = "peso"
    CARGA = "carga"
    CONSTANCIA = "constancia"


class MetaIn(BaseModel):
    """Meta nueva. `objetivo` son kg (peso, carga) o entrenos (constancia)."""

    model_config = ConfigDict(extra="forbid")

    tipo: TipoMeta
    objetivo: float = Field(gt=0, le=500, allow_inf_nan=False)
    limite: date
    ejercicio_id: int | None = Field(default=None, ge=1)


class Meta(BaseModel):
    """Meta guardada."""

    id: int
    tipo: TipoMeta
    ejercicio_id: int | None
    inicial: float
    objetivo: float
    creada: date
    limite: date


class Avance(BaseModel):
    """Estado calculado de una meta."""

    actual: float
    porcentaje: int
    estado: str  # activa | cumplida | vencida
    dias_restantes: int


def validar(datos: MetaIn, socio: Socio, inicial: float, hoy: date) -> None:
    """Reglas de una meta. No permite objetivos de peso que necesiten supervisión profesional."""
    if not hoy < datos.limite <= hoy + timedelta(days=PLAZO_MAX_DIAS):
        raise ReglaDeNegocioError("La fecha límite debe ser posterior a hoy y como mucho dentro de dos años.")
    if (datos.tipo is TipoMeta.CARGA) != (datos.ejercicio_id is not None):
        raise ReglaDeNegocioError("Elige un ejercicio solo para las metas de carga.")
    dias = (datos.limite - hoy).days
    if datos.tipo is TipoMeta.CONSTANCIA:
        if datos.objetivo != int(datos.objetivo) or datos.objetivo > dias + 1:
            raise ReglaDeNegocioError("Pon un número entero de entrenos que quepa en ese plazo.")
    elif datos.tipo is TipoMeta.CARGA:
        if datos.objetivo <= inicial:
            raise ReglaDeNegocioError(f"Ya levantaste {inicial:g} kg en ese ejercicio: elige una carga mayor.")
    else:
        _validar_peso(datos.objetivo, socio, inicial, dias)


def _validar_peso(objetivo: float, socio: Socio, inicial: float, dias: int) -> None:
    if not 30 <= objetivo <= 300 or abs(objetivo - inicial) < 0.1:
        raise ReglaDeNegocioError("El peso objetivo debe ser distinto del actual y estar entre 30 y 300 kg.")
    if objetivo < inicial and socio.edad < MAYORIA_DE_EDAD:
        raise ReglaDeNegocioError(f"No proponemos bajar de peso a menores de edad. {SUGERIR_PROFESIONAL}")
    if objetivo < inicial and objetivo / (socio.altura_cm / 100) ** 2 < IMC_MINIMO:
        raise ReglaDeNegocioError(f"Ese peso queda por debajo del rango saludable para tu altura. {SUGERIR_PROFESIONAL}")
    if abs(objetivo - inicial) > inicial * CAMBIO_SEMANAL_MAX * dias / 7:
        raise ReglaDeNegocioError(f"Es un cambio muy rápido: date más tiempo. {SUGERIR_PROFESIONAL}")


def avance(meta: Meta, medidas: Iterable[tuple[date, float]], hoy: date) -> Avance:
    """Calcula el avance con `medidas` (fecha, valor) desde que se creó la meta, en orden."""
    en_plazo = [v for f, v in medidas if meta.creada <= f <= meta.limite]
    actual = en_plazo[-1] if en_plazo else meta.inicial
    baja = meta.objetivo < meta.inicial
    mejor = (min if baja else max)(en_plazo, default=meta.inicial)
    cumplida = mejor <= meta.objetivo if baja else mejor >= meta.objetivo
    if meta.tipo is not TipoMeta.PESO:
        actual = max(mejor, meta.inicial)
    fraccion = (actual - meta.inicial) / (meta.objetivo - meta.inicial)
    estado = "cumplida" if cumplida else "vencida" if hoy > meta.limite else "activa"
    porcentaje = 100 if cumplida else max(0, min(99, int(fraccion * 100)))
    return Avance(
        actual=round(actual, 2), porcentaje=porcentaje, estado=estado, dias_restantes=max(0, (meta.limite - hoy).days)
    )


class Metas:
    """Acceso a la tabla `metas`, siempre por socio."""

    def __init__(self, ruta: Path | str) -> None:
        self._ruta = ruta

    def listar(self, socio_id: int) -> list[Meta]:
        """Metas del socio, primero las que vencen antes."""
        with transaccion(self._ruta) as c:
            filas = c.execute(
                "SELECT id, tipo, ejercicio_id, inicial, objetivo, creada, limite FROM metas "
                "WHERE socio_id = ? ORDER BY limite, id", (socio_id,),
            ).fetchall()
        return [Meta(**dict(f)) for f in filas]

    def crear(self, socio_id: int, datos: MetaIn, inicial: float, hoy: date) -> None:
        """Guarda una meta ya validada."""
        with transaccion(self._ruta) as c:
            c.execute(
                "INSERT INTO metas (socio_id, tipo, ejercicio_id, inicial, objetivo, creada, limite) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (socio_id, datos.tipo.value, datos.ejercicio_id, inicial, datos.objetivo,
                 hoy.isoformat(), datos.limite.isoformat()),
            )

    def borrar(self, socio_id: int, meta_id: int) -> None:
        """Borra una meta propia."""
        with transaccion(self._ruta) as c:
            if not c.execute("DELETE FROM metas WHERE id = ? AND socio_id = ?", (meta_id, socio_id)).rowcount:
                raise NoEncontradoError("No existe esa meta.")
