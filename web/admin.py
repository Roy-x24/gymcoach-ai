"""Panel de administración: métricas, socios, usuarios, roles y actividad.

Seguridad:
- Un solo inicio de sesión. Cada ruta exige un permiso concreto, leído de la base de datos en cada
  petición (quitar un permiso tiene efecto inmediato). Sin sesión: 401; sin permiso: 403.
- Sin escalada: nadie puede dar un permiso que no tiene, ni tocar a una cuenta con más permisos que
  la suya, ni cambiar su propio rol o eliminarse.
- Los cambios exigen la cabecera anti-CSRF y quedan en el registro de actividad.
- No se expone el chat de Telegram ni hashes de contraseñas.

Sin `from __future__ import annotations` (rutas en closures).
"""

import csv
import io
import shutil
from datetime import date
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from core import panel
from core.asistencia import Pases
from core.cuentas import Clave, Correo, cifrar
from core.errors import NoEncontradoError, ReglaDeNegocioError
from core.gimnasio import Gimnasio
from core.models import Socio, SocioIn
from core.permisos import PERMISOS, ROLES_FIJOS, TODOS, NombreRol
from core.planner import construir_rutina
from core.repositorio import Repositorio
from mcp_server.services import GymService
from web.gimnasio import montar_panel
from web.seguridad import exigir_csrf

MENSAJE_PERMISO = "Tu rol no tiene permiso para hacer eso."
MENSAJE_SUPERIOR = "No puedes modificar una cuenta o rol con permisos que tú no tienes."
MENSAJE_PROPIO = "No puedes hacer eso sobre tu propia cuenta."
REGISTROS_DETALLE = 30


class RolIn(BaseModel):
    """Permisos y descripción de un rol."""

    model_config = ConfigDict(extra="forbid")

    descripcion: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    permisos: list[str] = Field(default_factory=list, max_length=len(PERMISOS))


class RolNuevoIn(RolIn):
    nombre: NombreRol


class AsignarIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rol: NombreRol


class AccesoIn(BaseModel):
    """Contraseña nueva; el correo solo hace falta si el socio aún no tiene cuenta."""

    model_config = ConfigDict(extra="forbid")

    clave: Clave
    correo: Correo | None = None


class UsuarioIn(SocioIn):
    """Usuario creado desde el panel: perfil, credenciales y rol."""

    correo: Correo
    clave: Clave
    rol: NombreRol = "socio"


class Actor(BaseModel):
    """Quien hace la petición."""

    socio_id: int
    nombre: str
    permisos: frozenset[str]


def _celda(valor: Any) -> Any:
    """Evita que una hoja de cálculo ejecute como fórmula un texto del usuario."""
    if isinstance(valor, str) and valor.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{valor}"
    return valor


