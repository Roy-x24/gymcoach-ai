"""Abstracción común de proveedores de LLM (nube / local)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from core.errors import GymCoachError


class LLMError(GymCoachError):
    """El proveedor de LLM falló o devolvió una respuesta inutilizable."""


@dataclass(frozen=True)
class ToolCall:
    """Petición del modelo para ejecutar una herramienta."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolSpec:
    """Descripción de una herramienta ofrecida al modelo (esquema JSON)."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class Message:
    """Mensaje de la conversación en formato neutral entre proveedores."""

    role: Literal["user", "assistant", "tool"]
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = field(default_factory=tuple)
    tool_call_id: str | None = None
    tool_name: str | None = None


@dataclass(frozen=True)
class LLMResponse:
    """Respuesta del modelo: texto y/o peticiones de herramientas."""

    text: str
    tool_calls: tuple[ToolCall, ...] = field(default_factory=tuple)


class LLMClient(Protocol):
    """Contrato que implementan todos los proveedores."""

    async def chat(
        self,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        *,
        solo_texto: bool = False,
    ) -> LLMResponse:
        """Envía la conversación y devuelve la siguiente respuesta del modelo.

        Con `solo_texto=True` el modelo no puede pedir más tools: debe responder con texto.
        """
        ...
