"""Rutas del gimnasio: lo que ve el socio y lo que gestiona el panel (cada acción con su permiso).

Sin `from __future__ import annotations` (rutas en closures).
"""

from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from core.asistencia import VIGENCIA_SEGUNDOS, Asistencias, Pases, matriz_qr
from core.errors import NoEncontradoError, ReglaDeNegocioError
from core.gimnasio import Gimnasio
from core.models import DiaRutina
from core.repositorio import Repositorio
from mcp_server.services import GymService
from web.limitador import LimitadorVentana
from web.seguridad import exigir_csrf

CANJES_POR_MINUTO = 30

Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Corto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]


class MensajeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    texto: Texto


class PagoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan: Corto
    monto: float = Field(ge=0, le=100_000)
    meses: int = Field(ge=1, le=12)


class ClaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: Corto
    inicio: datetime
    cupo: int = Field(ge=1, le=100)


class PaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    codigo: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=12)]


class RutinaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dias: list[DiaRutina] = Field(min_length=1, max_length=7)


def montar_socio(router: APIRouter, repo: Repositorio, sesion_actual: Any, pases: Pases) -> None:
    """`/api/gimnasio/*`: siempre limitado al socio de la sesión."""
    gimnasio = Gimnasio(repo.ruta)
    Sesion = Annotated[Any, Depends(sesion_actual)]
    csrf = [Depends(exigir_csrf)]

    @router.get("/gimnasio")
    def ver(sesion: Sesion) -> dict[str, Any]:
        mensajes = gimnasio.mensajes(sesion.socio_id)
        return {
            "mensajes": mensajes,
            "sin_leer": sum(not m["leido"] for m in mensajes),
            "membresia": gimnasio.membresia(sesion.socio_id, date.today()),
            "clases": gimnasio.clases(sesion.socio_id),
            "entradas": Asistencias(repo.ruta).ultimas(sesion.socio_id),
        }

    @router.post("/gimnasio/pase", dependencies=csrf)
    def pase(sesion: Sesion) -> dict[str, Any]:
        """Pase de entrada de un solo uso: el código y su QR."""
        codigo = pases.emitir(sesion.socio_id)
        return {"codigo": codigo, "qr": matriz_qr(codigo), "segundos": VIGENCIA_SEGUNDOS}

    @router.post("/gimnasio/clases/{clase_id}/espera", dependencies=csrf)
    def esperar(clase_id: int, sesion: Sesion) -> dict[str, bool]:
        gimnasio.entrar_en_espera(clase_id, sesion.socio_id)
        return {"ok": True}

    @router.delete("/gimnasio/clases/{clase_id}/espera", dependencies=csrf)
    def dejar_espera(clase_id: int, sesion: Sesion) -> dict[str, bool]:
        gimnasio.salir_de_espera(clase_id, sesion.socio_id)
        return {"ok": True}

    @router.post("/gimnasio/mensajes/leidos", dependencies=csrf)
    def leidos(sesion: Sesion) -> dict[str, bool]:
        gimnasio.marcar_leidos(sesion.socio_id)
        return {"ok": True}

    @router.post("/gimnasio/clases/{clase_id}/reserva", dependencies=csrf)
    def reservar(clase_id: int, sesion: Sesion) -> dict[str, bool]:
        gimnasio.reservar(clase_id, sesion.socio_id)
        return {"ok": True}

    @router.delete("/gimnasio/clases/{clase_id}/reserva", dependencies=csrf)
    def cancelar(clase_id: int, sesion: Sesion) -> dict[str, bool]:
        gimnasio.cancelar(clase_id, sesion.socio_id)
        return {"ok": True}


