"""Proveedor local: Ollama (sin internet), vía su API HTTP `/api/chat`."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

import httpx

from agent.llm.base import LLMError, LLMResponse, Message, ToolCall, ToolSpec

LOG = logging.getLogger("gymcoach.llm")
TIMEOUT_SEGUNDOS = 180.0
TEMPERATURA = 0.2
KEEP_ALIVE = "30m"


def convertir_mensajes(system: str, mensajes: Sequence[Message]) -> list[dict[str, Any]]:
    """Traduce mensajes neutrales al formato de Ollama."""
    salida: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for m in mensajes:
        if m.role == "assistant" and m.tool_calls:
            llamadas = [{"function": {"name": c.name, "arguments": c.arguments}} for c in m.tool_calls]
            salida.append({"role": "assistant", "content": m.content, "tool_calls": llamadas})
        elif m.role == "tool":
            salida.append({"role": "tool", "tool_name": m.tool_name, "content": m.content})
        else:
            salida.append({"role": m.role, "content": m.content})
    return salida


class OllamaClient:
    """Cliente de LLM para el modo local."""

    def __init__(self, host: str, model: str, http: httpx.AsyncClient | None = None) -> None:
        """Crea el cliente. `http` permite inyectar un transporte (pruebas)."""
        self._url = host.rstrip("/") + "/api/chat"
        self._model = model
        self._http = http or httpx.AsyncClient(timeout=TIMEOUT_SEGUNDOS)

    async def chat(
        self,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        *,
        solo_texto: bool = False,
    ) -> LLMResponse:
        """Envía la conversación a Ollama y normaliza la respuesta."""
        cuerpo: dict[str, Any] = {
            "model": self._model,
            "messages": convertir_mensajes(system, messages),
            "stream": False,
            # Desactiva el "razonamiento" de modelos como qwen3: en local lo hace
            # lentísimo (miles de tokens antes de responder) y no aporta al agente.
            "think": False,
            # Mantiene el modelo en memoria entre mensajes (por defecto Ollama lo descarga a los
            # 5 min y la siguiente pregunta paga la recarga).
            "keep_alive": KEEP_ALIVE,
            "options": {"temperature": TEMPERATURA},
        }
        if tools and not solo_texto:  # Ollama acepta historial con tools sin declararlas
            cuerpo["tools"] = [
                {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
                for t in tools
            ]
        try:
            respuesta = await self._http.post(self._url, json=cuerpo)
            respuesta.raise_for_status()
            datos = respuesta.json()
        except httpx.HTTPStatusError as error:
            LOG.error("Ollama respondió HTTP %s", error.response.status_code)
            raise LLMError(f"Ollama respondió con un error (HTTP {error.response.status_code}). ¿Descargaste el modelo?") from None
        except (httpx.HTTPError, ValueError):
            raise LLMError("No se pudo contactar con Ollama. ¿Está corriendo `ollama serve`?") from None
        return _parsear(datos)


def _parsear(datos: dict[str, Any]) -> LLMResponse:
    """Extrae texto y llamadas a herramientas de la respuesta de Ollama."""
    mensaje = datos.get("message") or {}
    llamadas = tuple(
        ToolCall(f"call_{i}", str(c["function"]["name"]), dict(c["function"].get("arguments") or {}))
        for i, c in enumerate(mensaje.get("tool_calls") or [])
    )
    return LLMResponse(str(mensaje.get("content", "")).strip(), llamadas)
