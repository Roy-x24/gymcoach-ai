"""Política de herramientas: listas blancas y reglas de argumentos."""

from __future__ import annotations

from typing import Any

from core.errors import AccesoDenegadoError

# Herramientas MCP que el LLM puede invocar. `crear_socio` queda fuera a propósito.
HERRAMIENTAS_LLM = frozenset(
    {
        "obtener_socio",
        "listar_ejercicios",
        "guardar_rutina",
        "obtener_rutina",
        "registrar_progreso",
        "consultar_progreso",
        "consultar_cargas",
    }
)
# Herramientas MCP que usa el CLI durante el alta / inicio de sesión (nunca el LLM).
HERRAMIENTAS_ONBOARDING = frozenset({"crear_socio", "obtener_socio"})
# Herramientas implementadas en el agente (no MCP).
HERRAMIENTAS_LOCALES = frozenset({"generar_rutina"})

CAMPO_SOCIO = "socio_id"
MAX_PASOS = 6
MAX_ENTRADA = 1000
MAX_HISTORIAL = 40


def forzar_socio(argumentos: dict[str, Any], socio_id: int, acepta_socio: bool) -> dict[str, Any]:
    """Devuelve los argumentos con `socio_id` fijado al de la sesión.

    Si el modelo envió otro `socio_id`, se deniega (no se corrige en silencio).

    Raises:
        AccesoDenegadoError: si el `socio_id` recibido no es el de la sesión.
    """
    if CAMPO_SOCIO in argumentos and argumentos[CAMPO_SOCIO] != socio_id:
        raise AccesoDenegadoError("Solo puedes acceder a tus propios datos.")
    return {**argumentos, CAMPO_SOCIO: socio_id} if acepta_socio else dict(argumentos)
