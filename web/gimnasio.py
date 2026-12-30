"""Rutas del gimnasio: lo que ve el socio y lo que gestiona el panel (cada acción con su permiso).

Sin `from __future__ import annotations` (rutas en closures).
"""

from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from core.asistencia import Asistencias
from core.errors import NoEncontradoError
from core.gimnasio import Gimnasio
from core.models import DiaRutina
from core.repositorio import Repositorio
from mcp_server.services import GymService
from web.limitador import LimitadorVentana
from web.seguridad import exigir_csrf

MENSAJES_POR_HORA = 10
MENSAJE_LIMITE = "Enviaste varios mensajes seguidos. Espera un rato antes de escribir otro."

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
    semanas: int = Field(default=1, ge=1, le=12)


class EntradaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    socio_id: int = Field(ge=1)


class RutinaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dias: list[DiaRutina] = Field(min_length=1, max_length=7)


def montar_socio(router: APIRouter, repo: Repositorio, sesion_actual: Any) -> None:
    """`/api/gimnasio/*`: siempre limitado al socio de la sesión."""
    gimnasio, asistencias = Gimnasio(repo.ruta), Asistencias(repo.ruta)
    envios = LimitadorVentana(MENSAJES_POR_HORA, 3600)
    Sesion = Annotated[Any, Depends(sesion_actual)]
    csrf = [Depends(exigir_csrf)]

    @router.get("/gimnasio")
    def ver(sesion: Sesion) -> dict[str, Any]:
        hoy = date.today()
        return {
            "mensajes": gimnasio.mensajes(sesion.socio_id),
            "sin_leer": gimnasio.sin_leer(sesion.socio_id),
            "membresia": gimnasio.membresia(sesion.socio_id, hoy),
            "clases": gimnasio.clases(sesion.socio_id),
            "entradas": asistencias.ultimas(sesion.socio_id),
            "visitas": asistencias.visitas(sesion.socio_id, hoy),
            "afluencia": asistencias.afluencia(hoy),
        }

    @router.post("/gimnasio/mensajes", dependencies=csrf, status_code=201)
    def escribir(datos: MensajeIn, sesion: Sesion) -> dict[str, bool]:
        """Mensaje del socio para el personal del gimnasio."""
        if not envios.permitir(str(sesion.socio_id)):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, MENSAJE_LIMITE)
        socio = repo.obtener_socio(sesion.socio_id)
        if socio is None:
            raise NoEncontradoError("No existe ese socio.")
        gimnasio.responder(socio.id, socio.nombre, datos.texto)
        return {"ok": True}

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
    objetivo: Callable[..., Any], anotar: Callable[[Any, str], None],
) -> None:
    """Rutas `/api/admin/*` del gimnasio. Los ayudantes de permisos vienen de `web.admin`."""
    gimnasio, asistencias = Gimnasio(repo.ruta), Asistencias(repo.ruta)
    csrf = [Depends(exigir_csrf)]

    def existe(socio_id: int) -> Any:
        socio = repo.obtener_socio(socio_id)
        if socio is None:
            raise NoEncontradoError("No existe ese socio.")
        return socio

    @router.get("/admin/socios/{socio_id}/gimnasio")
    def ficha(socio_id: int, actor: Any = con("socios.ver")) -> dict[str, Any]:
        existe(socio_id)
        return {
            "membresia": gimnasio.membresia(socio_id, date.today()),
            "pagos": gimnasio.pagos(socio_id),
            # Lo que escribe el socio solo lo lee quien puede contestarle.
            "mensajes": gimnasio.mensajes(socio_id) if "mensajes.enviar" in actor.permisos else [],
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

    @router.get("/admin/mensajes", dependencies=[con("mensajes.enviar")])
    def conversaciones() -> dict[str, Any]:
        return {"conversaciones": gimnasio.conversaciones()}

    @router.get("/admin/socios/{socio_id}/mensajes", dependencies=[con("mensajes.enviar")])
    def conversacion(socio_id: int) -> dict[str, Any]:
        return {"nombre": existe(socio_id).nombre, "mensajes": gimnasio.mensajes(socio_id)}

    @router.post("/admin/socios/{socio_id}/mensajes/leidos", dependencies=[*csrf, con("mensajes.enviar")])
    def leidos(socio_id: int) -> dict[str, bool]:
        gimnasio.marcar_leidos(socio_id, del_socio=True)
        return {"ok": True}

    @router.post("/admin/mensajes", dependencies=csrf)
    def aviso_general(datos: MensajeIn, actor: Any = con("mensajes.enviar")) -> dict[str, int]:
        """El mismo mensaje para todos los socios."""
        enviados = gimnasio.enviar_a_todos(actor.nombre, datos.texto)
        anotar(actor, f"Envió un aviso a todos los socios ({enviados})")
        return {"enviados": enviados}

    # ------------------------------------------------------------------- pagos

    @router.post("/admin/socios/{socio_id}/pagos", dependencies=csrf)
    def pago(socio_id: int, datos: PagoIn, actor: Any = con("pagos.gestionar")) -> dict[str, str]:
        existe(socio_id)
        hasta = gimnasio.registrar_pago(socio_id, datos.plan, datos.monto, datos.meses, actor.nombre, date.today())
        anotar(actor, f"Registró un pago del socio #{socio_id}: {datos.plan}, {datos.monto:.2f}, hasta {hasta}")
        return {"hasta": hasta}

    @router.get("/admin/vencimientos", dependencies=[con("pagos.gestionar")])
    def vencimientos() -> dict[str, Any]:
        return {"vencimientos": gimnasio.vencimientos(date.today())}

    @router.post("/admin/socios/{socio_id}/vencimiento", dependencies=csrf)
    def avisar(socio_id: int, actor: Any = con("pagos.gestionar")) -> dict[str, bool]:
        """Mensaje con texto fijo: su membresía vence o ya venció."""
        existe(socio_id)
        gimnasio.avisar_vencimiento(socio_id, actor.nombre, date.today())
        anotar(actor, f"Avisó al socio #{socio_id} del vencimiento de su membresía")
        return {"ok": True}

    # -------------------------------------------------------------- asistencia

    @router.get("/admin/asistencia", dependencies=[con("asistencia.registrar")])
    def entradas() -> dict[str, Any]:
        """Entradas de hoy, afluencia habitual y los socios para buscarlos: solo nombre y membresía."""
        hoy = date.today()
        return {
            "entradas": asistencias.del_dia(hoy), "afluencia": asistencias.afluencia(hoy),
            "socios": gimnasio.estados(hoy),
        }

    @router.post("/admin/asistencia", dependencies=csrf)
    def entrada(datos: EntradaIn, actor: Any = con("asistencia.registrar")) -> dict[str, Any]:
        """Registra la entrada. La membresía vencida se avisa; decide quien está en la recepción."""
        socio = existe(datos.socio_id)
        nueva, hora = asistencias.registrar(socio.id, datetime.now(), actor.nombre)
        return {
            "nombre": socio.nombre, "nueva": nueva, "hora": hora,
            "membresia": gimnasio.membresia(socio.id, date.today())["estado"],
        }

    @router.delete("/admin/asistencia/{socio_id}", dependencies=csrf)
    def anular_entrada(socio_id: int, actor: Any = con("asistencia.registrar")) -> dict[str, bool]:
        """Corrige una entrada registrada por error; solo la de hoy."""
        if not asistencias.anular(socio_id, date.today()):
            raise NoEncontradoError("Ese socio no tiene una entrada registrada hoy.")
        anotar(actor, f"Anuló la entrada de hoy del socio #{socio_id}")
        return {"ok": True}

    # ------------------------------------------------------------------ clases

    @router.get("/admin/clases", dependencies=[con("clases.gestionar")])
    def clases() -> dict[str, Any]:
        return {"clases": [{**c, "inscritos": gimnasio.inscritos(c["id"])} for c in gimnasio.clases()]}

    @router.post("/admin/clases", dependencies=csrf, status_code=201)
    def crear_clase(datos: ClaseIn, actor: Any = con("clases.gestionar")) -> dict[str, bool]:
        gimnasio.crear_clase(datos.nombre, datos.inicio.replace(tzinfo=None), datos.cupo, datos.semanas)
        repite = f", {datos.semanas} semanas seguidas" if datos.semanas > 1 else ""
        anotar(actor, f"Creó la clase «{datos.nombre}»{repite}")
        return {"ok": True}

    @router.delete("/admin/clases/{clase_id}", dependencies=csrf)
    def borrar_clase(clase_id: int, actor: Any = con("clases.gestionar")) -> dict[str, bool]:
        gimnasio.borrar_clase(clase_id)
        anotar(actor, f"Borró la clase #{clase_id}")
        return {"ok": True}
