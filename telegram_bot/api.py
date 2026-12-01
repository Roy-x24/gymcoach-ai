"""Cliente mínimo de la Bot API de Telegram (solo los métodos que usa el bot).

El token va en la URL de la Bot API: los errores de httpx la incluyen, así que nunca se
propagan ni se registran tal cual (se traducen a `ErrorTelegram` sin detalles).
"""

from __future__ import annotations

from typing import Any

import httpx

URL_BASE = "https://api.telegram.org/bot{token}/{metodo}"
LARGO_MAXIMO = 4000  # Telegram admite 4096 caracteres por mensaje
ESPERA_POLLING = 25


class ErrorTelegram(Exception):
    """Fallo al hablar con Telegram (sin URL ni token en el mensaje)."""


class TelegramAPI:
    """Llamadas a la Bot API con un `httpx.AsyncClient`."""

    def __init__(self, token: str, http: httpx.AsyncClient | None = None) -> None:
        """Crea el cliente (el `AsyncClient` se puede inyectar en pruebas)."""
        self._token = token
        self._http = http or httpx.AsyncClient(timeout=ESPERA_POLLING + 10)

    async def _llamar(self, metodo: str, **datos: Any) -> Any:
        url = URL_BASE.format(token=self._token, metodo=metodo)
        try:
            respuesta = await self._http.post(url, json=datos)
            cuerpo = respuesta.json()
        except (httpx.HTTPError, ValueError):
            raise ErrorTelegram(f"No se pudo contactar con Telegram ({metodo}).") from None
        if not cuerpo.get("ok"):
            raise ErrorTelegram(f"Telegram rechazó {metodo}: {str(cuerpo.get('description', ''))[:120]}")
        return cuerpo["result"]

    async def yo(self) -> dict[str, Any]:
        """Datos del bot (`getMe`)."""
        return await self._llamar("getMe")

    async def actualizaciones(self, offset: int | None) -> list[dict[str, Any]]:
        """Mensajes nuevos (`getUpdates` con long polling)."""
        datos: dict[str, Any] = {"timeout": ESPERA_POLLING, "allowed_updates": ["message"]}
        if offset is not None:
            datos["offset"] = offset
        return await self._llamar("getUpdates", **datos)

    async def enviar(self, chat_id: str, texto: str) -> None:
        """Envía texto plano (sin `parse_mode`: nada de marcado que inyectar)."""
        await self._llamar("sendMessage", chat_id=chat_id, text=texto[:LARGO_MAXIMO])

    async def escribiendo(self, chat_id: str) -> None:
        """Muestra "escribiendo…" mientras el coach piensa."""
        await self._llamar("sendChatAction", chat_id=chat_id, action="typing")

    async def cerrar(self) -> None:
        """Cierra el cliente HTTP."""
        await self._http.aclose()
