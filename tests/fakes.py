"""Dobles de prueba para el agente (sin red ni LLM real)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from agent.llm.base import LLMResponse, Message, ToolCall, ToolSpec

Guion = LLMResponse | Callable[[str, Sequence[Message], Sequence[ToolSpec]], LLMResponse]


def texto(contenido: str) -> LLMResponse:
    """Respuesta final de texto."""
    return LLMResponse(contenido)


def llamar(nombre: str, id_: str = "c1", /, **argumentos: Any) -> LLMResponse:
    """Respuesta que pide ejecutar una herramienta."""
    return LLMResponse("", (ToolCall(id_, nombre, argumentos),))


@dataclass
class LLMFalso:
    """LLM guionizado: devuelve las respuestas en orden y registra cada llamada."""

    guion: list[Guion]
    llamadas: list[tuple[str, list[Message], list[ToolSpec]]] = field(default_factory=list)
    solo_texto: list[bool] = field(default_factory=list)

    async def chat(
        self,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        *,
        solo_texto: bool = False,
    ) -> LLMResponse:
        """Registra la llamada y devuelve el siguiente paso del guion."""
        self.llamadas.append((system, list(messages), list(tools)))
        self.solo_texto.append(solo_texto)
        paso = self.guion.pop(0) if self.guion else texto("(sin guion)")
        return paso(system, messages, tools) if callable(paso) else paso