def montar_panel(
    router: APIRouter, repo: Repositorio, con: Callable[..., Any],
    objetivo: Callable[..., Any], anotar: Callable[[Any, str], None], pases: Pases,
) -> None:
    """Rutas `/api/admin/*` del gimnasio. Los ayudantes de permisos vienen de `web.admin`."""
    gimnasio = Gimnasio(repo.ruta)
    csrf = [Depends(exigir_csrf)]

    def existe(socio_id: int) -> Any:
        socio = repo.obtener_socio(socio_id)
        if socio is None:
            raise NoEncontradoError("No existe ese socio.")
        return socio

    @router.get("/admin/socios/{socio_id}/gimnasio", dependencies=[con("socios.ver")])
    def ficha(socio_id: int) -> dict[str, Any]:
        existe(socio_id)
        return {
            "membresia": gimnasio.membresia(socio_id, date.today()),
            "pagos": gimnasio.pagos(socio_id),
            "mensajes": gimnasio.mensajes(socio_id),
        }

    # ------------------------------------------------------------ rutina a mano

    @router.get("/admin/socios/{socio_id}/ejercicios", dependencies=[con("rutinas.asignar")])
    def ejercicios(socio_id: int) -> dict[str, Any]:
        """Solo los ejercicios que ese socio puede hacer (equipo y nivel)."""
        socio = existe(socio_id)
        equipo = {e.value for e in socio.equipo} | {"peso_corporal"}
        return {
            "dias": [d.value for d in socio.dias_disponibles],
            "ejercicios": [
                e.model_dump(mode="json") for e in repo.listar_ejercicios()
                if e.equipo.value in equipo and e.nivel.rango <= socio.nivel.rango
            ],
        }

    @router.put("/admin/socios/{socio_id}/rutina", dependencies=csrf)
    def asignar_rutina(socio_id: int, datos: RutinaIn, actor: Any = con("rutinas.asignar")) -> dict[str, bool]:
        objetivo(actor, socio_id, propio=True)
        GymService(repo).guardar_rutina(socio_id, datos.dias)  # valida equipo, nivel y días
        anotar(actor, f"Asignó una rutina al socio #{socio_id}")
        return {"ok": True}

    # ----------------------------------------------------------------- mensajes

    @router.post("/admin/socios/{socio_id}/mensajes", dependencies=csrf)
    def mensaje(socio_id: int, datos: MensajeIn, actor: Any = con("mensajes.enviar")) -> dict[str, bool]:
        existe(socio_id)
        gimnasio.enviar_mensaje(socio_id, actor.nombre, datos.texto)
        anotar(actor, f"Envió un mensaje al socio #{socio_id}")
        return {"ok": True}

    # ------------------------------------------------------------------- pagos

    @router.post("/admin/socios/{socio_id}/pagos", dependencies=csrf)
    def pago(socio_id: int, datos: PagoIn, actor: Any = con("pagos.gestionar")) -> dict[str, str]:
        existe(socio_id)
        hasta = gimnasio.registrar_pago(socio_id, datos.plan, datos.monto, datos.meses, actor.nombre, date.today())
        anotar(actor, f"Registró un pago del socio #{socio_id}: {datos.plan}, {datos.monto:.2f}, hasta {hasta}")
        return {"hasta": hasta}

    # -------------------------------------------------------------- asistencia

    canjes = LimitadorVentana(CANJES_POR_MINUTO, 60)

    @router.get("/admin/asistencia", dependencies=[con("asistencia.registrar")])
    def entradas() -> dict[str, Any]:
        return {"entradas": Asistencias(repo.ruta).del_dia(date.today())}

    @router.post("/admin/asistencia", dependencies=csrf)
    def entrada(datos: PaseIn, actor: Any = con("asistencia.registrar")) -> dict[str, Any]:
        """Canjea un pase. La membresía vencida se avisa; decide quien está en la recepción."""
        if not canjes.permitir(str(actor.socio_id)):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Demasiados intentos. Espera un minuto.")
        socio_id = pases.canjear(datos.codigo)
        socio = repo.obtener_socio(socio_id) if socio_id is not None else None
        if socio is None:
            raise ReglaDeNegocioError("El pase no es válido o ya venció. Pide al socio que genere otro.")
        nueva, hora = Asistencias(repo.ruta).registrar(socio.id, datetime.now(), actor.nombre)
        return {
            "nombre": socio.nombre, "nueva": nueva, "hora": hora,
            "membresia": gimnasio.membresia(socio.id, date.today())["estado"],
        }

    # ------------------------------------------------------------------ clases

    @router.get("/admin/clases", dependencies=[con("clases.gestionar")])
    def clases() -> dict[str, Any]:
        return {"clases": [{**c, "inscritos": gimnasio.inscritos(c["id"])} for c in gimnasio.clases()]}

    @router.post("/admin/clases", dependencies=csrf, status_code=201)
    def crear_clase(datos: ClaseIn, actor: Any = con("clases.gestionar")) -> dict[str, bool]:
        gimnasio.crear_clase(datos.nombre, datos.inicio.replace(tzinfo=None), datos.cupo)
        anotar(actor, f"Creó la clase «{datos.nombre}»")
        return {"ok": True}

    @router.delete("/admin/clases/{clase_id}", dependencies=csrf)
    def borrar_clase(clase_id: int, actor: Any = con("clases.gestionar")) -> dict[str, bool]:
        gimnasio.borrar_clase(clase_id)
        anotar(actor, f"Borró la clase #{clase_id}")
        return {"ok": True}
