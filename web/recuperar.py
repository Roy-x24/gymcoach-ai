"""Recuperar la contraseña con un código de un solo uso enviado por correo (SMTP).

Seguridad:
- La respuesta es la misma exista o no la cuenta, y el correo se envía en segundo plano.
- El código dura 15 minutos, admite 5 intentos y solo se guarda su hash, en memoria.
- Al cambiar la contraseña se cierran las sesiones abiertas de esa cuenta.

Sin `from __future__ import annotations` (rutas en closures).
"""

import hashlib
import hmac
import logging
import secrets
import smtplib
import ssl
import time
from collections.abc import Callable
from email.message import EmailMessage
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, ConfigDict, StringConstraints

from core.cuentas import Clave, Correo, cifrar
from core.errors import ConfiguracionError, ReglaDeNegocioError
from web.seguridad import exigir_csrf

LOG = logging.getLogger("gymcoach.recuperar")
VIGENCIA = 15 * 60
INTENTOS = 5
MENSAJE_SIN_CORREO = (
    "Este gimnasio aún no tiene correo configurado. Pide a la recepción que te cambie la contraseña."
)
MENSAJE_CODIGO = "El código no es válido o ya caducó. Pide uno nuevo."

Enviar = Callable[[str, str, str], None]


def enviador_smtp(host: str, puerto: int, usuario: str, clave: str, remitente: str) -> Enviar | None:
    """Función que envía un correo con STARTTLS, o `None` si SMTP no está configurado."""
    if not (host and usuario and clave):
        return None

    def enviar(destino: str, asunto: str, cuerpo: str) -> None:
        mensaje = EmailMessage()
        mensaje["From"], mensaje["To"], mensaje["Subject"] = remitente or usuario, destino, asunto
        mensaje.set_content(cuerpo)
        try:
            with smtplib.SMTP(host, puerto, timeout=20) as servidor:
                servidor.starttls(context=ssl.create_default_context())
                servidor.login(usuario, clave)
                servidor.send_message(mensaje)
        except (OSError, smtplib.SMTPException):
            LOG.exception("No se pudo enviar el correo de recuperación")

    return enviar


class PedirIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correo: Correo


class RestablecerIn(PedirIn):
    codigo: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{8}$")]
    clave: Clave


def _hash(codigo: str) -> str:
    return hashlib.sha256(codigo.encode()).hexdigest()


def montar_recuperar(router: APIRouter, ctx: Any, enviar: Enviar | None, limitar: Any) -> None:
    """Registra `/api/recuperar` y `/api/restablecer`."""
    protegido = [Depends(exigir_csrf), Depends(limitar)]
    codigos: dict[str, list[Any]] = {}  # correo -> [hash, caduca, intentos restantes]

    @router.post("/recuperar", dependencies=protegido)
    def pedir(datos: PedirIn, tareas: BackgroundTasks) -> dict[str, str]:
        if enviar is None:
            raise ConfiguracionError(MENSAJE_SIN_CORREO)
        if ctx.repo.cuenta_por_correo(datos.correo):
            codigo = f"{secrets.randbelow(10**8):08d}"
            codigos[datos.correo] = [_hash(codigo), time.monotonic() + VIGENCIA, INTENTOS]
            tareas.add_task(
                enviar, datos.correo, "Tu código de GymCoach",
                f"Tu código para cambiar la contraseña es {codigo}. Vale 15 minutos.\n"
                "Si no lo pediste, ignora este mensaje.",
            )
        return {"mensaje": "Si ese correo tiene cuenta, te enviamos un código."}

    @router.post("/restablecer", dependencies=protegido)
    async def restablecer(datos: RestablecerIn) -> dict[str, bool]:
        guardado = codigos.get(datos.correo)
        if guardado is None or guardado[1] < time.monotonic() or guardado[2] <= 0:
            raise ReglaDeNegocioError(MENSAJE_CODIGO)
        guardado[2] -= 1
        cuenta = ctx.repo.cuenta_por_correo(datos.correo)
        if cuenta is None or not hmac.compare_digest(guardado[0], _hash(datos.codigo)):
            raise ReglaDeNegocioError(MENSAJE_CODIGO)
        del codigos[datos.correo]
        ctx.repo.guardar_cuenta(cuenta.socio_id, cuenta.correo, cifrar(datos.clave))
        await ctx.gestor.cerrar_de(cuenta.socio_id)
        return {"ok": True}
