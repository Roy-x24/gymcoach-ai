"""Registro e inicio de sesión: correo y contraseña, o «Continuar con Google» (OpenID Connect).

Seguridad:
- Contraseñas con scrypt; el mismo mensaje y coste si el correo no existe o la clave falla.
- Límite de intentos por IP y anti-CSRF en los POST.
- Google: flujo de código con `state`, `nonce` y PKCE. El `id_token` se recibe directamente
  del endpoint de tokens de Google por TLS y se comprueban emisor, audiencia, caducidad,
  `nonce` y `email_verified`.
- Una cuenta creada con contraseña NO se enlaza sola con Google (evita que alguien registre
  antes el correo de otra persona y se quede con acceso a su cuenta).

Sin `from __future__ import annotations` (rutas en closures).
"""

import base64
import hashlib
import json
import secrets
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, StringConstraints
from typing import Annotated

from core.cuentas import Clave, Correo, cifrar, verificar
from core.errors import ConfiguracionError, ReglaDeNegocioError
from core.models import SocioIn
from mcp_server.services import GymService
from web.seguridad import exigir_csrf

URL_AUTORIZAR = "https://accounts.google.com/o/oauth2/v2/auth"
URL_TOKEN = "https://oauth2.googleapis.com/token"  # noqa: S105 - es una dirección, no un secreto
EMISORES = {"https://accounts.google.com", "accounts.google.com"}
COOKIE_ESTADO = "gc_google"
COOKIE_PENDIENTE = "gc_google_nuevo"
VIGENCIA_PASO = 10 * 60
MAX_PENDIENTES = 500
MENSAJE_CREDENCIALES = "Correo o contraseña incorrectos."
MENSAJE_CORREO_USADO = "Ya existe una cuenta con ese correo. Entra con ella."
MENSAJE_SIN_GOOGLE = "El acceso con Google no está configurado en este servidor."
MENSAJE_PENDIENTE = "El registro con Google caducó. Vuelve a pulsar «Continuar con Google»."


class EntrarIn(BaseModel):
    """Cuerpo de `POST /api/entrar`."""

    model_config = ConfigDict(extra="forbid")

    correo: Correo
    clave: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class RegistroIn(SocioIn):
    """Cuerpo de `POST /api/registro`: perfil más credenciales."""

    correo: Correo
    clave: Clave


@dataclass(frozen=True)
class ConfigGoogle:
    """Credenciales OAuth del proyecto de Google Cloud."""

    client_id: str = ""
    client_secret: str = ""

    @property
    def activo(self) -> bool:
        return bool(self.client_id and self.client_secret)


class Almacen:
    """Datos temporales de un solo uso con caducidad (en memoria)."""

    def __init__(self, reloj: Any = time.monotonic) -> None:
        self._reloj = reloj
        self._datos: dict[str, tuple[float, dict[str, str]]] = {}

    def guardar(self, datos: dict[str, str]) -> str:
        ahora = self._reloj()
        self._datos = {k: v for k, v in self._datos.items() if v[0] > ahora}
        while len(self._datos) >= MAX_PENDIENTES:
            del self._datos[next(iter(self._datos))]
        clave = secrets.token_urlsafe(32)
        self._datos[clave] = (ahora + VIGENCIA_PASO, datos)
        return clave

    def leer(self, clave: str | None, *, consumir: bool = False) -> dict[str, str] | None:
        item = self._datos.get(clave or "")
        if item is None or item[0] <= self._reloj():
            return None
        if consumir:
            del self._datos[clave or ""]
        return item[1]


def leer_id_token(token: str, client_id: str, nonce: str, ahora: float | None = None) -> dict[str, Any]:
    """Decodifica y valida las afirmaciones del `id_token` recibido del endpoint de tokens."""
    try:
        cuerpo = token.split(".")[1]
        datos = json.loads(base64.urlsafe_b64decode(cuerpo + "=" * (-len(cuerpo) % 4)))
        valido = (
            datos["iss"] in EMISORES
            and datos["aud"] == client_id
            and float(datos["exp"]) > (ahora or time.time())
            and datos.get("nonce") == nonce
            and datos.get("email_verified") in (True, "true")
            and bool(datos["sub"]) and bool(datos["email"])
        )
    except (IndexError, KeyError, ValueError, TypeError):
        valido, datos = False, {}
    if not valido:
        raise ReglaDeNegocioError("Google no devolvió una identidad válida.")
    return datos


def canjear_codigo(config: ConfigGoogle, codigo: str, verificador: str, redirect: str) -> str:
    """Cambia el código de autorización por el `id_token` (servidor a servidor)."""
    try:
        r = httpx.post(URL_TOKEN, data={
            "code": codigo, "client_id": config.client_id, "client_secret": config.client_secret,
            "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verificador,
        }, timeout=15)
        r.raise_for_status()
        return str(r.json()["id_token"])
    except (httpx.HTTPError, KeyError, ValueError):
        raise ReglaDeNegocioError("No se pudo verificar el acceso con Google.") from None


