"""Rutas de v1.3: cambio de ejercicio, descarga, medidas, fotos y diario de comidas.

Como `web.rutas`, este módulo NO usa `from __future__ import annotations` (rutas definidas
en closures). El `socio_id` sale siempre de la sesión.
"""

import secrets
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse

from core.errors import NoEncontradoError, ReglaDeNegocioError
from core.metas import MetaIn
from core.models import (
    FOTOS_MAX,
    AguaIn,
    CambioEjercicioIn,
    ComidaIn,
    Dia,
    EjercicioId,
    MedidasIn,
)
from core.resumen import DIAS_SEMANA, resumen_semanal
from web.limitador import LimitadorVentana
from web.seguridad import exigir_csrf

FOTO_MAX_BYTES = 6 * 1024 * 1024
SUBIDAS_POR_MINUTO = 10
TIPOS_FOTO = {  # firma del archivo → extensión y tipo
    b"\xff\xd8\xff": (".jpg", "image/jpeg"),
    b"\x89PNG\r\n\x1a\n": (".png", "image/png"),
}
MENSAJE_FOTO = "Sube una imagen JPG, PNG o WebP de hasta 6 MB."


def _tipo_foto(datos: bytes) -> tuple[str, str] | None:
    """Detecta el tipo por los primeros bytes (no se confía en el nombre ni en el Content-Type)."""
    for firma, tipo in TIPOS_FOTO.items():
        if datos.startswith(firma):
            return tipo
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return ".webp", "image/webp"
    return None


async def _leer_cuerpo(request: Request) -> bytes:
    """Lee el cuerpo con un tope de tamaño (sin cargar archivos enormes en memoria)."""
    declarado = request.headers.get("content-length")
    if declarado and declarado.isdigit() and int(declarado) > FOTO_MAX_BYTES:
        raise ReglaDeNegocioError(MENSAJE_FOTO)
    trozos: list[bytes] = []
    total = 0
    async for trozo in request.stream():
        total += len(trozo)
        if total > FOTO_MAX_BYTES:
            raise ReglaDeNegocioError(MENSAJE_FOTO)
        trozos.append(trozo)
    return b"".join(trozos)


