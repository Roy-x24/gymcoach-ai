"""Rutas HTTP de la interfaz web: sesión, chat, rutina, progreso, cargas, nutrición y Telegram.

El `socio_id` **nunca** viene del cliente: sale de la sesión (cookie). Los datos
se leen y escriben con `GymService` en modo `scope`, la misma autorización que
aplica el servidor MCP.

Este módulo NO usa `from __future__ import annotations`: las rutas se definen
dentro de funciones (closures) y FastAPI necesita las anotaciones ya evaluadas.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, StringConstraints

from agent.llm.base import LLMError
from agent.policy import MAX_ENTRADA
from core.asistencia import Pases
from core.errors import (
    AccesoDenegadoError,
    ConfiguracionError,
    GymCoachError,
    NoEncontradoError,
    ReglaDeNegocioError,
)
from core.models import (
    Dia,
    EntrenoIn,
    Equipo,
    Nivel,
    Objetivo,
    ProgresoIn,
    Socio,
    SocioIn,
)
from core.planner import construir_rutina
from core.repositorio import Repositorio
from mcp_server.services import GymService
from telegram_bot.vinculos import VIGENCIA_SEGUNDOS, CodigosVinculo
from web.acceso import ConfigGoogle, montar_acceso
from web.admin import montar_admin
from web.demo import Demo, PuertaDemo, montar_demo
from web.limitador import LimitadorVentana
from web.rutas_extra import montar_extra
from web.gimnasio import montar_socio
from web.recuperar import Enviar, montar_recuperar
from web.seguridad import aplicar_cabeceras, exigir_csrf
from web.sesiones import TTL_SEGUNDOS, GestorSesiones, Respuesta, SesionWeb

LOG = logging.getLogger("gymcoach.web")
COOKIE = "gc_sesion"
DIRECTORIO_ESTATICO = Path(__file__).resolve().parent / "static"
INTENTOS_ACCESO, MENSAJES_CHAT, VENTANA_SEGUNDOS = 10, 20, 60
LIMITE_PROGRESO_WEB = 365
CODIGO_422 = 422  # contenido no procesable (la constante de starlette cambió de nombre)
MENSAJE_ACCESO = "Demasiados intentos. Espera un minuto e inténtalo de nuevo."
MENSAJE_CHAT = "Estás escribiendo muy rápido. Espera unos segundos."
MENSAJE_FALLO_CHAT = "El chat tuvo un problema. Inténtalo de nuevo."
MENSAJE_SIN_SESION = "Sesión no iniciada o expirada."
MENSAJE_SIN_BOT = (
    "El bot de Telegram no está activo. Pon TELEGRAM_BOT_ACTIVO=true y TELEGRAM_BOT_TOKEN en .env "
    "y reinicia el servidor."
)

ESTADOS: tuple[tuple[type[Exception], int], ...] = (
    (NoEncontradoError, status.HTTP_404_NOT_FOUND),
    (AccesoDenegadoError, status.HTTP_403_FORBIDDEN),
    (ReglaDeNegocioError, CODIGO_422),
    (ConfiguracionError, status.HTTP_503_SERVICE_UNAVAILABLE),
    (LLMError, status.HTTP_503_SERVICE_UNAVAILABLE),
)


class ChatIn(BaseModel):
    """Cuerpo de `POST /api/chat`."""

    model_config = ConfigDict(extra="forbid")

    mensaje: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_ENTRADA)]


@dataclass
class EstadoTelegram:
    """Códigos de vinculación y bot en marcha (si lo hay), compartidos con la API."""

    codigos: CodigosVinculo = field(default_factory=CodigosVinculo)
    bot: Any = None  # telegram_bot.bot.BotTelegram (evita el import circular)

    @property
    def usuario(self) -> str | None:
        """@usuario del bot, si ya arrancó."""
        return getattr(self.bot, "usuario", None)


@dataclass
class Contexto:
    """Dependencias compartidas por las rutas."""

    repo: Repositorio
    gestor: GestorSesiones
    acceso: LimitadorVentana
    chat: LimitadorVentana
    telegram: EstadoTelegram

    def servicio(self, sesion: SesionWeb) -> GymService:
        """Servicio de datos limitado al socio de la sesión."""
        return GymService(self.repo, sesion.socio_id)


# --------------------------------------------------------------------------- #
# Manejo de errores
# --------------------------------------------------------------------------- #


def registrar_manejadores(app: FastAPI) -> None:
    """Traduce errores de dominio y de validación a respuestas seguras."""

    @app.exception_handler(GymCoachError)
    async def _dominio(_: Request, error: GymCoachError) -> JSONResponse:
        codigo = next((c for tipo, c in ESTADOS if isinstance(error, tipo)), status.HTTP_400_BAD_REQUEST)
        return JSONResponse({"detail": str(error)}, status_code=codigo)

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, error: RequestValidationError) -> JSONResponse:
        # Sin `input`: no se devuelve el valor recibido (RS-12).
        partes = [
            f"{'.'.join(str(p) for p in e['loc'] if p != 'body') or 'datos'}: {e['msg']}"
            for e in error.errors()
        ]
        return JSONResponse({"detail": "; ".join(partes)}, status_code=CODIGO_422)


# --------------------------------------------------------------------------- #
# Dependencias
# --------------------------------------------------------------------------- #


def _dependencia_sesion(ctx: Contexto) -> Any:
    """Crea la dependencia que resuelve la sesión de la cookie (401 si no hay)."""

    async def sesion_actual(request: Request) -> SesionWeb:
        sesion = await ctx.gestor.obtener(request.cookies.get(COOKIE))
        if sesion is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, MENSAJE_SIN_SESION)
        return sesion

    return sesion_actual


def _limitar_acceso(ctx: Contexto) -> Any:
    """Crea la dependencia que limita intentos de entrar/registrarse por IP."""

    def limitar(request: Request) -> None:
        cliente = request.client.host if request.client else "desconocido"
        if not ctx.acceso.permitir(cliente):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, MENSAJE_ACCESO)

    return limitar


def _poner_cookie(response: Response, request: Request, token: str, nombre: str = COOKIE) -> None:
    """Cookie de sesión: HttpOnly, SameSite=Strict y Secure si la petición es HTTPS."""
    response.set_cookie(
        nombre, token, max_age=TTL_SEGUNDOS, httponly=True, samesite="strict",
        secure=request.url.scheme == "https", path="/",
    )


# --------------------------------------------------------------------------- #
# Rutas
# --------------------------------------------------------------------------- #


def _rutas_sesion(router: APIRouter, ctx: Contexto) -> None:
    """Registro, entrada, salida y perfil."""
    actual = _dependencia_sesion(ctx)
    anti_csrf = [Depends(exigir_csrf)]

    @router.post("/salir", dependencies=anti_csrf)
    async def salir(request: Request, response: Response) -> dict[str, bool]:
        token = request.cookies.get(COOKIE)
        if token:
            await ctx.gestor.cerrar(token)
            ctx.chat.olvidar(token)
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @router.get("/yo")
    def yo(sesion: Annotated[SesionWeb, Depends(actual)]) -> dict[str, Any]:
        socio = ctx.servicio(sesion).obtener_socio(sesion.socio_id)
        permisos = sorted(ctx.repo.permisos_de(sesion.socio_id))
        return {**socio, "rol": ctx.repo.rol_de(sesion.socio_id), "permisos": permisos}


def _ruta_opciones(router: APIRouter) -> None:
    """Enumeraciones para los formularios (una sola fuente: `core.models`)."""

    @router.get("/opciones")
    def opciones() -> dict[str, list[str]]:
        return {
            "niveles": [n.value for n in Nivel],
            "objetivos": [o.value for o in Objetivo],
            "dias": [d.value for d in Dia],
            "equipo": [e.value for e in Equipo],
        }


def _rutas_datos(router: APIRouter, ctx: Contexto) -> None:
    """Rutina semanal y progreso."""
    actual = _dependencia_sesion(ctx)
    anti_csrf = [Depends(exigir_csrf)]
    Sesion = Annotated[SesionWeb, Depends(actual)]

    @router.get("/rutina")
    def rutina(sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).obtener_rutina(sesion.socio_id)

    def regenerar(servicio: GymService, socio_id: int) -> dict[str, Any]:
        socio = Socio(**servicio.obtener_socio(socio_id))
        return servicio.guardar_rutina(socio_id, construir_rutina(socio, ctx.repo.listar_ejercicios()))

    @router.post("/rutina/generar", dependencies=anti_csrf)
    def generar(sesion: Sesion) -> dict[str, Any]:
        return regenerar(ctx.servicio(sesion), sesion.socio_id)

    @router.put("/perfil", dependencies=anti_csrf)
    def actualizar_perfil(datos: SocioIn, sesion: Sesion) -> dict[str, Any]:
        """Reemplaza el perfil. Si cambian los datos que definen la rutina, se regenera
        (una rutina con días o equipo que ya no tiene dejaría de ser válida)."""
        servicio = ctx.servicio(sesion)
        antes = Socio(**servicio.obtener_socio(sesion.socio_id))
        # El chat de Telegram solo se cambia con el código de vinculación (ver /api/telegram).
        datos = datos.model_copy(update={"telegram_chat_id": antes.telegram_chat_id})
        socio = servicio.actualizar_socio(sesion.socio_id, datos)
        campos_rutina = ("nivel", "objetivo", "dias_disponibles", "equipo")
        cambio = any(getattr(antes, c) != getattr(datos, c) for c in campos_rutina)
        tenia_rutina = bool(servicio.obtener_rutina(sesion.socio_id)["dias"])
        if cambio and tenia_rutina:
            regenerar(servicio, sesion.socio_id)
        return {"socio": socio, "rutina_regenerada": cambio and tenia_rutina}

    @router.get("/progreso")
    def progreso(
        sesion: Sesion, limite: Annotated[int, Query(ge=1, le=LIMITE_PROGRESO_WEB)] = 30
    ) -> dict[str, Any]:
        return ctx.servicio(sesion).consultar_progreso(sesion.socio_id, None, None, limite)

    @router.post("/progreso", dependencies=anti_csrf)
    def registrar(datos: ProgresoIn, sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).registrar_progreso(sesion.socio_id, datos)


def _rutas_cargas_y_nutricion(router: APIRouter, ctx: Contexto) -> None:
    """Series con carga, récords, sobrecarga progresiva y estimación nutricional."""
    actual = _dependencia_sesion(ctx)
    Sesion = Annotated[SesionWeb, Depends(actual)]

    @router.post("/series", dependencies=[Depends(exigir_csrf)])
    def registrar_series(datos: EntrenoIn, sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).registrar_series(sesion.socio_id, datos)

    @router.get("/cargas")
    def cargas(sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).consultar_cargas(sesion.socio_id)

    @router.get("/nutricion")
    def nutricion(sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).estimar_nutricion(sesion.socio_id)


def _rutas_telegram(router: APIRouter, ctx: Contexto) -> None:
    """Vinculación del chat de Telegram con un código de un solo uso."""
    actual = _dependencia_sesion(ctx)
    anti_csrf = [Depends(exigir_csrf)]
    Sesion = Annotated[SesionWeb, Depends(actual)]

    @router.get("/telegram")
    def estado(sesion: Sesion) -> dict[str, Any]:
        socio = ctx.repo.obtener_socio(sesion.socio_id)
        return {
            "vinculado": bool(socio and socio.telegram_chat_id),
            "bot_activo": ctx.telegram.bot is not None,
            "bot": ctx.telegram.usuario,
        }

    @router.post("/telegram/codigo", dependencies=anti_csrf)
    def codigo(sesion: Sesion) -> dict[str, Any]:
        if ctx.telegram.bot is None:
            raise ConfiguracionError(MENSAJE_SIN_BOT)
        emitido = ctx.telegram.codigos.emitir(sesion.socio_id)
        usuario = ctx.telegram.usuario
        return {
            "codigo": emitido.valor,
            "minutos": VIGENCIA_SEGUNDOS // 60,
            "bot": usuario,
            "enlace": f"https://t.me/{usuario}?start={emitido.valor}" if usuario else None,
        }

    @router.post("/telegram/desvincular", dependencies=anti_csrf)
    def desvincular(sesion: Sesion) -> dict[str, bool]:
        ctx.repo.actualizar_telegram(sesion.socio_id, None)
        return {"vinculado": False}


def _rutas_chat(router: APIRouter, ctx: Contexto) -> None:
    """Conversación con el agente."""
    actual = _dependencia_sesion(ctx)

    @router.post("/chat", dependencies=[Depends(exigir_csrf)])
    async def chat(datos: ChatIn, sesion: Annotated[SesionWeb, Depends(actual)]) -> dict[str, Any]:
        if not ctx.chat.permitir(sesion.token):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, MENSAJE_CHAT)
        return _vista_chat(await ctx.gestor.conversar(sesion, datos.mensaje))

    @router.post("/chat/flujo", dependencies=[Depends(exigir_csrf)])
    async def chat_en_vivo(datos: ChatIn, sesion: Annotated[SesionWeb, Depends(actual)]) -> StreamingResponse:
        """Igual que `/chat`, pero avisa de cada paso: una línea JSON por evento.

        El texto llega completo al final, ya revisado por el control de salida.
        """
        if not ctx.chat.permitir(sesion.token):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, MENSAJE_CHAT)
        return StreamingResponse(_eventos(ctx, sesion, datos.mensaje), media_type="application/x-ndjson")


def _vista_chat(r: Respuesta) -> dict[str, Any]:
    return {"respuesta": r.texto, "agentes": r.agentes, "pasos": r.pasos, "propuesta": r.propuesta}


async def _eventos(ctx: Contexto, sesion: SesionWeb, mensaje: str) -> AsyncIterator[str]:
    """Pasos en vivo y, al final, la respuesta o un error apto para el usuario."""
    cola: asyncio.Queue[str | None] = asyncio.Queue()
    turno = asyncio.create_task(ctx.gestor.conversar(sesion, mensaje, cola.put_nowait))
    turno.add_done_callback(lambda _: cola.put_nowait(None))
    try:
        while (paso := await cola.get()) is not None:
            yield json.dumps({"paso": paso}, ensure_ascii=False) + "\n"
        try:
            final = _vista_chat(turno.result())
        except GymCoachError as error:
            final = {"error": str(error)}
        except Exception:  # noqa: BLE001 - sin detalles internos
            LOG.exception("Falló un turno del chat")
            final = {"error": MENSAJE_FALLO_CHAT}
        yield json.dumps(final, ensure_ascii=False) + "\n"
    finally:
        # Si el navegador se fue, el turno termina igual: cancelarlo podría dejar suelto el servidor MCP.
        turno.add_done_callback(lambda t: t.cancelled() or t.exception())


def montar_web(
    app: FastAPI, repo: Repositorio, gestor: GestorSesiones, telegram: EstadoTelegram | None = None,
    google: ConfigGoogle | None = None, enviar_correo: Enviar | None = None,
    demo: Demo | None = None,
) -> None:
    """Añade a `app` la interfaz web: página, archivos estáticos, `/api/*` y cabeceras."""
    ctx = Contexto(
        repo, gestor,
        LimitadorVentana(INTENTOS_ACCESO, VENTANA_SEGUNDOS),
        LimitadorVentana(MENSAJES_CHAT, VENTANA_SEGUNDOS),
        telegram or EstadoTelegram(),
    )
    router = APIRouter(prefix="/api")
    _rutas_sesion(router, ctx)
    montar_acceso(router, ctx, google or ConfigGoogle(), _poner_cookie, _limitar_acceso(ctx))
    _ruta_opciones(router)
    _rutas_datos(router, ctx)
    _rutas_cargas_y_nutricion(router, ctx)
    _rutas_telegram(router, ctx)
    montar_extra(router, ctx, _dependencia_sesion(ctx))
    pases = Pases()
    montar_admin(router, repo, _dependencia_sesion(ctx), gestor, pases)
    montar_socio(router, repo, _dependencia_sesion(ctx), pases)
    montar_recuperar(router, ctx, enviar_correo, _limitar_acceso(ctx))
    _rutas_chat(router, ctx)
    if demo is not None:
        montar_demo(router, repo, gestor, demo, _poner_cookie)
    app.include_router(router)
    registrar_manejadores(app)
    aplicar_cabeceras(app)
    if demo is not None:
        app.add_middleware(PuertaDemo, demo=demo)  # la última: se ejecuta antes que todo lo demás
    app.mount("/static", StaticFiles(directory=DIRECTORIO_ESTATICO), name="static")

    @app.get("/", include_in_schema=False)
    def landing() -> FileResponse:
        return FileResponse(DIRECTORIO_ESTATICO / "landing.html")

    @app.get("/app", include_in_schema=False)
    def aplicacion() -> FileResponse:
        return FileResponse(DIRECTORIO_ESTATICO / "index.html")

    # PWA: el service worker se sirve desde la raíz para que su alcance cubra /app y /api.
    @app.get("/admin", include_in_schema=False)
    def panel_entrenador() -> FileResponse:
        return FileResponse(DIRECTORIO_ESTATICO / "admin.html")

    @app.get("/sw.js", include_in_schema=False)
    def service_worker() -> FileResponse:
        return FileResponse(
            DIRECTORIO_ESTATICO / "sw.js", media_type="text/javascript",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/manifest.webmanifest", include_in_schema=False)
    def manifiesto() -> FileResponse:
        return FileResponse(DIRECTORIO_ESTATICO / "manifest.webmanifest", media_type="application/manifest+json")
