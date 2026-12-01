"""Cliente MCP del agente: lista blanca de tools y `socio_id` forzado."""

from __future__ import annotations

import json
import logging
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from types import TracebackType
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agent.llm.base import ToolSpec
from agent.policy import CAMPO_SOCIO, forzar_socio
from core.config import RAIZ_PROYECTO
from core.errors import AccesoDenegadoError, GymCoachError

SEGURIDAD = logging.getLogger("gymcoach.seguridad")
MAX_NOMBRE_EN_LOG = 60


class McpGateway:
    """Sesión MCP por stdio con un servidor lanzado como subproceso.

    Args:
        db_path: Base de datos que usará el servidor.
        permitidas: Lista blanca de tools invocables a través de esta puerta.
        scope_socio_id: Si se indica, el servidor se lanza con scope y `socio_id`
            se inyecta/verifica en cada llamada.
    """

    def __init__(
        self, db_path: Path, permitidas: frozenset[str], scope_socio_id: int | None = None
    ) -> None:
        """Prepara la puerta; la conexión se abre con `async with`."""
        self._db_path = db_path
        self._permitidas = permitidas
        self._scope = scope_socio_id
        self._pila = AsyncExitStack()
        self._sesion: ClientSession | None = None
        self._esquemas: dict[str, dict[str, Any]] = {}
        self._descripciones: dict[str, str] = {}

    async def __aenter__(self) -> McpGateway:
        """Lanza el servidor MCP y descubre sus tools."""
        env = {"GYMCOACH_DB_PATH": str(self._db_path)}
        if self._scope is not None:
            env["GYMCOACH_SCOPE_SOCIO_ID"] = str(self._scope)
        parametros = StdioServerParameters(
            command=sys.executable, args=["-m", "mcp_server"], cwd=str(RAIZ_PROYECTO), env=env
        )
        try:
            leer, escribir = await self._pila.enter_async_context(stdio_client(parametros))
            self._sesion = await self._pila.enter_async_context(ClientSession(leer, escribir))
            await self._sesion.initialize()
            for tool in (await self._sesion.list_tools()).tools:
                self._esquemas[tool.name] = tool.inputSchema
                self._descripciones[tool.name] = tool.description or ""
        except BaseException:
            await self._pila.aclose()
            raise
        return self

    async def __aexit__(
        self, tipo: type[BaseException] | None, valor: BaseException | None, tb: TracebackType | None
    ) -> None:
        """Cierra la sesión y el subproceso."""
        await self._pila.aclose()

    def _acepta_socio(self, nombre: str) -> bool:
        """Indica si la tool tiene parámetro `socio_id`."""
        return CAMPO_SOCIO in self._esquemas.get(nombre, {}).get("properties", {})

    def herramientas(self) -> list[ToolSpec]:
        """Tools permitidas, con `socio_id` oculto al modelo si hay scope."""
        specs = []
        for nombre in sorted(self._permitidas & self._esquemas.keys()):
            esquema = json.loads(json.dumps(self._esquemas[nombre]))
            if self._scope is not None:
                esquema.get("properties", {}).pop(CAMPO_SOCIO, None)
                esquema["required"] = [r for r in esquema.get("required", []) if r != CAMPO_SOCIO]
            specs.append(ToolSpec(nombre, self._descripciones[nombre], esquema))
        return specs

    async def invocar(self, nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        """Ejecuta una tool y devuelve su resultado JSON.

        Raises:
            AccesoDenegadoError: tool fuera de la lista blanca o `socio_id` ajeno.
            GymCoachError: la tool devolvió un error (mensaje seguro).
        """
        if nombre not in self._permitidas or self._sesion is None:
            SEGURIDAD.warning("Tool no permitida solicitada: %.*r", MAX_NOMBRE_EN_LOG, nombre)
            raise AccesoDenegadoError("Herramienta no permitida.")
        if not isinstance(argumentos, dict):
            raise GymCoachError("Argumentos inválidos.")
        try:
            if self._scope is not None:
                argumentos = forzar_socio(argumentos, self._scope, self._acepta_socio(nombre))
        except AccesoDenegadoError:
            SEGURIDAD.warning("Intento de acceder a otro socio mediante %s", nombre)
            raise
        resultado = await self._sesion.call_tool(nombre, argumentos)
        texto = "".join(getattr(b, "text", "") for b in resultado.content)
        if resultado.isError:
            raise GymCoachError(texto.removeprefix(f"Error executing tool {nombre}: ").strip())
        try:
            return json.loads(texto)
        except ValueError:
            raise GymCoachError("Respuesta inesperada del servidor.") from None
