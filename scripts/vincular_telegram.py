"""Vincula el chat de Telegram de un socio a partir de los mensajes recientes del bot.

Pasos: el socio abre el bot en Telegram y le envía /start; después se ejecuta:

    python -m scripts.vincular_telegram                  # lista los chats que escribieron al bot
    python -m scripts.vincular_telegram --socio 1        # vincula el único chat encontrado al socio 1
    python -m scripts.vincular_telegram --socio 1 --chat-id 123456789

El token se lee de `TELEGRAM_BOT_TOKEN` (`.env`) y nunca se imprime ni aparece en los errores.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import TypeAdapter, ValidationError

from core.config import Settings, get_settings
from core.models import ChatIdTelegram
from core.repositorio import Repositorio

API_TELEGRAM = "https://api.telegram.org"
_VALIDAR_CHAT_ID = TypeAdapter(ChatIdTelegram)


class ErrorTelegram(Exception):
    """Fallo al hablar con Telegram (el mensaje nunca incluye el token)."""


@dataclass(frozen=True)
class ChatTelegram:
    """Chat privado que escribió al bot."""

    chat_id: str
    nombre: str


def chats_privados(respuesta: dict[str, Any]) -> list[ChatTelegram]:
    """Extrae, sin repetir y en orden, los chats privados de una respuesta de `getUpdates`."""
    vistos: dict[str, ChatTelegram] = {}
    for update in respuesta.get("result", []):
        mensaje = update.get("message") or update.get("edited_message") or {}
        chat = mensaje.get("chat") or {}
        if chat.get("type") != "private" or "id" not in chat:
            continue
        chat_id = str(chat["id"])
        nombre = " ".join(p for p in (chat.get("first_name"), chat.get("last_name")) if p) or "?"
        vistos[chat_id] = ChatTelegram(chat_id, nombre)
    return list(vistos.values())


class BotTelegram:
    """Cliente mínimo de la Bot API de Telegram."""

    def __init__(self, token: str, http: httpx.Client) -> None:
        self._token = token
        self._http = http

    def _llamar(self, metodo: str, **datos: Any) -> dict[str, Any]:
        url = f"{API_TELEGRAM}/bot{self._token}/{metodo}"
        try:
            respuesta = self._http.post(url, json=datos, timeout=15)
            cuerpo = respuesta.json()
        except (httpx.HTTPError, ValueError):
            # El error de httpx contiene la URL (con el token): no se propaga.
            raise ErrorTelegram(f"No se pudo conectar con Telegram ({metodo}).") from None
        if not cuerpo.get("ok"):
            descripcion = str(cuerpo.get("description", "error desconocido")).replace(self._token, "***")
            raise ErrorTelegram(f"Telegram rechazó {metodo}: {descripcion}")
        return cuerpo

    def chats(self) -> list[ChatTelegram]:
        """Chats privados que escribieron al bot recientemente."""
        return chats_privados(self._llamar("getUpdates"))

    def enviar(self, chat_id: str, texto: str) -> None:
        """Envía un mensaje de texto plano."""
        self._llamar("sendMessage", chat_id=chat_id, text=texto)


def _argumentos(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Vincula el chat de Telegram de un socio.")
    parser.add_argument("--socio", type=int, help="ID del socio a vincular")
    parser.add_argument("--chat-id", help="chat_id concreto (si varios chats escribieron al bot)")
    return parser.parse_args(argv)


def main(
    argv: list[str] | None = None,
    *,
    settings: Settings | None = None,
    http: httpx.Client | None = None,
) -> int:
    """Punto de entrada. Devuelve el código de salida."""
    args = _argumentos(argv)
    settings = settings or get_settings()
    token = settings.telegram_bot_token.get_secret_value().strip() if settings.telegram_bot_token else ""
    if not token:
        print("Falta TELEGRAM_BOT_TOKEN en .env (créalo con @BotFather).")
        return 2

    repo = Repositorio(settings.db_path)
    with http or httpx.Client() as cliente:
        bot = BotTelegram(token, cliente)
        try:
            if args.socio is None:
                return _listar(bot)
            return _vincular(bot, repo, args.socio, args.chat_id)
        except ErrorTelegram as e:
            print(e)
            return 1


def _listar(bot: BotTelegram) -> int:
    chats = bot.chats()
    if not chats:
        print("Nadie ha escrito al bot todavía. Abre el bot en Telegram, envía /start y vuelve a ejecutar.")
        return 1
    print("Chats que escribieron al bot:")
    for c in chats:
        print(f"  chat_id={c.chat_id}  ({c.nombre})")
    print("Vincula uno con: python -m scripts.vincular_telegram --socio <ID> [--chat-id <chat_id>]")
    return 0


def _vincular(bot: BotTelegram, repo: Repositorio, socio_id: int, chat_id: str | None) -> int:
    socio = repo.obtener_socio(socio_id)
    if socio is None:
        print(f"No existe el socio {socio_id}.")
        return 1

    if chat_id is None:
        chats = bot.chats()
        if not chats:
            print("Nadie ha escrito al bot todavía. Abre el bot en Telegram, envía /start y vuelve a ejecutar.")
            return 1
        if len(chats) > 1:
            print("Varios chats escribieron al bot; elige uno con --chat-id:")
            for c in chats:
                print(f"  chat_id={c.chat_id}  ({c.nombre})")
            return 1
        chat_id = chats[0].chat_id

    try:
        chat_id = _VALIDAR_CHAT_ID.validate_python(chat_id)
    except ValidationError:
        print("chat_id inválido: deben ser solo dígitos (puede empezar con '-').")
        return 1

    repo.actualizar_telegram(socio_id, chat_id)
    bot.enviar(
        chat_id,
        f"GymCoach AI: listo, {socio.nombre}. Te avisaré por aquí los días que te toca entrenar.",
    )
    print(f"Socio {socio_id} ({socio.nombre}) vinculado al chat {chat_id}. Se envió un mensaje de confirmación.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
