"""Ejercicios equivalentes (cambiar un ejercicio porque el equipo está ocupado, etc.)."""

from __future__ import annotations

from collections.abc import Iterable

from core.models import Ejercicio, Equipo, Socio

MAX_ALTERNATIVAS = 8


def alternativas(
    socio: Socio, ejercicio: Ejercicio, catalogo: Iterable[Ejercicio], en_el_dia: set[int]
) -> list[Ejercicio]:
    """Ejercicios del mismo grupo muscular que el socio puede hacer en su lugar.

    Respeta lo mismo que valida la rutina: equipo del socio y nivel no superior al suyo.
    Excluye el propio ejercicio y los que ya están ese día. Primero los más parecidos
    (misma medida, mismo equipo y nivel cercano).
    """
    equipo = set(socio.equipo) | {Equipo.PESO_CORPORAL}
    posibles = [
        e for e in catalogo
        if e.grupo_muscular is ejercicio.grupo_muscular
        and e.equipo in equipo
        and e.nivel.rango <= socio.nivel.rango
        and e.id != ejercicio.id
        and e.id not in en_el_dia
    ]
    posibles.sort(key=lambda e: (
        e.medida is not ejercicio.medida,
        e.equipo is not ejercicio.equipo,
        abs(e.nivel.rango - ejercicio.nivel.rango),
        e.id,
    ))
    return posibles[:MAX_ALTERNATIVAS]
