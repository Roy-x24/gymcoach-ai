"""Rutas HTTP de la interfaz web: sesión, chat, rutina, progreso, cargas, nutrición y Telegram.

El `socio_id` **nunca** viene del cliente: sale de la sesión (cookie). Los datos
se leen y escriben con `GymService` en modo `scope`, la misma autorización que
aplica el servidor MCP.

Este módulo NO usa `from __future__ import annotations`: las rutas se definen
dentro de funciones (closures) y FastAPI necesita las anotaciones ya evaluadas.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, StringConstraints

from agent.llm.base import LLMError
from agent.policy import MAX_ENTRADA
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
    Sexo,
    Socio,
    SocioId,
    SocioIn,
)
from core.planner import construir_rutina
from core.repositorio import Repositorio
from mcp_server.services import GymService
from telegram_bot.vinculos import VIGENCIA_SEGUNDOS, CodigosVinculo
from web.admin import montar_admin
from web.limitador import LimitadorVentana
from web.rutas_extra import montar_extra
from web.seguridad import aplicar_cabeceras, exigir_csrf
from web.sesiones import TTL_SEGUNDOS, GestorSesiones, SesionWeb

COOKIE = "gc_sesion"
DIRECTORIO_ESTATICO = Path(__file__).resolve().parent / "static"
INTENTOS_ACCESO, MENSAJES_CHAT, VENTANA_SEGUNDOS = 10, 20, 60
LIMITE_PROGRESO_WEB = 365
CODIGO_422 = 422  # contenido no procesable (la constante de starlette cambió de nombre)
MENSAJE_ACCESO = "Demasiados intentos. Espera un minuto e inténtalo de nuevo."
MENSAJE_CHAT = "Estás escribiendo muy rápido. Espera unos segundos."
MENSAJE_SIN_SESION = "Sesión no iniciada o expirada."
MENSAJE_ID = "No encontré ese ID de socio."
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


class EntrarIn(BaseModel):
    """Cuerpo de `POST /api/entrar`."""

    model_config = ConfigDict(extra="forbid")

    socio_id: SocioId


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


def _poner_cookie(response: Response, request: Request, token: str) -> None:
    """Cookie de sesión: HttpOnly, SameSite=Strict y Secure si la petición es HTTPS."""
    response.set_cookie(
        COOKIE, token, max_age=TTL_SEGUNDOS, httponly=True, samesite="strict",
        secure=request.url.scheme == "https", path="/",
    )


# --------------------------------------------------------------------------- #
# Rutas
# --------------------------------------------------------------------------- #


def _rutas_sesion(router: APIRouter, ctx: Contexto) -> None:
    """Registro, entrada, salida y perfil."""
    limitar, actual = _limitar_acceso(ctx), _dependencia_sesion(ctx)
    anti_csrf = [Depends(exigir_csrf)]

    @router.post("/registro", dependencies=[*anti_csrf, Depends(limitar)], status_code=201)
    async def registro(datos: SocioIn, request: Request, response: Response) -> dict[str, Any]:
        # El chat de Telegram solo se vincula con un código del bot, nunca desde un formulario.
        perfil = GymService(ctx.repo).crear_socio(datos.model_copy(update={"telegram_chat_id": None}))
        _poner_cookie(response, request, await ctx.gestor.crear(perfil["id"]))
        return perfil

    @router.post("/entrar", dependencies=[*anti_csrf, Depends(limitar)])
    async def entrar(datos: EntrarIn, request: Request, response: Response) -> dict[str, Any]:
        socio = ctx.repo.obtener_socio(datos.socio_id)
        if socio is None:
            raise NoEncontradoError(MENSAJE_ID)
        _poner_cookie(response, request, await ctx.gestor.crear(socio.id))
        return socio.model_dump(mode="json")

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
        return ctx.servicio(sesion).obtener_socio(sesion.socio_id)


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
    def nutricion(sesion: Sesion, sexo: Sexo = Sexo.NO_INDICAR) -> dict[str, Any]:
        return ctx.servicio(sesion).estimar_nutricion(sesion.socio_id, sexo)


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
    async def chat(datos: ChatIn, sesion: Annotated[SesionWeb, Depends(actual)]) -> dict[str, str]:
        if not ctx.chat.permitir(sesion.token):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, MENSAJE_CHAT)
        return {"respuesta": await ctx.gestor.responder(sesion, datos.mensaje)}


def montar_web(
    app: FastAPI, repo: Repositorio, gestor: GestorSesiones, telegram: EstadoTelegram | None = None,
    admin_clave: str = "",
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
    _ruta_opciones(router)
    _rutas_datos(router, ctx)
    _rutas_cargas_y_nutricion(router, ctx)
    _rutas_telegram(router, ctx)
    montar_extra(router, ctx, _dependencia_sesion(ctx))
    montar_admin(router, repo, admin_clave)
    _rutas_chat(router, ctx)
    app.include_router(router)
    registrar_manejadores(app)
    aplicar_cabeceras(app)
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
