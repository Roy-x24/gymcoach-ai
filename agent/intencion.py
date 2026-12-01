"""Filtro de herramientas por intención (mínimo privilegio por mensaje).

Las herramientas que **escriben** solo se ofrecen al LLM cuando el mensaje del socio
expresa esa intención; las de consulta se ofrecen siempre. Así un "hola" nunca puede
regenerar la rutina ni registrar progreso, aunque el modelo (p. ej. uno local pequeño)
elija mal la herramienta. Si aun así el LLM pide una escritura no autorizada, el agente
la rechaza al ejecutarla.

Es una heurística permisiva: ante la duda permite (la validación y el aislamiento entre
socios se siguen imponiendo en el servidor MCP).
"""

from __future__ import annotations

import re

from agent.guardrails import normalizar

_RUTINA = r"\brutinas?\b"
_GENERAR = [
    rf"\b(genera|generar|generame|crea|crear|creame|haz|hazme|arma|armame|disena|disename|prepara|preparame|planifica)\b.{{0,40}}{_RUTINA}",
    rf"\b(nueva|otra|regenera|regenerar)\b.{{0,20}}{_RUTINA}|{_RUTINA}.{{0,20}}\b(nueva|distinta|diferente)\b",
    rf"\b(quiero|necesito|dame|quisiera)\b.{{0,20}}\b(una|mi|la)?\s*{_RUTINA}",
]
_MODIFICAR = [
    rf"\b(cambia|cambiar|cambiame|modifica|modificar|ajusta|ajustar|actualiza|actualizar|reemplaza|sustituye|quita|quitar|agrega|agregar|anade|anadir)\w*\b.{{0,60}}\b(rutina|ejercicio\w*|dia\w*|series|repeticiones)\b",
]
_REGISTRAR = [
    r"\d",  # un peso o una fecha ("80", "hoy pesé 71.5 kg")
    r"\b(registra\w*|anota\w*|apunta\w*|guarda\w*)\b",
    r"\b(complete|termine|entrene|hice|pese|fui al gimnasio|falte|me salte)\b",
]
_AFIRMACION = r"^(si|claro|dale|ok|okay|vale|de acuerdo|hazlo|adelante|por favor|perfecto|listo)\b"

_COMPILAR = lambda patrones: [re.compile(p) for p in patrones]  # noqa: E731
_INTENCIONES: dict[str, list[re.Pattern[str]]] = {
    "generar_rutina": _COMPILAR(_GENERAR + _MODIFICAR),
    "guardar_rutina": _COMPILAR(_GENERAR + _MODIFICAR),
    "registrar_progreso": _COMPILAR(_REGISTRAR),
}
_SI = re.compile(_AFIRMACION)

HERRAMIENTAS_ESCRITURA = frozenset(_INTENCIONES)


def escrituras_permitidas(mensaje: str) -> frozenset[str]:
    """Herramientas de escritura que el mensaje autoriza en este turno.

    Una respuesta afirmativa corta ("sí", "dale") autoriza todas: suele confirmar una
    acción que el propio coach propuso en el turno anterior.
    """
    texto = normalizar(mensaje)
    if _SI.match(texto) and len(texto) <= 40:
        return HERRAMIENTAS_ESCRITURA
    return frozenset(n for n, patrones in _INTENCIONES.items() if any(p.search(texto) for p in patrones))