def montar_acceso(router: APIRouter, ctx: Any, config: ConfigGoogle, poner_cookie: Any, limitar: Any) -> None:
    """Registra `/api/registro`, `/api/entrar` y `/api/google/*`."""
    protegido = [Depends(exigir_csrf), Depends(limitar)]
    estados, pendientes = Almacen(), Almacen()

    def crear_socio(datos: dict[str, Any]) -> dict[str, Any]:
        # El chat de Telegram solo se vincula con un código del bot, nunca desde un formulario.
        perfil = SocioIn.model_validate({**datos, "telegram_chat_id": None})
        return GymService(ctx.repo).crear_socio(perfil)

    @router.post("/registro", dependencies=protegido, status_code=201)
    async def registro(datos: RegistroIn, request: Request, response: Response) -> dict[str, Any]:
        if ctx.repo.cuenta_por_correo(datos.correo):
            raise ReglaDeNegocioError(MENSAJE_CORREO_USADO)
        perfil = crear_socio(datos.model_dump(exclude={"correo", "clave"}))
        ctx.repo.crear_cuenta(perfil["id"], datos.correo, clave_hash=cifrar(datos.clave))
        poner_cookie(response, request, await ctx.gestor.crear(perfil["id"]))
        return perfil

    @router.post("/entrar", dependencies=protegido)
    async def entrar(datos: EntrarIn, request: Request, response: Response) -> dict[str, Any]:
        cuenta = ctx.repo.cuenta_por_correo(datos.correo)
        if not verificar(datos.clave, cuenta.clave_hash if cuenta else None) or cuenta is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, MENSAJE_CREDENCIALES)
        socio = ctx.repo.obtener_socio(cuenta.socio_id)
        poner_cookie(response, request, await ctx.gestor.crear(cuenta.socio_id))
        return {**socio.model_dump(mode="json"), "rol": cuenta.rol, "permisos": sorted(ctx.repo.permisos_de(cuenta.socio_id))}

    # ------------------------------------------------------------------ Google

    def redirect_uri(request: Request) -> str:
        return str(request.base_url).rstrip("/") + "/api/google/callback"

    @router.get("/google/estado")
    def estado(request: Request) -> dict[str, Any]:
        pendiente = pendientes.leer(request.cookies.get(COOKIE_PENDIENTE))
        return {
            "activo": config.activo,
            "pendiente": {"nombre": pendiente["nombre"], "correo": pendiente["correo"]} if pendiente else None,
        }

    @router.get("/google/entrar", dependencies=[Depends(limitar)])
    def ir_a_google(request: Request) -> RedirectResponse:
        if not config.activo:
            raise ConfiguracionError(MENSAJE_SIN_GOOGLE)
        nonce, verificador = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        state = estados.guardar({"nonce": nonce, "verificador": verificador})
        reto = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
        consulta = urlencode({
            "client_id": config.client_id, "redirect_uri": redirect_uri(request), "response_type": "code",
            "scope": "openid email profile", "state": state, "nonce": nonce,
            "code_challenge": reto, "code_challenge_method": "S256", "prompt": "select_account",
        })
        respuesta = RedirectResponse(f"{URL_AUTORIZAR}?{consulta}", status_code=303)
        # Lax: la cookie debe volver cuando Google redirige a nuestra página.
        respuesta.set_cookie(COOKIE_ESTADO, state, max_age=VIGENCIA_PASO, httponly=True, samesite="lax", path="/api/google")
        return respuesta

    @router.get("/google/callback", dependencies=[Depends(limitar)])
    async def volver_de_google(request: Request, code: str = "", state: str = "") -> RedirectResponse:
        fallo = RedirectResponse("/app#google-error", status_code=303)
        if not config.activo or not code or not state or state != request.cookies.get(COOKIE_ESTADO):
            return fallo
        paso = estados.leer(state, consumir=True)
        if paso is None:
            return fallo
        try:
            token = canjear_codigo(config, code, paso["verificador"], redirect_uri(request))
            identidad = leer_id_token(token, config.client_id, paso["nonce"])
        except ReglaDeNegocioError:
            return fallo
        sub, correo = str(identidad["sub"]), str(identidad["email"]).lower()

        cuenta = ctx.repo.cuenta_por_google(sub)
        if cuenta is None:
            existente = ctx.repo.cuenta_por_correo(correo)
            if existente and (existente.clave_hash or existente.google_sub):
                return RedirectResponse("/app#google-correo-usado", status_code=303)
            if existente:  # cuenta preparada por el administrador, aún sin forma de entrar
                ctx.repo.enlazar_google(existente.socio_id, sub)
                cuenta = ctx.repo.cuenta_por_google(sub)

        if cuenta is not None:
            respuesta = RedirectResponse("/admin" if ctx.repo.permisos_de(cuenta.socio_id) else "/app", status_code=303)
            poner_cookie(respuesta, request, await ctx.gestor.crear(cuenta.socio_id))
        else:  # socio nuevo: falta completar el perfil
            respuesta = RedirectResponse("/app#completar", status_code=303)
            nombre = str(identidad.get("name") or "")[:80]
            respuesta.set_cookie(
                COOKIE_PENDIENTE, pendientes.guardar({"sub": sub, "correo": correo, "nombre": nombre}),
                max_age=VIGENCIA_PASO, httponly=True, samesite="lax", path="/api/google",
            )
        respuesta.delete_cookie(COOKIE_ESTADO, path="/api/google")
        return respuesta

    @router.post("/google/completar", dependencies=protegido, status_code=201)
    async def completar(datos: SocioIn, request: Request, response: Response) -> dict[str, Any]:
        token = request.cookies.get(COOKIE_PENDIENTE)
        pendiente = pendientes.leer(token)
        if pendiente is None:
            raise ReglaDeNegocioError(MENSAJE_PENDIENTE)
        if ctx.repo.cuenta_por_correo(pendiente["correo"]):
            raise ReglaDeNegocioError(MENSAJE_CORREO_USADO)
        pendientes.leer(token, consumir=True)
        perfil = crear_socio(datos.model_dump())
        ctx.repo.crear_cuenta(perfil["id"], pendiente["correo"], google_sub=pendiente["sub"])
        poner_cookie(response, request, await ctx.gestor.crear(perfil["id"]))
        response.delete_cookie(COOKIE_PENDIENTE, path="/api/google")
        return perfil
