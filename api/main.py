"""API de GymCoach AI: recordatorios para n8n e interfaz web.

Ejecutar con:  uvicorn api.main:create_app --factory --host 127.0.0.1 --port 8000
  - Web:           http://127.0.0.1:8000/
  - Recordatorios: GET /recordatorios/hoy  (cabecera X-API-Key)
"""

from __future__ import annotations

import asyncio
import hmac
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status

from agent.llm.base import LLMClient
from agent.llm.factory import crear_llm
from core.config import get_settings
from core.recordatorios import Recordatorio, recordatorios_del_dia
from core.repositorio import Repositorio
from web.rutas import montar_web
from web.sesiones import GestorSesiones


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


def create_app(
    repo: Repositorio | None = None,
    api_key: str | None = None,
    llm_factory: Callable[[], LLMClient] | None = None,
) -> FastAPI:
    """Construye la aplicación FastAPI.

    Args:
        repo: Repositorio a usar (por defecto, el de `.env`).
        api_key: Clave esperada en `X-API-Key` (por defecto, `API_KEY` de `.env`).
        llm_factory: Fábrica del cliente LLM del chat web (por defecto, el de `.env`).
    """
    settings = get_settings()
    repositorio = repo or Repositorio(settings.db_path)
    esperada = api_key if api_key is not None else (
        settings.api_key.get_secret_value() if settings.api_key else ""
    )
    gestor = GestorSesiones(repositorio.ruta, llm_factory or (lambda: crear_llm(get_settings())))

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
        purga = asyncio.create_task(gestor.purgar_periodicamente())
        try:
            yield
        finally:
            purga.cancel()
            await gestor.cerrar_todo()  # cierra los servidores MCP de los chats abiertos

    # Sin documentación pública: la API expone datos personales.
    app = FastAPI(title="GymCoach AI", docs_url=None, redoc_url=None, openapi_url=None, lifespan=ciclo_de_vida)
    _registrar_recordatorios(app, repositorio, esperada)
    montar_web(app, repositorio, gestor)
    return app
