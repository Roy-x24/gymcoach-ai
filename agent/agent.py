"""Bucle del agente: guardrails ↔ LLM ↔ herramientas."""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from typing import Any, Protocol

from agent.delimitadores import envolver_dato
from agent.guardrails import RESPUESTAS, Veredicto, revisar_entrada, revisar_salida
from agent.intencion import HERRAMIENTAS_ESCRITURA, escrituras_permitidas
from agent.llm.base import LLMClient, Message, ToolCall, ToolSpec
from agent.policy import HERRAMIENTAS_LLM, HERRAMIENTAS_LOCALES, MAX_ENTRADA, MAX_HISTORIAL, MAX_PASOS
from core.errors import AccesoDenegadoError, GymCoachError

SEGURIDAD = logging.getLogger("gymcoach.seguridad")
MENSAJE_VACIO = "Escribe tu mensaje y con gusto te ayudo."
MENSAJE_LARGO = f"Tu mensaje es demasiado largo (máximo {MAX_ENTRADA} caracteres)."
MENSAJE_SIN_RESPUESTA = "No pude completar tu solicitud. ¿Puedes intentarlo de otra forma?"
MENSAJE_ERROR_INESPERADO = "Hubo un problema al ejecutar la acción. Inténtalo de nuevo."
MAX_RESULTADO = 8000


def _firma(llamada: ToolCall) -> str:
    """Identidad de una llamada. `socio_id` se ignora: el scope lo impone el servidor."""
    argumentos = {k: v for k, v in llamada.arguments.items() if k != "socio_id"}
    return llamada.name + json.dumps(argumentos, sort_keys=True, ensure_ascii=False, default=str)


