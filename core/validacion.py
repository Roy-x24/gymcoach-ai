"""Reglas de negocio que debe cumplir una rutina antes de guardarse (RF-13)."""

from __future__ import annotations

from collections.abc import Mapping

from core.errors import ReglaDeNegocioError
from core.models import DiaRutina, Ejercicio, Equipo, Nivel, Socio

MAX_DIAS_ENTRENO: Mapping[Nivel, int] = {
    Nivel.PRINCIPIANTE: 4,
    Nivel.INTERMEDIO: 5,
    Nivel.AVANZADO: 6,
}
MAX_SERIES: Mapping[Nivel, int] = {
    Nivel.PRINCIPIANTE: 4,
    Nivel.INTERMEDIO: 5,
    Nivel.AVANZADO: 6,
}
MAX_ERRORES_MOSTRADOS = 5


def _errores_de_dias(socio: Socio, dias: list[DiaRutina]) -> list[str]:
    """Reglas a nivel de semana: días únicos, disponibles y dentro del máximo."""
    errores: list[str] = []
    nombres = [d.dia for d in dias]
    if len(set(nombres)) != len(nombres):
        errores.append("hay días repetidos en la rutina")
    for dia in dict.fromkeys(nombres):
        if dia not in socio.dias_disponibles:
            errores.append(f"el día '{dia.value}' no está entre los días disponibles del socio")
    maximo = MAX_DIAS_ENTRENO[socio.nivel]
    if len(set(nombres)) > maximo:
        errores.append(f"un socio {socio.nivel.value} puede entrenar como máximo {maximo} días")
    return errores


def _errores_de_dia(socio: Socio, sesion: DiaRutina, catalogo: Mapping[int, Ejercicio]) -> list[str]:
    """Reglas de una sesión: ejercicios existentes, equipo, nivel y series."""
    errores: list[str] = []
    equipo_socio = set(socio.equipo) | {Equipo.PESO_CORPORAL}
    ids = [i.ejercicio_id for i in sesion.ejercicios]
    if len(set(ids)) != len(ids):
        errores.append(f"{sesion.dia.value}: hay ejercicios repetidos")
    for item in sesion.ejercicios:
        ejercicio = catalogo.get(item.ejercicio_id)
        if ejercicio is None:
            errores.append(f"el ejercicio {item.ejercicio_id} no existe en el catálogo")
            continue
        if ejercicio.equipo not in equipo_socio:
            errores.append(f"'{ejercicio.nombre}' requiere {ejercicio.equipo.value}, que el socio no tiene")
        if ejercicio.nivel.rango > socio.nivel.rango:
            errores.append(f"'{ejercicio.nombre}' es de nivel {ejercicio.nivel.value}, superior al del socio")
        if item.series > MAX_SERIES[socio.nivel]:
            errores.append(f"'{ejercicio.nombre}': máximo {MAX_SERIES[socio.nivel]} series para nivel {socio.nivel.value}")
    return errores


def validar_rutina(socio: Socio, dias: list[DiaRutina], catalogo: Mapping[int, Ejercicio]) -> None:
    """Lanza `ReglaDeNegocioError` si la rutina no es válida para el socio.

    Args:
        socio: Perfil del socio dueño de la rutina.
        dias: Sesiones propuestas.
        catalogo: Ejercicios disponibles indexados por id.
    """
    if not dias:
        raise ReglaDeNegocioError("la rutina debe tener al menos un día")
    errores = _errores_de_dias(socio, dias)
    for sesion in dias:
        errores.extend(_errores_de_dia(socio, sesion, catalogo))
    if errores:
        detalle = "; ".join(dict.fromkeys(errores[:MAX_ERRORES_MOSTRADOS]))
        raise ReglaDeNegocioError(f"Rutina no válida: {detalle}")
