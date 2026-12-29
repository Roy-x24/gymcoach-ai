"""Cabeceras de seguridad y protección anti-CSRF de la interfaz web."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Request, Response, status

CABECERA_CSRF = "X-Requested-With"
VALOR_CSRF = "gymcoach"

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self' data:; font-src 'self'; manifest-src 'self'; worker-src 'self'; "
    "base-uri 'none'; form-action 'self'; "
    "frame-ancestors 'none'"
)
CABECERAS_SEGURAS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(self), microphone=(self), geolocation=()",
}
PREFIJO_API = "/api/"


def exigir_csrf(x_requested_with: Annotated[str | None, Header()] = None) -> None:
    """Dependencia para los `POST`: exige la cabecera personalizada.

    Un formulario o una página de otro origen no puede enviar esta cabecera sin
    un preflight CORS (que no habilitamos); junto con `SameSite=Strict` basta
    para impedir peticiones falsificadas.
    """
    if x_requested_with != VALOR_CSRF:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Petición no permitida.")


def aplicar_cabeceras(app: FastAPI) -> None:
    """Añade las cabeceras de seguridad a todas las respuestas (y `no-store` a `/api/`)."""

    @app.middleware("http")
    async def _cabeceras(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        respuesta = await call_next(request)
        respuesta.headers.update(CABECERAS_SEGURAS)
        if request.url.path.startswith(PREFIJO_API):
            respuesta.headers["Cache-Control"] = "no-store"
        elif "cache-control" not in respuesta.headers:
            # Los estáticos se revalidan siempre (ETag → 304): así una actualización se ve de inmediato.
            respuesta.headers["Cache-Control"] = "no-cache"
        return respuesta
