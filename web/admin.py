"""Panel de entrenador: acceso con clave propia (`ADMIN_PASSWORD`) y consultas de solo lectura.

Seguridad:
- Sin `ADMIN_PASSWORD` en `.env` el panel queda deshabilitado (falla cerrado, 503).
- La clave se compara en tiempo constante y los intentos se limitan por IP.
- Sesión aparte de la de los socios: cookie `gc_admin` (HttpOnly, SameSite=Strict) que solo
  viaja a `/api/admin`, y expira a los 30 minutos de inactividad.
- Es de solo lectura y no expone el chat de Telegram ni datos de acceso.

Sin `from __future__ import annotations` (rutas en closures).
"""

import hmac
import secrets
import time
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, StringConstraints

from core import panel
from core.errors import ConfiguracionError, NoEncontradoError
from core.repositorio import Repositorio
from mcp_server.services import GymService
from web.limitador import LimitadorVentana
from web.seguridad import exigir_csrf

COOKIE_ADMIN = "gc_admin"
RUTA_COOKIE = "/api/admin"
TTL_ADMIN = 30 * 60
INTENTOS_ADMIN = 5
MENSAJE_SIN_CLAVE = "El panel de entrenador no está configurado. Define ADMIN_PASSWORD en .env y reinicia el servidor."
MENSAJE_CLAVE = "Clave incorrecta."
MENSAJE_SESION = "Sesión de entrenador no iniciada o expirada."
REGISTROS_DETALLE = 30


class EntrarAdminIn(BaseModel):
    """Cuerpo de `POST /api/admin/entrar`."""

    model_config = ConfigDict(extra="forbid")

    clave: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class SesionesAdmin:
    """Tokens de sesión del panel, en memoria."""

    def __init__(self, reloj: Any = time.monotonic) -> None:
        """Crea el almacén (reloj inyectable en pruebas)."""
        self._reloj = reloj
        self._tokens: dict[str, float] = {}

    def crear(self) -> str:
        """Emite un token nuevo."""
        ahora = self._reloj()
        self._tokens = {t: u for t, u in self._tokens.items() if ahora - u <= TTL_ADMIN}
        token = secrets.token_urlsafe(32)
        self._tokens[token] = ahora
        return token

    def valida(self, token: str | None) -> bool:
        """Comprueba el token y renueva su uso."""
        ultimo = self._tokens.get(token or "")
        if ultimo is None:
            return False
        ahora = self._reloj()
        if ahora - ultimo > TTL_ADMIN:
            del self._tokens[token or ""]
            return False
        self._tokens[token or ""] = ahora
        return True

    def cerrar(self, token: str | None) -> None:
        """Invalida el token."""
        self._tokens.pop(token or "", None)


def montar_admin(router: APIRouter, repo: Repositorio, clave: str) -> SesionesAdmin:
    """Registra `/api/admin/*`. Devuelve el almacén de sesiones (para pruebas)."""
    sesiones = SesionesAdmin()
    intentos = LimitadorVentana(INTENTOS_ADMIN, 60)

    def exigir_admin(request: Request) -> None:
        if not clave:
            raise ConfiguracionError(MENSAJE_SIN_CLAVE)
        if not sesiones.valida(request.cookies.get(COOKIE_ADMIN)):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, MENSAJE_SESION)

    admin = [Depends(exigir_admin)]

    @router.post("/admin/entrar", dependencies=[Depends(exigir_csrf)])
    def entrar(datos: EntrarAdminIn, request: Request, response: Response) -> dict[str, bool]:
        if not clave:
            raise ConfiguracionError(MENSAJE_SIN_CLAVE)
        cliente = request.client.host if request.client else "desconocido"
        if not intentos.permitir(cliente):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Demasiados intentos. Espera un minuto.")
        if not hmac.compare_digest(datos.clave.encode(), clave.encode()):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, MENSAJE_CLAVE)
        response.set_cookie(
            COOKIE_ADMIN, sesiones.crear(), max_age=TTL_ADMIN, httponly=True, samesite="strict",
            secure=request.url.scheme == "https", path=RUTA_COOKIE,
        )
        return {"ok": True}

    @router.post("/admin/salir", dependencies=[Depends(exigir_csrf)])
    def salir(request: Request, response: Response) -> dict[str, bool]:
        sesiones.cerrar(request.cookies.get(COOKIE_ADMIN))
        response.delete_cookie(COOKIE_ADMIN, path=RUTA_COOKIE)
        return {"ok": True}

    @router.get("/admin/estado")
    def estado(request: Request) -> dict[str, bool]:
        return {"configurado": bool(clave), "sesion": bool(clave) and sesiones.valida(request.cookies.get(COOKIE_ADMIN))}

    @router.get("/admin/resumen", dependencies=admin)
    def resumen() -> dict[str, Any]:
        return panel.resumen(repo, date.today()).model_dump(mode="json")

    @router.get("/admin/socios", dependencies=admin)
    def socios() -> dict[str, Any]:
        return {"socios": [f.model_dump(mode="json") for f in panel.filas(repo, date.today())]}

    @router.get("/admin/socios/{socio_id}", dependencies=admin)
    def detalle(socio_id: int) -> dict[str, Any]:
        socio = repo.obtener_socio(socio_id)
        if socio is None:
            raise NoEncontradoError("No existe ese socio.")
        servicio = GymService(repo)  # sin scope: el entrenador ve a todos, solo lectura
        perfil = socio.model_dump(mode="json", exclude={"telegram_chat_id"})
        return {
            "fila": panel.fila_de(repo, socio, date.today()).model_dump(mode="json"),
            "perfil": perfil,
            "rutina": servicio.obtener_rutina(socio_id)["dias"],
            "registros": [r.model_dump(mode="json") for r in repo.listar_progreso(socio_id, None, None, REGISTROS_DETALLE)],
            "records": [
                {"nombre": e["nombre"], "record": e["records"]["carga"] or e["records"]["repeticiones"]}
                for e in servicio.consultar_cargas(socio_id)["ejercicios"] if e["sesiones"]
            ][:8],
        }

    return sesiones