class Puerta(Protocol):
    """Puerta MCP con lista blanca (ver `McpGateway`)."""

    def herramientas(self) -> list[ToolSpec]:
        """Tools MCP permitidas."""
        ...

    async def invocar(self, nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        """Ejecuta una tool MCP."""
        ...


class Locales(Protocol):
    """Tools locales del agente."""

    def herramientas(self) -> list[ToolSpec]:
        """Tools locales ofrecidas al LLM."""
        ...

    async def ejecutar(self, nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        """Ejecuta una tool local."""
        ...


class GymCoachAgent:
    """Agente conversacional de un único socio."""

    def __init__(
        self,
        llm: LLMClient,
        puerta: Puerta,
        locales: Locales,
        prompt_sistema: str,
        nonce: str,
        canario: str,
    ) -> None:
        """Crea el agente de una sesión (un socio, un nonce, un canario)."""
        self._llm = llm
        self._puerta = puerta
        self._locales = locales
        self._prompt = prompt_sistema
        self._nonce = nonce
        self._canario = canario
        self._mensajes: list[Message] = []
        self._escrituras: frozenset[str] = frozenset()  # autorizadas por el mensaje en curso

    def _herramientas(self) -> list[ToolSpec]:
        """Tools ofrecidas al LLM: lista blanca, y las de escritura solo si el mensaje las pide."""
        todas = [t for t in self._puerta.herramientas() if t.name in HERRAMIENTAS_LLM] + self._locales.herramientas()
        return [t for t in todas if t.name not in HERRAMIENTAS_ESCRITURA or t.name in self._escrituras]

    async def _ejecutar(self, llamada: ToolCall) -> str:
        """Ejecuta una llamada del LLM y devuelve texto (resultado o error) ya delimitado."""
        try:
            if llamada.name in HERRAMIENTAS_ESCRITURA and llamada.name not in self._escrituras:
                SEGURIDAD.warning("El LLM pidió una escritura que el mensaje no autoriza: %s", llamada.name)
                raise AccesoDenegadoError(
                    "El socio no pidió esa acción en este mensaje; respóndele sin modificar sus datos."
                )
            # Los modelos pequeños envían null en los opcionales que no usan: equivale a omitirlos.
            argumentos = {k: v for k, v in llamada.arguments.items() if v is not None}
            if llamada.name in HERRAMIENTAS_LOCALES:
                resultado = await self._locales.ejecutar(llamada.name, argumentos)
            elif llamada.name in HERRAMIENTAS_LLM:
                resultado = await self._puerta.invocar(llamada.name, argumentos)
            else:
                SEGURIDAD.warning("El LLM pidió una tool fuera de la lista blanca")
                raise AccesoDenegadoError("Herramienta no permitida.")
            texto = json.dumps(resultado, ensure_ascii=False)[:MAX_RESULTADO]
        except GymCoachError as error:
            texto = f"ERROR: {error}"
        except Exception:  # noqa: BLE001 - no se filtran detalles internos al LLM ni al usuario
            logging.getLogger("gymcoach.agent").exception("Fallo inesperado en %s", llamada.name)
            texto = f"ERROR: {MENSAJE_ERROR_INESPERADO}"
        return envolver_dato(texto, self._nonce, f"tool:{llamada.name}")

    def _recortar_historial(self) -> None:
        """Descarta mensajes antiguos, empezando siempre en un mensaje de usuario."""
        if len(self._mensajes) <= MAX_HISTORIAL:
            return
        recortado = self._mensajes[-MAX_HISTORIAL:]
        while recortado and recortado[0].role != "user":
            recortado = recortado[1:]
        self._mensajes = recortado

    async def _turno(self) -> str:
        """Itera LLM ↔ tools hasta obtener texto final o agotar los pasos."""
        ejecutadas: set[str] = set()
        for _ in range(MAX_PASOS):
            respuesta = await self._llm.chat(self._prompt, self._mensajes, self._herramientas())
            if respuesta.tool_calls and all(_firma(c) in ejecutadas for c in respuesta.tool_calls):
                # Los modelos locales pequeños repiten en bucle una llamada ya resuelta (y, si
                # escribe, la repetirían): no se re-ejecuta y se pide la respuesta con lo que hay.
                return await self._respuesta_final()
            self._mensajes.append(Message("assistant", respuesta.text, respuesta.tool_calls))
            if not respuesta.tool_calls:
                return respuesta.text
            for llamada in respuesta.tool_calls:
                contenido = await self._ejecutar(llamada)
                ejecutadas.add(_firma(llamada))
                self._mensajes.append(
                    Message("tool", contenido, tool_call_id=llamada.id, tool_name=llamada.name)
                )
        return await self._respuesta_final()

    async def _respuesta_final(self) -> str:
        """Pide al LLM la respuesta al socio sin permitirle más tools."""
        respuesta = await self._llm.chat(
            self._prompt, self._mensajes, self._herramientas(), solo_texto=True
        )
        if respuesta.text:
            self._mensajes.append(Message("assistant", respuesta.text))
        return respuesta.text

    async def responder(self, texto: str) -> str:
        """Procesa un mensaje del socio y devuelve la respuesta final."""
        texto = texto.strip()
        if not texto:
            return MENSAJE_VACIO
        if len(texto) > MAX_ENTRADA:
            return MENSAJE_LARGO
        veredicto = revisar_entrada(texto)
        if veredicto is not Veredicto.OK:
            SEGURIDAD.warning("Entrada bloqueada por guardrail: %s", veredicto.value)
            return RESPUESTAS[veredicto]
        respaldo = list(self._mensajes)
        self._escrituras = escrituras_permitidas(texto)
        self._mensajes.append(Message("user", envolver_dato(texto, self._nonce, "mensaje_socio")))
        try:
            final = await self._turno()
        except BaseException:
            self._mensajes = respaldo  # no dejar un turno a medias en el historial
            raise
        self._recortar_historial()
        final = revisar_salida(final, self._canario, self._prompt)
        return final or MENSAJE_SIN_RESPUESTA

    @property
    def historial(self) -> Sequence[Message]:
        """Historial de la conversación (solo lectura)."""
        return tuple(self._mensajes)
