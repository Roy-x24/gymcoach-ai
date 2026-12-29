"""Lógica de las tools MCP, independiente del transporte.

Aquí se aplica la autorización: si el servidor se lanzó con un `scope`
(socio de la sesión), cualquier operación sobre otro socio se deniega.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from core.errors import AccesoDenegadoError, NoEncontradoError, ReglaDeNegocioError
from core.models import (
    DiaRutina,
    EntrenoIn,
    Equipo,
    GrupoMuscular,
    Nivel,
    ProgresoIn,
    RegistroProgreso,
    ResumenProgreso,
    Socio,
    SocioIn,
)
from core.nutricion import estimar
from core.progresion import ProgresionEjercicio, calcular_progresion, records_nuevos
from core.repositorio import Repositorio
from core.validacion import validar_rutina
from mcp_server.extras import ServiciosExtra
from mcp_server.planes import ServiciosPlan

Json = dict[str, Any]
DECIMALES_PESO = 2


class GymService(ServiciosExtra, ServiciosPlan):
    """Operaciones de negocio expuestas por el servidor MCP."""

    def __init__(self, repo: Repositorio, scope_socio_id: int | None = None) -> None:
        """Crea el servicio.

        Args:
            repo: Repositorio de datos.
            scope_socio_id: Si se indica, solo se permite operar sobre ese socio.
        """
        self._repo = repo
        self._scope = scope_socio_id

    # ---------------------------- autorización --------------------------- #

    def _autorizar(self, socio_id: int) -> None:
        """Deniega el acceso si el socio no es el de la sesión."""
        if self._scope is not None and socio_id != self._scope:
            raise AccesoDenegadoError("Solo puedes acceder a tus propios datos.")

    def _socio(self, socio_id: int) -> Socio:
        """Autoriza y devuelve el socio, o lanza `NoEncontradoError`."""
        self._autorizar(socio_id)
        socio = self._repo.obtener_socio(socio_id)
        if socio is None:
            raise NoEncontradoError(f"No existe el socio {socio_id}.")
        return socio

    # ------------------------------- socios ------------------------------ #

    def crear_socio(self, datos: SocioIn) -> Json:
        """Crea un socio (deshabilitado en sesiones con scope)."""
        if self._scope is not None:
            raise AccesoDenegadoError("Esta sesión no puede crear socios.")
        return self._repo.crear_socio(datos).model_dump(mode="json")

    def obtener_socio(self, socio_id: int) -> Json:
        """Devuelve el perfil del socio."""
        return self._socio(socio_id).model_dump(mode="json")

    def actualizar_socio(self, socio_id: int, datos: SocioIn) -> Json:
        """Reemplaza el perfil del socio (solo el suyo, si hay scope)."""
        self._socio(socio_id)
        socio = self._repo.actualizar_socio(socio_id, datos)
        if socio is None:  # pragma: no cover - _socio ya comprobó que existe
            raise NoEncontradoError(f"No existe el socio {socio_id}.")
        return socio.model_dump(mode="json")

    # ----------------------------- ejercicios ---------------------------- #

    def listar_ejercicios(
        self,
        grupo: GrupoMuscular | None,
        equipo: Equipo | None,
        nivel: Nivel | None,
    ) -> Json:
        """Lista el catálogo filtrado."""
        ejercicios = self._repo.listar_ejercicios(grupo, equipo, nivel)
        return {"total": len(ejercicios), "ejercicios": [e.model_dump(mode="json") for e in ejercicios]}

    # ------------------------------- rutina ------------------------------ #

    def guardar_rutina(self, socio_id: int, dias: list[DiaRutina]) -> Json:
        """Valida y reemplaza la rutina del socio."""
        socio = self._socio(socio_id)
        catalogo = {e.id: e for e in self._repo.listar_ejercicios()}
        validar_rutina(socio, dias, catalogo)
        self._repo.reemplazar_rutina(socio_id, dias)
        return self.obtener_rutina(socio_id)

    def obtener_rutina(self, socio_id: int) -> Json:
        """Devuelve la rutina activa (lista vacía si aún no tiene)."""
        self._socio(socio_id)
        rutina = self._repo.obtener_rutina(socio_id)
        return {"socio_id": socio_id, "dias": [d.model_dump(mode="json") for d in rutina]}

    # ------------------------------ progreso ----------------------------- #

    def registrar_progreso(self, socio_id: int, datos: ProgresoIn) -> Json:
        """Guarda (o actualiza) el registro de la fecha indicada."""
        self._socio(socio_id)
        registro = self._repo.guardar_progreso(socio_id, datos)
        return {"guardado": registro.model_dump(mode="json")}

    def consultar_progreso(
        self, socio_id: int, desde: date | None, hasta: date | None, limite: int
    ) -> Json:
        """Devuelve registros recientes y un resumen."""
        self._socio(socio_id)
        registros = self._repo.listar_progreso(socio_id, desde, hasta, limite)
        return _resumir(registros).model_dump(mode="json")

    # --------------------------- cargas y récords ------------------------- #

    def _progresion(self, socio_id: int) -> list[ProgresionEjercicio]:
        catalogo = {e.id: e for e in self._repo.listar_ejercicios()}
        objetivos = {
            e.ejercicio_id: (e.series, e.repeticiones)
            for d in self._repo.obtener_rutina(socio_id)
            for e in d.ejercicios
        }
        activa = self.estado_descarga(socio_id).activa
        return calcular_progresion(self._repo.listar_series(socio_id), catalogo, objetivos, activa)

    def registrar_series(self, socio_id: int, datos: EntrenoIn) -> Json:
        """Guarda las series de un entreno y devuelve los récords batidos."""
        self._socio(socio_id)
        validos = {e.id for e in self._repo.listar_ejercicios()}
        if any(s.ejercicio_id not in validos for s in datos.series):
            raise ReglaDeNegocioError("Hay ejercicios que no existen en el catálogo.")
        antes = {p.ejercicio_id: p.records for p in self._progresion(socio_id)}
        self._repo.guardar_series(socio_id, datos.fecha, datos.series)
        nuevos = records_nuevos(antes, self._progresion(socio_id))
        return {
            "guardadas": len(datos.series),
            "records_nuevos": [r.model_dump(mode="json") for r in nuevos],
        }

    def consultar_cargas(self, socio_id: int, ejercicio: str | None = None) -> Json:
        """Récords, historial y carga sugerida por ejercicio (filtro opcional por nombre)."""
        self._socio(socio_id)
        progresion = self._progresion(socio_id)
        if ejercicio:
            buscado = ejercicio.casefold()
            progresion = [p for p in progresion if buscado in p.nombre.casefold()]
        return {"ejercicios": [p.model_dump(mode="json") for p in progresion]}

    # ------------------------------ nutrición ----------------------------- #

    def estimar_nutricion(self, socio_id: int) -> Json:
        """Estimación orientativa de calorías y macros del socio."""
        socio = self._socio(socio_id)
        return estimar(socio, socio.sexo).model_dump(mode="json")


def _resumir(registros: list[RegistroProgreso]) -> ResumenProgreso:
    """Calcula el resumen de registros ordenados del más reciente al más antiguo."""
    variacion = None
    if len(registros) >= 2:
        variacion = round(registros[0].peso_kg - registros[-1].peso_kg, DECIMALES_PESO)
    return ResumenProgreso(
        registros=registros,
        total_registros=len(registros),
        entrenamientos_completados=sum(r.entrenamiento_completado for r in registros),
        variacion_peso_kg=variacion,
    )
