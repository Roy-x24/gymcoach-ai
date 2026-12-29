"""API de GymCoach AI: recordatorios para n8n e interfaz web.

Ejecutar con:  uvicorn api.main:create_app --factory --host 127.0.0.1 --port 8000
  - Web:           http://127.0.0.1:8000/
  - Recordatorios: GET /recordatorios/hoy  (cabecera X-API-Key)
  - Resumen:       GET /recordatorios/resumen-semanal  (cabecera X-API-Key)
  - Bot de Telegram interactivo si TELEGRAM_BOT_ACTIVO=true y hay TELEGRAM_BOT_TOKEN.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status

from agent.llm.base import LLMClient
from agent.llm.factory import crear_llm
from core import copias
from core.config import get_settings
from core.recordatorios import Recordatorio, recordatorios_del_dia
from core.repositorio import Repositorio
from core.resumen import ResumenSemanal, resumenes_semanales
from telegram_bot.api import TelegramAPI
from telegram_bot.bot import BotTelegram, CoachConSesiones
from telegram_bot.vinculos import CodigosVinculo
from web.acceso import ConfigGoogle
from web.demo import Demo
from web.recuperar import Enviar, enviador_smtp
from web.rutas import EstadoTelegram, montar_web
from web.sesiones import GestorSesiones

LOG = logging.getLogger("gymcoach.api")
REVISAR_COPIA_SEGUNDOS = 3600


async def _copiar_cada_dia(ruta: Path | str) -> None:
    """Tarea de fondo: una copia diaria. Un fallo se registra y se reintenta, pero no tumba la app."""
    while True:
        try:
            await asyncio.to_thread(copias.diaria, ruta, date.today())
        except Exception:  # noqa: BLE001
            LOG.exception("No se pudo hacer la copia de seguridad diaria")
        await asyncio.sleep(REVISAR_COPIA_SEGUNDOS)


def _registrar_recordatorios(app: FastAPI, repositorio: Repositorio, esperada: str) -> None:
    """Registra `GET /recordatorios/hoy`, protegido con `X-API-Key`."""

    def verificar_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
        """Exige `X-API-Key`; si el servidor no tiene clave configurada, falla cerrado."""
        if not esperada:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "API_KEY no configurada")
        if not x_api_key or not hmac.compare_digest(x_api_key.encode(), esperada.encode()):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "API key inválida")

    @app.get("/recordatorios/hoy", response_model=list[Recordatorio], dependencies=[Depends(verificar_api_key)])
    def recordatorios_hoy(
        fecha: Annotated[date | None, Query(description="Solo para pruebas; por defecto, hoy")] = None,
    ) -> list[Recordatorio]:
        """Socios que entrenan hoy, con el mensaje listo para enviar."""
        return recordatorios_del_dia(repositorio, fecha or date.today())

    @app.get(
        "/recordatorios/resumen-semanal",
        response_model=list[ResumenSemanal],
        dependencies=[Depends(verificar_api_key)],
    )
    def resumen_semanal(
        fecha: Annotated[date | None, Query(description="Último día de la semana; por defecto, hoy")] = None,
    ) -> list[ResumenSemanal]:
        """Resumen de los últimos 7 días de cada socio con Telegram vinculado."""
        return resumenes_semanales(repositorio, fecha or date.today())


def create_app(
    repo: Repositorio | None = None,
    api_key: str | None = None,
    llm_factory: Callable[[], LLMClient] | None = None,
    bot: bool | None = None,
    google: ConfigGoogle | None = None,
    enviar_correo: Enviar | None = None,
    con_demo: bool = True,
) -> FastAPI:
    """Construye la aplicación FastAPI.

    Args:
        repo: Repositorio a usar (por defecto, el de `.env`).
        api_key: Clave esperada en `X-API-Key` (por defecto, `API_KEY` de `.env`).
        llm_factory: Fábrica del cliente LLM del chat web (por defecto, el de `.env`).
        bot: Arrancar el bot de Telegram. Por defecto solo en la app real (sin `repo`
            inyectado) y si `.env` lo activa: las pruebas nunca hacen polling a Telegram.
    """
    settings = get_settings()
    repositorio = repo or Repositorio(settings.db_path)
    esperada = api_key if api_key is not None else (
        settings.api_key.get_secret_value() if settings.api_key else ""
    )
    gestor = GestorSesiones(repositorio.ruta, llm_factory or (lambda: crear_llm(get_settings())))
    demo = Demo(
        Path(repositorio.ruta).parent / "demo",
        lambda r: create_app(r, "", llm_factory, bot=False, google=ConfigGoogle(), con_demo=False),
    ) if con_demo else None
    telegram = EstadoTelegram(CodigosVinculo())
    token = settings.telegram_bot_token.get_secret_value() if settings.telegram_bot_token else ""
    arrancar_bot = (repo is None and settings.telegram_bot_activo) if bot is None else bot

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
        tareas = [asyncio.create_task(gestor.purgar_periodicamente())]
        if repo is None:  # las pruebas no hacen copias
            tareas.append(asyncio.create_task(_copiar_cada_dia(repositorio.ruta), name="copias"))
        cliente = None
        if arrancar_bot and token:
            cliente = TelegramAPI(token)
            telegram.bot = BotTelegram(cliente, repositorio, telegram.codigos, CoachConSesiones(gestor))
            tareas.append(asyncio.create_task(telegram.bot.correr(), name="bot-telegram"))
        elif arrancar_bot:
            LOG.warning("TELEGRAM_BOT_ACTIVO=true pero falta TELEGRAM_BOT_TOKEN: el bot no arranca.")
        try:
            yield
        finally:
            for tarea in tareas:
                tarea.cancel()
            if cliente is not None:
                await cliente.cerrar()
            if demo is not None:
                await demo.cerrar()
            await gestor.cerrar_todo()  # cierra los servidores MCP de los chats abiertos

    # Sin documentación pública: la API expone datos personales.
    app = FastAPI(title="GymCoach AI", docs_url=None, redoc_url=None, openapi_url=None, lifespan=ciclo_de_vida)
    _registrar_recordatorios(app, repositorio, esperada)
    app.state.gestor = gestor  # lo usa el modo demostración
    app.state.telegram = telegram  # lo usan las pruebas para simular el bot
    if google is None:
        secreto = settings.google_client_secret.get_secret_value() if settings.google_client_secret else ""
        google = ConfigGoogle(settings.google_client_id, secreto)
    if enviar_correo is None and repo is None:  # las pruebas no envían correo real
        smtp_clave = settings.smtp_password.get_secret_value() if settings.smtp_password else ""
        enviar_correo = enviador_smtp(
            settings.smtp_host, settings.smtp_port, settings.smtp_user, smtp_clave, settings.smtp_from
        )
    montar_web(app, repositorio, gestor, telegram, google, enviar_correo, demo)
    return app
