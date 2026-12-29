"""Modo demostración: el dueño recorre toda la app con datos inventados y sin salir de su cuenta.

Es una segunda aplicación con su propia base. `PuertaDemo` le entrega las peticiones que llevan la
cookie de demostración y sustituye la cookie de sesión, así que la demostración nunca ve la sesión
real ni la base real. Si la demostración vence, se responde 401: jamás se pasa a los datos reales,
ni siquiera cuando la cookie ya se borró, porque sus páginas se identifican con `CABECERA_DEMO`.

Sin `from __future__ import annotations` (rutas en closures).
"""

import asyncio
import shutil
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from core.datos_demo import CUENTAS, necesita_sembrar, sembrar
from core.errors import ReglaDeNegocioError
from core.permisos import ROL_ADMIN
from core.repositorio import Repositorio
from web.seguridad import CABECERAS_SEGURAS, exigir_csrf

COOKIE_DEMO = "gc_demo"
COOKIE_SESION = "gc_sesion"
CABECERA_DEMO = "x-gymcoach-demo"
RUTAS_CUENTA = ("/api/salir", "/api/entrar", "/api/registro", "/api/google", "/api/recuperar", "/api/restablecer")
MENSAJE_VENCIDA = "La demostración terminó. Vuelve a entrar desde el panel."
MENSAJE_CUENTA = "Sal de la demostración para hacer eso."


class RolDemoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rol: Literal["admin", "entrenador", "socio"]


class Demo:
    """Aplicación de demostración; se crea la primera vez que alguien entra."""

    def __init__(self, carpeta: Path, crear_app: Callable[[Repositorio], FastAPI]) -> None:
        self._ruta = carpeta / "demo.db"
        self._crear_app = crear_app
        self._bloqueo = asyncio.Lock()
        self._ciclo: AbstractAsyncContextManager[Any] | None = None
        self.app: FastAPI | None = None

    async def _abrir(self) -> FastAPI:
        async with self._bloqueo:
            if self.app is None:
                if await asyncio.to_thread(necesita_sembrar, self._ruta):
                    await asyncio.to_thread(self._sembrar)
                app = self._crear_app(Repositorio(self._ruta))
                self._ciclo = app.router.lifespan_context(app)
                await self._ciclo.__aenter__()
                self.app = app
            return self.app

    def _sembrar(self) -> None:
        """Rehace la base de ejemplo. Solo toca los archivos propios de la demostración."""
        try:
            self._ruta.unlink(missing_ok=True)
        except PermissionError as error:
            raise ReglaDeNegocioError("La demostración está en uso. Inténtalo en unos segundos.") from error
        shutil.rmtree(self._ruta.parent / "fotos", ignore_errors=True)
        sembrar(self._ruta)

    async def entrar(self, rol: str) -> str:
        """Abre una sesión de demostración con ese rol y devuelve su token."""
        app = await self._abrir()
        cuenta = Repositorio(self._ruta).cuenta_por_correo(CUENTAS[rol])
        if cuenta is None:
            raise ReglaDeNegocioError("Los datos de ejemplo cambiaron. Reinicia la demostración.")
        return await app.state.gestor.crear(cuenta.socio_id)

    async def rol_de(self, token: str | None) -> str | None:
        """Rol de una sesión de demostración vigente, o `None`."""
        sesion = await self.app.state.gestor.obtener(token) if self.app and token else None
        return Repositorio(self._ruta).rol_de(sesion.socio_id) if sesion else None

    async def salir(self, token: str | None) -> None:
        """Cierra una sesión de demostración."""
        if self.app and token:
            await self.app.state.gestor.cerrar(token)

    async def reiniciar(self) -> None:
        """Vuelve a los datos de ejemplo originales."""
        await self.cerrar()
        async with self._bloqueo:
            await asyncio.to_thread(self._sembrar)

    async def cerrar(self) -> None:
        """Cierra la aplicación de demostración y sus chats."""
        async with self._bloqueo:
            ciclo, self._ciclo, self.app = self._ciclo, None, None
            if ciclo is not None:
                await ciclo.__aexit__(None, None, None)


def _cookie_demo(scope: Scope) -> str | None:
    """Con el mismo lector que el resto de la app: `SimpleCookie` descarta todo si una cookie ajena
    tiene un formato raro, y la petición acabaría en los datos reales."""
    return Request(scope).cookies.get(COOKIE_DEMO)