def montar_admin(router: APIRouter, repo: Repositorio, sesion_actual: Any, gestor: Any, pases: Pases) -> None:
    """Registra `/api/admin/*`."""

    def actor_actual(sesion: Annotated[Any, Depends(sesion_actual)]) -> Actor:
        socio = repo.obtener_socio(sesion.socio_id)
        permisos = repo.permisos_de(sesion.socio_id)
        if socio is None or not permisos:
            raise HTTPException(status.HTTP_403_FORBIDDEN, MENSAJE_PERMISO)
        return Actor(socio_id=socio.id, nombre=socio.nombre, permisos=permisos)

    def con(*alguno: str) -> Any:
        def comprobar(actor: Annotated[Actor, Depends(actor_actual)]) -> Actor:
            if not actor.permisos & set(alguno):
                raise HTTPException(status.HTTP_403_FORBIDDEN, MENSAJE_PERMISO)
            return actor

        return Depends(comprobar)

    csrf = Depends(exigir_csrf)

    def prohibir(mensaje: str) -> None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, mensaje)

    def objetivo(actor: Actor, socio_id: int, *, propio: bool = False) -> Socio:
        """El socio sobre el que se va a actuar, si el actor tiene rango suficiente."""
        socio = repo.obtener_socio(socio_id)
        if socio is None:
            raise NoEncontradoError("No existe ese socio.")
        if not propio and socio_id == actor.socio_id:
            prohibir(MENSAJE_PROPIO)
        if not repo.permisos_de(socio_id) <= actor.permisos:
            prohibir(MENSAJE_SUPERIOR)
        return socio

    def rol_asignable(actor: Actor, nombre: str) -> None:
        rol = repo.rol(nombre)
        if rol is None:
            raise NoEncontradoError("Ese rol no existe.")
        permisos = TODOS if nombre == "admin" else set(rol["permisos"])
        if not permisos <= actor.permisos:
            prohibir(MENSAJE_SUPERIOR)

    def anotar(actor: Actor, accion: str) -> None:
        repo.auditar(f"{actor.nombre} (#{actor.socio_id})", accion)

    # ----------------------------------------------------------------- generales

    @router.get("/admin/yo")
    def yo(actor: Annotated[Actor, Depends(actor_actual)]) -> dict[str, Any]:
        return {
            "socio_id": actor.socio_id, "nombre": actor.nombre, "rol": repo.rol_de(actor.socio_id),
            "permisos": sorted(actor.permisos), "catalogo": PERMISOS,
        }

    @router.get("/admin/resumen", dependencies=[con("panel.ver")])
    def resumen() -> dict[str, Any]:
        return panel.resumen(repo, date.today()).model_dump(mode="json")

    # ------------------------------------------------------------------- socios

    @router.get("/admin/socios", dependencies=[con("socios.ver")])
    def socios() -> dict[str, Any]:
        return {"socios": [f.model_dump(mode="json") for f in panel.filas(repo, date.today())]}

    @router.get("/admin/socios.csv")
    def exportar(actor: Actor = con("socios.exportar")) -> Response:
        salida = io.StringIO()
        hoja = csv.writer(salida)
        hoja.writerow(["Socio", "Estado", "Último entreno", "Entrenos 7 d", "Adherencia %", "Racha", "Peso kg"])
        for f in panel.filas(repo, date.today()):
            hoja.writerow([_celda(v) for v in (
                f.nombre, f.estado.value, f.ultimo_entreno and f.ultimo_entreno.isoformat(),
                f.entrenos_7d, f.adherencia_pct, f.racha, f.peso_kg,
            )])
        anotar(actor, "Exportó la lista de socios")
        return Response(
            "\ufeff" + salida.getvalue(), media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="socios-gymcoach.csv"'},
        )

    @router.get("/admin/socios/{socio_id}", dependencies=[con("socios.ver")])
    def detalle(socio_id: int) -> dict[str, Any]:
        socio = repo.obtener_socio(socio_id)
        if socio is None:
            raise NoEncontradoError("No existe ese socio.")
        servicio = GymService(repo)  # sin scope: el panel ve a todos
        return {
            "fila": panel.fila_de(repo, socio, date.today()).model_dump(mode="json"),
            "perfil": socio.model_dump(mode="json", exclude={"telegram_chat_id"}),
            "rutina": servicio.obtener_rutina(socio_id)["dias"],
            "registros": [r.model_dump(mode="json") for r in repo.listar_progreso(socio_id, None, None, REGISTROS_DETALLE)],
            "records": [
                {"nombre": e["nombre"], "record": e["records"]["carga"] or e["records"]["repeticiones"]}
                for e in servicio.consultar_cargas(socio_id)["ejercicios"] if e["sesiones"]
            ][:8],
        }

    @router.put("/admin/socios/{socio_id}", dependencies=[csrf])
    def editar(socio_id: int, datos: SocioIn, actor: Actor = con("socios.editar")) -> dict[str, bool]:
        antes = objetivo(actor, socio_id, propio=True)
        repo.actualizar_socio(socio_id, datos.model_copy(update={"telegram_chat_id": antes.telegram_chat_id}))
        anotar(actor, f"Editó el perfil del socio #{socio_id}")
        return {"ok": True}

    @router.post("/admin/socios/{socio_id}/rutina", dependencies=[csrf])
    def regenerar(socio_id: int, actor: Actor = con("socios.editar")) -> dict[str, bool]:
        socio = objetivo(actor, socio_id, propio=True)
        GymService(repo).guardar_rutina(socio_id, construir_rutina(socio, repo.listar_ejercicios()))
        anotar(actor, f"Regeneró la rutina del socio #{socio_id}")
        return {"ok": True}

    @router.delete("/admin/socios/{socio_id}", dependencies=[csrf])
    async def eliminar(socio_id: int, actor: Actor = con("socios.eliminar")) -> dict[str, bool]:
        socio = objetivo(actor, socio_id)
        await gestor.cerrar_de(socio_id)
        repo.eliminar_socio(socio_id)
        Gimnasio(repo.ruta).asignar_libres()  # sus reservas pasan a la lista de espera
        shutil.rmtree(Path(repo.ruta).parent / "fotos" / str(socio_id), ignore_errors=True)
        anotar(actor, f"Eliminó al socio #{socio_id} ({socio.nombre})")
        return {"ok": True}

    # ----------------------------------------------------------------- usuarios

    @router.get("/admin/usuarios", dependencies=[con("usuarios.gestionar")])
    def usuarios() -> dict[str, Any]:
        lista = []
        for s in repo.listar_socios():
            cuenta = repo.cuenta_de(s.id)
            lista.append({
                "socio_id": s.id, "nombre": s.nombre, "correo": cuenta.correo if cuenta else None,
                "rol": cuenta.rol if cuenta else None, "google": bool(cuenta and cuenta.google_sub),
                "con_clave": bool(cuenta and cuenta.clave_hash),
            })
        return {"usuarios": lista}

    @router.post("/admin/usuarios", dependencies=[csrf], status_code=201)
    def crear_usuario(datos: UsuarioIn, actor: Actor = con("usuarios.gestionar")) -> dict[str, int]:
        rol_asignable(actor, datos.rol)
        if repo.cuenta_por_correo(datos.correo):
            raise ReglaDeNegocioError("Ya existe una cuenta con ese correo.")
        perfil = SocioIn.model_validate(
            {**datos.model_dump(exclude={"correo", "clave", "rol"}), "telegram_chat_id": None}
        )
        socio_id = GymService(repo).crear_socio(perfil)["id"]
        repo.crear_cuenta(socio_id, datos.correo, clave_hash=cifrar(datos.clave))
        repo.cambiar_rol(datos.correo, datos.rol)
        anotar(actor, f"Creó el usuario #{socio_id} con rol {datos.rol}")
        return {"socio_id": socio_id}

    @router.put("/admin/usuarios/{socio_id}/rol", dependencies=[csrf])
    def asignar(socio_id: int, datos: AsignarIn, actor: Actor = con("usuarios.gestionar")) -> dict[str, bool]:
        objetivo(actor, socio_id)
        rol_asignable(actor, datos.rol)
        cuenta = repo.cuenta_de(socio_id)
        if cuenta is None:
            raise ReglaDeNegocioError("Ese socio no tiene cuenta: dale primero correo y contraseña.")
        repo.cambiar_rol(cuenta.correo, datos.rol)
        anotar(actor, f"Cambió el rol del usuario #{socio_id} de {cuenta.rol} a {datos.rol}")
        return {"ok": True}

    @router.put("/admin/usuarios/{socio_id}/acceso", dependencies=[csrf])
    async def acceso(socio_id: int, datos: AccesoIn, actor: Actor = con("usuarios.gestionar")) -> dict[str, bool]:
        objetivo(actor, socio_id)
        cuenta = repo.cuenta_de(socio_id)
        correo = cuenta.correo if cuenta else datos.correo
        if correo is None:
            raise ReglaDeNegocioError("Indica el correo para crear la cuenta.")
        otra = repo.cuenta_por_correo(correo)
        if otra and otra.socio_id != socio_id:
            raise ReglaDeNegocioError("Ese correo ya lo usa otro usuario.")
        repo.guardar_cuenta(socio_id, correo, cifrar(datos.clave))
        await gestor.cerrar_de(socio_id)
        anotar(actor, f"Cambió la contraseña del usuario #{socio_id}")
        return {"ok": True}

    # -------------------------------------------------------------------- roles

    def validar(actor: Actor, permisos: list[str]) -> None:
        if not set(permisos) <= TODOS:
            raise ReglaDeNegocioError("Hay un permiso que no existe.")
        if not set(permisos) <= actor.permisos:
            prohibir(MENSAJE_SUPERIOR)

    def editable(actor: Actor, nombre: str) -> dict:
        rol = repo.rol(nombre)
        if rol is None:
            raise NoEncontradoError("Ese rol no existe.")
        if nombre in ROLES_FIJOS:
            raise ReglaDeNegocioError("Los roles admin y socio no se pueden cambiar.")
        validar(actor, rol["permisos"])
        return rol

    @router.get("/admin/roles", dependencies=[con("roles.gestionar", "usuarios.gestionar")])
    def roles() -> dict[str, Any]:
        return {"roles": repo.roles()}

    @router.post("/admin/roles", dependencies=[csrf], status_code=201)
    def crear_rol(datos: RolNuevoIn, actor: Actor = con("roles.gestionar")) -> dict[str, bool]:
        if repo.rol(datos.nombre):
            raise ReglaDeNegocioError("Ya existe un rol con ese nombre.")
        validar(actor, datos.permisos)
        repo.guardar_rol(datos.nombre, datos.descripcion, datos.permisos)
        anotar(actor, f"Creó el rol {datos.nombre}")
        return {"ok": True}

    @router.put("/admin/roles/{nombre}", dependencies=[csrf])
    def editar_rol(nombre: str, datos: RolIn, actor: Actor = con("roles.gestionar")) -> dict[str, bool]:
        editable(actor, nombre)
        validar(actor, datos.permisos)
        repo.guardar_rol(nombre, datos.descripcion, datos.permisos)
        anotar(actor, f"Editó el rol {nombre}")
        return {"ok": True}

    @router.delete("/admin/roles/{nombre}", dependencies=[csrf])
    def borrar_rol(nombre: str, actor: Actor = con("roles.gestionar")) -> dict[str, bool]:
        if editable(actor, nombre)["usuarios"]:
            raise ReglaDeNegocioError("Ese rol tiene usuarios: cámbiales el rol antes de borrarlo.")
        repo.borrar_rol(nombre)
        anotar(actor, f"Borró el rol {nombre}")
        return {"ok": True}

    montar_panel(router, repo, con, objetivo, anotar, pases)

    @router.get("/admin/actividad", dependencies=[con("roles.gestionar")])
    def actividad() -> dict[str, Any]:
        return {"actividad": repo.actividad()}
