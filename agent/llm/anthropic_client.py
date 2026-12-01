"""Proveedor en la nube: API de mensajes de Anthropic (vía httpx)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

import httpx

from agent.llm.base import LLMError, LLMResponse, Message, ToolCall, ToolSpec

LOG = logging.getLogger("gymcoach.llm")
API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
TIMEOUT_SEGUNDOS = 60.0
MAX_TOKENS = 1024


def convertir_mensajes(mensajes: Sequence[Message]) -> list[dict[str, Any]]:
    """Traduce mensajes neutrales al formato de Anthropic.

    Los resultados de herramienta consecutivos se agrupan en un único mensaje de usuario.
    """
    salida: list[dict[str, Any]] = []
    for m in mensajes:
        if m.role == "user":
            salida.append({"role": "user", "content": m.content})
        elif m.role == "assistant":
            bloques: list[dict[str, Any]] = [{"type": "text", "text": m.content}] if m.content else []
            bloques += [
                {"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments}
                for c in m.tool_calls
            ]
            if bloques:  # la API rechaza mensajes del asistente vacíos
                salida.append({"role": "assistant", "content": bloques})
        else:
            resultado = {"type": "tool_result", "tool_use_id": m.tool_call_id, "content": m.content}
            if salida and salida[-1]["role"] == "user" and isinstance(salida[-1]["content"], list):
                salida[-1]["content"].append(resultado)
            else:
                salida.append({"role": "user", "content": [resultado]})
    return salida


class AnthropicClient:
    """Cliente de LLM para el modo nube."""

    def __init__(self, api_key: str, model: str, http: httpx.AsyncClient | None = None) -> None:
        """Crea el cliente. `http` permite inyectar un transporte (pruebas)."""
        self._api_key = api_key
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
        """Envía la conversación a Anthropic y normaliza la respuesta."""
        cuerpo: dict[str, Any] = {
            "model": self._model,
            "max_tokens": MAX_TOKENS,
            "system": system,
            "messages": convertir_mensajes(messages),
        }
        if tools:
            cuerpo["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.parameters}
                for t in tools
            ]
            if solo_texto:
                # La API exige declarar las tools si el historial las usa; "none" impide pedir más.
                cuerpo["tool_choice"] = {"type": "none"}
        cabeceras = {
            "x-api-key": self._api_key,
            "anthropic-version": API_VERSION,
            "content-type": "application/json",
        }
        try:
            respuesta = await self._http.post(API_URL, headers=cabeceras, json=cuerpo)
            respuesta.raise_for_status()
            datos = respuesta.json()
        except httpx.HTTPStatusError as error:
            LOG.error("Anthropic respondió HTTP %s", error.response.status_code)
            raise LLMError(f"El servicio de IA en la nube falló (HTTP {error.response.status_code}).") from None
        except (httpx.HTTPError, ValueError):
            raise LLMError("No se pudo contactar al servicio de IA en la nube.") from None
        return _parsear(datos)


def _parsear(datos: dict[str, Any]) -> LLMResponse:
    """Extrae texto y llamadas a herramientas de la respuesta de Anthropic."""
    textos: list[str] = []
    llamadas: list[ToolCall] = []
    for bloque in datos.get("content", []):
        if bloque.get("type") == "text":
            textos.append(str(bloque.get("text", "")))
        elif bloque.get("type") == "tool_use":
            llamadas.append(ToolCall(str(bloque["id"]), str(bloque["name"]), dict(bloque.get("input", {}))))
    return LLMResponse("".join(textos).strip(), tuple(llamadas))