class PuertaDemo:
    """Middleware ASGI que separa las peticiones de demostración de las reales."""

    def __init__(self, app: ASGIApp, demo: Demo) -> None:
        self._app = app
        self._demo = demo

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Reparte la petición."""
        ruta = scope.get("path", "")
        if scope["type"] != "http" or not ruta.startswith("/api/") or ruta.startswith("/api/demo/"):
            return await self._app(scope, receive, send)
        token = _cookie_demo(scope)
        if token is None and CABECERA_DEMO not in Request(scope).headers:
            return await self._app(scope, receive, send)
        cabeceras = {**CABECERAS_SEGURAS, "Cache-Control": "no-store"}
        destino = self._demo.app
        vigente = destino is not None and await self._demo.rol_de(token) is not None
        if ruta.startswith(RUTAS_CUENTA):
            if not vigente:  # cookie vieja: no debe impedir entrar en la cuenta
                return await self._app(scope, receive, send)
            respuesta = JSONResponse({"detail": MENSAJE_CUENTA}, status.HTTP_409_CONFLICT, cabeceras)
            return await respuesta(scope, receive, send)
        if destino is None or not vigente:
            respuesta = JSONResponse({"detail": MENSAJE_VENCIDA}, status.HTTP_401_UNAUTHORIZED, cabeceras)
            respuesta.delete_cookie(COOKIE_DEMO, path="/")
            return await respuesta(scope, receive, send)

        async def sin_cookies(mensaje: Message) -> None:
            if mensaje["type"] == "http.response.start":
                propias = [(k, v) for k, v in mensaje["headers"] if k.lower() != b"set-cookie"]
                mensaje["headers"] = [*propias, (CABECERA_DEMO.encode(), b"1")]  # el modo sin conexión no la guarda
            await send(mensaje)

        otras = [(k, v) for k, v in scope["headers"] if k != b"cookie"]
        sesion = (b"cookie", f"{COOKIE_SESION}={token}".encode("latin-1"))
        await destino({**scope, "headers": [*otras, sesion]}, receive, sin_cookies)
        return None


def montar_demo(router: APIRouter, repo: Repositorio, gestor: Any, demo: Demo, poner_cookie: Any) -> None:
    """`/api/demo/*`: solo la cuenta con rol admin puede entrar."""
    csrf = Depends(exigir_csrf)

    async def permitido(request: Request) -> str | None:
        """Rol de demostración actual, o `None` si es el dueño fuera de ella. Si no es el dueño, 403."""
        actual = await demo.rol_de(request.cookies.get(COOKIE_DEMO))
        if actual:
            return actual
        sesion = await gestor.obtener(request.cookies.get(COOKIE_SESION))
        if sesion is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesión no iniciada o expirada.")
        if repo.rol_de(sesion.socio_id) != ROL_ADMIN:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Solo el dueño puede abrir la demostración.")
        return None

    Permitido = Annotated[str | None, Depends(permitido)]

    @router.get("/demo/estado")
    async def estado(request: Request) -> dict[str, Any]:
        rol = await demo.rol_de(request.cookies.get(COOKIE_DEMO))
        return {"activa": rol is not None, "rol": rol}

    @router.post("/demo/entrar", dependencies=[csrf])
    async def entrar(datos: RolDemoIn, request: Request, response: Response, _: Permitido) -> dict[str, str]:
        nuevo = await demo.entrar(datos.rol)
        await demo.salir(request.cookies.get(COOKIE_DEMO))
        poner_cookie(response, request, nuevo, COOKIE_DEMO)
        return {"rol": datos.rol}

    @router.post("/demo/reiniciar", dependencies=[csrf])
    async def reiniciar(request: Request, response: Response, actual: Permitido) -> dict[str, str]:
        rol = actual or ROL_ADMIN
        await demo.reiniciar()
        poner_cookie(response, request, await demo.entrar(rol), COOKIE_DEMO)
        return {"rol": rol}

    @router.post("/demo/salir", dependencies=[csrf])
    async def salir(request: Request, response: Response) -> dict[str, bool]:
        await demo.salir(request.cookies.get(COOKIE_DEMO))
        response.delete_cookie(COOKIE_DEMO, path="/")
        return {"ok": True}
