"""Generador determinista de rutinas semanales.

La rutina depende del nivel, objetivo, días disponibles y equipo del socio
(RF-08 … RF-12). No usa el LLM: el LLM solo explica el resultado.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence

from core.errors import ReglaDeNegocioError
from core.models import (
    REPETICIONES_MAX,
    Dia,
    DiaRutina,
    Ejercicio,
    Equipo,
    GrupoMuscular as G,
    ItemRutina,
    Medida,
    Nivel,
    Objetivo,
    Socio,
)
from core.validacion import MAX_DIAS_ENTRENO

# Grupos musculares trabajados en cada tipo de sesión, por orden de prioridad.
PLANTILLAS: Mapping[str, tuple[G, ...]] = {
    "cuerpo_completo": (G.PIERNAS, G.PECHO, G.ESPALDA, G.HOMBROS, G.CORE),
    "torso": (G.PECHO, G.ESPALDA, G.HOMBROS, G.BICEPS, G.TRICEPS),
    "pierna": (G.PIERNAS, G.GLUTEOS, G.PIERNAS, G.CORE),
    "empuje": (G.PECHO, G.HOMBROS, G.TRICEPS, G.CORE),
    "traccion": (G.ESPALDA, G.BICEPS, G.ESPALDA, G.CORE),
}

SERIES_POR_NIVEL: Mapping[Nivel, int] = {
    Nivel.PRINCIPIANTE: 2,
    Nivel.INTERMEDIO: 3,
    Nivel.AVANZADO: 4,
}
REPETICIONES_POR_OBJETIVO: Mapping[Objetivo, int] = {
    Objetivo.PERDER_GRASA: 15,
    Objetivo.GANAR_MUSCULO: 10,
    Objetivo.RESISTENCIA: 20,
    Objetivo.MANTENIMIENTO: 12,
}
SEGUNDOS_POR_NIVEL: Mapping[Nivel, int] = {
    Nivel.PRINCIPIANTE: 30,
    Nivel.INTERMEDIO: 45,
    Nivel.AVANZADO: 60,
}
OBJETIVOS_CON_CARDIO = frozenset({Objetivo.PERDER_GRASA, Objetivo.RESISTENCIA})


def tipos_de_sesion(num_dias: int, nivel: Nivel) -> list[str]:
    """Devuelve el tipo de sesión de cada día de entrenamiento (RF-12)."""
    if num_dias <= 2:
        return ["cuerpo_completo"] * num_dias
    if num_dias == 3:
        if nivel is Nivel.PRINCIPIANTE:
            return ["cuerpo_completo"] * 3
        return ["empuje", "traccion", "pierna"]
    if num_dias == 4:
        return ["torso", "pierna", "torso", "pierna"]
    if num_dias == 5:
        return ["empuje", "traccion", "pierna", "torso", "pierna"]
    return ["empuje", "traccion", "pierna"] * 2


def elegir_dias(disponibles: Sequence[Dia], nivel: Nivel) -> list[Dia]:
    """Selecciona los días de entrenamiento, espaciados, respetando el máximo por nivel."""
    maximo = MAX_DIAS_ENTRENO[nivel]
    if len(disponibles) <= maximo:
        return list(disponibles)
    ultimo = len(disponibles) - 1
    indices = [round(i * ultimo / (maximo - 1)) for i in range(maximo)]
    return [disponibles[i] for i in indices]


def _series_y_repeticiones(socio: Socio, ejercicio: Ejercicio) -> tuple[int, int]:
    """Calcula series y volumen (repeticiones o segundos) para un ejercicio."""
    series = SERIES_POR_NIVEL[socio.nivel]
    if ejercicio.medida is Medida.SEGUNDOS:
        return series, SEGUNDOS_POR_NIVEL[socio.nivel]
    return series, min(REPETICIONES_POR_OBJETIVO[socio.objetivo], REPETICIONES_MAX)


def volumen_para(socio: Socio, ejercicio: Ejercicio) -> tuple[int, int]:
    """Series y volumen que corresponden a un ejercicio para este socio."""
    return _series_y_repeticiones(socio, ejercicio)


def _elegir_ejercicio(
    grupo: G, candidatos: Sequence[Ejercicio], usos: Counter[int], en_el_dia: set[int]
) -> Ejercicio | None:
    """El ejercicio menos usado del grupo; a igualdad, el más exigente permitido."""
    posibles = [e for e in candidatos if e.grupo_muscular is grupo and e.id not in en_el_dia]
    if not posibles:
        return None
    return min(posibles, key=lambda e: (usos[e.id], -e.nivel.rango, e.id))


def _sesion(
    dia: Dia, tipo: str, socio: Socio, candidatos: Sequence[Ejercicio], usos: Counter[int]
) -> DiaRutina | None:
    """Construye la sesión de un día; `None` si no hay ejercicios posibles."""
    grupos = list(PLANTILLAS[tipo])
    if socio.objetivo in OBJETIVOS_CON_CARDIO:
        grupos.append(G.CARDIO)
    elegidos: list[Ejercicio] = []
    for grupo in grupos:
        ejercicio = _elegir_ejercicio(grupo, candidatos, usos, {e.id for e in elegidos})
        if ejercicio is not None:
            elegidos.append(ejercicio)
            usos[ejercicio.id] += 1
    if not elegidos:
        return None
    items = []
    for e in elegidos:
        series, volumen = _series_y_repeticiones(socio, e)
        items.append(ItemRutina(ejercicio_id=e.id, series=series, repeticiones=volumen))
    return DiaRutina(dia=dia, ejercicios=items)


def construir_rutina(socio: Socio, catalogo: Sequence[Ejercicio]) -> list[DiaRutina]:
    """Genera la rutina semanal del socio.

    Solo usa ejercicios con el equipo del socio y de nivel no superior al suyo.

    Raises:
        ReglaDeNegocioError: si no hay ejercicios compatibles con el perfil.
    """
    equipo = set(socio.equipo) | {Equipo.PESO_CORPORAL}
    candidatos = [e for e in catalogo if e.equipo in equipo and e.nivel.rango <= socio.nivel.rango]
    dias = elegir_dias(socio.dias_disponibles, socio.nivel)
    tipos = tipos_de_sesion(len(dias), socio.nivel)
    usos: Counter[int] = Counter()
    sesiones = [_sesion(d, t, socio, candidatos, usos) for d, t in zip(dias, tipos, strict=True)]
    rutina = [s for s in sesiones if s is not None]
    if not rutina:
        raise ReglaDeNegocioError("No hay ejercicios compatibles con el equipo y nivel del socio")
    return rutina
