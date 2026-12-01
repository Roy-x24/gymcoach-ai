"""Herramientas implementadas dentro del agente (no pasan por MCP)."""

from __future__ import annotations

from typing import Any, Protocol

from agent.llm.base import ToolSpec
from core.errors import GymCoachError
from core.models import Ejercicio, Socio
from core.planner import construir_rutina

SPEC_GENERAR_RUTINA = ToolSpec(
    name="generar_rutina",
    description=(
        "Genera la rutina semanal del socio según su nivel, objetivo, días disponibles y "
        "equipo, la guarda y la devuelve. No requiere argumentos."
    ),
    parameters={"type": "object", "properties": {}},
)


class Invocador(Protocol):
    """Lo que necesitan las tools locales de la puerta MCP."""

    async def invocar(self, nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        """Ejecuta una tool MCP y devuelve su JSON."""
        ...


async def generar_rutina(mcp: Invocador) -> dict[str, Any]:
    """Construye la rutina con el planner y la guarda vía `guardar_rutina` (que valida de nuevo)."""
    perfil = await mcp.invocar("obtener_socio", {})
    catalogo = await mcp.invocar("listar_ejercicios", {})
    socio = Socio(**perfil)
    ejercicios = [Ejercicio(**e) for e in catalogo["ejercicios"]]
    dias = construir_rutina(socio, ejercicios)
    return await mcp.invocar("guardar_rutina", {"dias": [d.model_dump(mode="json") for d in dias]})


class HerramientasLocales:
    """Registro de tools locales."""

    def __init__(self, mcp: Invocador) -> None:
        """Crea el registro sobre una puerta MCP."""
        self._mcp = mcp

    def herramientas(self) -> list[ToolSpec]:
        """Especificaciones ofrecidas al LLM."""
        return [SPEC_GENERAR_RUTINA]

    async def ejecutar(self, nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        """Ejecuta una tool local por nombre."""
        if nombre == SPEC_GENERAR_RUTINA.name:
            return await generar_rutina(self._mcp)
        raise GymCoachError("Herramienta no permitida.")