def montar_extra(router: APIRouter, ctx: Any, actual: Any) -> None:
    """Registra las rutas de v1.3 en `router` (prefijo `/api`)."""
    anti_csrf = [Depends(exigir_csrf)]
    Sesion = Annotated[Any, Depends(actual)]
    subidas = LimitadorVentana(SUBIDAS_POR_MINUTO, 60)
    carpeta_fotos = Path(ctx.repo.ruta).parent / "fotos"

    # ---------------------------------------------------------- cambio de ejercicio

    @router.get("/rutina/alternativas")
    def alternativas(sesion: Sesion, dia: Dia, ejercicio_id: EjercicioId) -> dict[str, Any]:
        return ctx.servicio(sesion).alternativas(sesion.socio_id, dia.value, ejercicio_id)

    @router.post("/rutina/cambiar", dependencies=anti_csrf)
    def cambiar(datos: CambioEjercicioIn, sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).cambiar_ejercicio(sesion.socio_id, datos)

    # --------------------------------------------------------- historial y metas (v1.9)

    @router.get("/rutina/historial")
    def historial(sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).historial_rutinas(sesion.socio_id)

    @router.post("/rutina/historial/{historial_id}/restaurar", dependencies=anti_csrf)
    def restaurar(historial_id: int, sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).restaurar_rutina(sesion.socio_id, historial_id)

    @router.get("/metas")
    def metas(sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).listar_metas(sesion.socio_id)

    @router.post("/metas", dependencies=anti_csrf, status_code=201)
    def crear_meta(datos: MetaIn, sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).crear_meta(sesion.socio_id, datos)

    @router.delete("/metas/{meta_id}", dependencies=anti_csrf)
    def borrar_meta(meta_id: int, sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).borrar_meta(sesion.socio_id, meta_id)

    # ------------------------------------------------------------------- descarga

    @router.get("/descarga")
    def descarga(sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).estado_descarga(sesion.socio_id).model_dump(mode="json")

    @router.post("/descarga", dependencies=anti_csrf)
    def iniciar_descarga(sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).iniciar_descarga(sesion.socio_id)

    @router.delete("/descarga", dependencies=anti_csrf)
    def terminar_descarga(sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).terminar_descarga(sesion.socio_id)

    # -------------------------------------------------------------------- reporte

    @router.get("/reporte")
    def reporte(sesion: Sesion) -> dict[str, Any]:
        hoy = date.today()
        socio = ctx.repo.obtener_socio(sesion.socio_id)
        datos = resumen_semanal(ctx.repo, socio, hoy).model_dump(mode="json", exclude={"telegram_chat_id", "mensaje"})
        registros = ctx.repo.listar_progreso(socio.id, hoy - timedelta(days=DIAS_SEMANA - 1), hoy, DIAS_SEMANA)
        datos["dias"] = [
            {"fecha": r.fecha.isoformat(), "peso_kg": r.peso_kg, "completado": r.entrenamiento_completado}
            for r in sorted(registros, key=lambda r: r.fecha)
        ]
        return datos

    # -------------------------------------------------------------------- medidas

    @router.get("/medidas")
    def medidas(sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).listar_medidas(sesion.socio_id)

    @router.post("/medidas", dependencies=anti_csrf)
    def guardar_medidas(datos: MedidasIn, sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).guardar_medidas(sesion.socio_id, datos)

    # --------------------------------------------------------------------- fotos

    def archivo_de(socio_id: int, nombre: str) -> Path:
        ruta = (carpeta_fotos / str(socio_id) / nombre).resolve()
        if not ruta.is_relative_to(carpeta_fotos.resolve()):  # defensa en profundidad
            raise NoEncontradoError("No existe esa foto.")
        return ruta

    @router.get("/fotos")
    def fotos(sesion: Sesion) -> dict[str, Any]:
        lista = ctx.repo.listar_fotos(sesion.socio_id)
        return {"fotos": [{"id": i, "fecha": f.isoformat()} for i, f, _ in lista], "maximo": FOTOS_MAX}

    @router.post("/fotos", dependencies=anti_csrf, status_code=201)
    async def subir_foto(request: Request, sesion: Sesion, fecha: date | None = None) -> dict[str, Any]:
        if not subidas.permitir(sesion.token):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Demasiadas subidas. Espera un minuto.")
        fecha = fecha or date.today()
        if fecha > date.today() or fecha.year < 2000:
            raise ReglaDeNegocioError("La fecha de la foto no es válida.")
        if len(ctx.repo.listar_fotos(sesion.socio_id)) >= FOTOS_MAX:
            raise ReglaDeNegocioError(f"Llegaste al máximo de {FOTOS_MAX} fotos. Borra alguna para subir otra.")
        datos = await _leer_cuerpo(request)
        tipo = _tipo_foto(datos)
        if tipo is None:
            raise ReglaDeNegocioError(MENSAJE_FOTO)
        nombre = secrets.token_hex(16) + tipo[0]  # el nombre lo decide el servidor, nunca el cliente
        destino = archivo_de(sesion.socio_id, nombre)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(datos)
        return {"id": ctx.repo.crear_foto(sesion.socio_id, fecha, nombre), "fecha": fecha.isoformat()}

    @router.get("/fotos/{foto_id}")
    def ver_foto(foto_id: int, sesion: Sesion) -> FileResponse:
        nombre = ctx.repo.obtener_foto(sesion.socio_id, foto_id)  # solo si es del socio de la sesión
        ruta = archivo_de(sesion.socio_id, nombre) if nombre else None
        if ruta is None or not ruta.is_file():
            raise NoEncontradoError("No existe esa foto.")
        tipo = _tipo_foto(ruta.read_bytes()[:16]) or (".jpg", "image/jpeg")
        return FileResponse(ruta, media_type=tipo[1], headers={"Cache-Control": "private, no-store"})

    @router.delete("/fotos/{foto_id}", dependencies=anti_csrf)
    def borrar_foto(foto_id: int, sesion: Sesion) -> dict[str, bool]:
        nombre = ctx.repo.borrar_foto(sesion.socio_id, foto_id)
        if nombre is None:
            raise NoEncontradoError("No existe esa foto.")
        archivo_de(sesion.socio_id, nombre).unlink(missing_ok=True)
        return {"ok": True}

    # --------------------------------------------------------------------- diario

    @router.get("/diario")
    def diario(sesion: Sesion, fecha: date | None = None) -> dict[str, Any]:
        return ctx.servicio(sesion).diario(sesion.socio_id, fecha or date.today())

    @router.post("/diario/comida", dependencies=anti_csrf, status_code=201)
    def agregar_comida(datos: ComidaIn, sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).agregar_comida(sesion.socio_id, datos)

    @router.delete("/diario/comida/{comida_id}", dependencies=anti_csrf)
    def borrar_comida(
        comida_id: int, sesion: Sesion, fecha: Annotated[date, Query()]
    ) -> dict[str, Any]:
        return ctx.servicio(sesion).borrar_comida(sesion.socio_id, comida_id, fecha)

    @router.put("/diario/agua", dependencies=anti_csrf)
    def guardar_agua(datos: AguaIn, sesion: Sesion) -> dict[str, Any]:
        return ctx.servicio(sesion).guardar_agua(sesion.socio_id, datos)
