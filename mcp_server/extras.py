"""Operaciones de v1.3 de `GymService`: cambio de ejercicio, descarga, medidas y diario.

Se agrupan en un mixin para no inflar `services.py`. Todas pasan por `self._socio`, es
decir, por la misma autorización con `scope` que el resto del servicio.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from core.alternativas import alternativas as buscar_alternativas
from core.descarga import EstadoDescarga
from core.descarga import estado as estado_de_descarga
from core.errors import NoEncontradoError, ReglaDeNegocioError
from core.models import (
    AguaIn,
    CambioEjercicioIn,
    ComidaIn,
    DiaRutina,
    ItemRutina,
    MedidasIn,
)
from core.planner import volumen_para

Json = dict[str, Any]
DIAS_HISTORIAL_DESCARGA = 200


class ServiciosExtra:
    """Mixin: requiere `self._repo`, `self._socio()` y `self.guardar_rutina()`."""

    _repo: Any

    # ------------------------------ cambio de ejercicio ------------------------------ #

    def alternativas(self, socio_id: int, dia: str, ejercicio_id: int) -> Json:
        """Ejercicios equivalentes al de la rutina (mismo grupo, equipo y nivel permitidos)."""
        socio = self._socio(socio_id)  # type: ignore[attr-defined]
        catalogo = {e.id: e for e in self._repo.listar_ejercicios()}
        sesion = next((d for d in self._repo.obtener_rutina(socio_id) if d.dia.value == dia), None)
        actual = catalogo.get(ejercicio_id)
        en_el_dia = {e.ejercicio_id for e in sesion.ejercicios} if sesion else set()
        if actual is None or ejercicio_id not in en_el_dia:
            raise NoEncontradoError("Ese ejercicio no está en tu rutina de ese día.")
        lista = buscar_alternativas(socio, actual, catalogo.values(), en_el_dia)
        return {"alternativas": [e.model_dump(mode="json") for e in lista]}

    def cambiar_ejercicio(self, socio_id: int, datos: CambioEjercicioIn) -> Json:
        """Sustituye un ejercicio de un día por una alternativa válida y guarda la rutina."""
        socio = self._socio(socio_id)  # type: ignore[attr-defined]
        opciones = {a["id"] for a in self.alternativas(socio_id, datos.dia.value, datos.ejercicio_id)["alternativas"]}
        if datos.nuevo_id not in opciones:
            raise ReglaDeNegocioError("Ese ejercicio no es una alternativa válida para ti.")
        nuevo = next(e for e in self._repo.listar_ejercicios() if e.id == datos.nuevo_id)
        series, volumen = volumen_para(socio, nuevo)
        dias: list[DiaRutina] = []
        for d in self._repo.obtener_rutina(socio_id):
            items = []
            for e in d.ejercicios:
                if d.dia is datos.dia and e.ejercicio_id == datos.ejercicio_id:
                    items.append(ItemRutina(ejercicio_id=nuevo.id, series=min(e.series, series), repeticiones=volumen))
                else:
                    items.append(ItemRutina(ejercicio_id=e.ejercicio_id, series=e.series, repeticiones=e.repeticiones))
            dias.append(DiaRutina(dia=d.dia, ejercicios=items))
        return self.guardar_rutina(socio_id, dias)  # type: ignore[attr-defined]

    # ---------------------------------- descarga ---------------------------------- #

    def estado_descarga(self, socio_id: int) -> EstadoDescarga:
        """Si hay una semana de descarga activa y si conviene hacer una."""
        self._socio(socio_id)  # type: ignore[attr-defined]
        hoy = date.today()
        registros = self._repo.listar_progreso(socio_id, hoy - timedelta(days=DIAS_HISTORIAL_DESCARGA), hoy, 400)
        completados = {r.fecha for r in registros if r.entrenamiento_completado}
        dias = len(self._repo.obtener_rutina(socio_id))
        return estado_de_descarga(completados, hoy, dias, self._repo.ultima_descarga(socio_id))

    def iniciar_descarga(self, socio_id: int) -> Json:
        """Empieza una semana de descarga hoy."""
        self._socio(socio_id)  # type: ignore[attr-defined]
        self._repo.iniciar_descarga(socio_id, date.today())
        return self.estado_descarga(socio_id).model_dump(mode="json")

    def terminar_descarga(self, socio_id: int) -> Json:
        """Termina antes de tiempo la semana de descarga en curso."""
        if self.estado_descarga(socio_id).activa:
            self._repo.cancelar_descargas_desde(socio_id, date.today() - timedelta(days=6))
        return self.estado_descarga(socio_id).model_dump(mode="json")

    # ----------------------------------- medidas ----------------------------------- #

    def guardar_medidas(self, socio_id: int, datos: MedidasIn) -> Json:
        """Guarda (o reemplaza) las medidas de la fecha."""
        self._socio(socio_id)  # type: ignore[attr-defined]
        return {"guardado": self._repo.guardar_medidas(socio_id, datos).model_dump(mode="json")}

    def listar_medidas(self, socio_id: int) -> Json:
        """Medidas del socio, su peso actual y su IMC."""
        socio = self._socio(socio_id)  # type: ignore[attr-defined]
        registros = self._repo.listar_progreso(socio_id, None, None, 1)
        peso = registros[0].peso_kg if registros else socio.peso_kg
        return {
            "medidas": [m.model_dump(mode="json") for m in self._repo.listar_medidas(socio_id)],
            "imc": round(peso / (socio.altura_cm / 100) ** 2, 1),
            "peso_kg": peso,
        }

    # ----------------------------------- diario ----------------------------------- #

    def diario(self, socio_id: int, fecha: date) -> Json:
        """Comidas, calorías, proteína y agua del día."""
        self._socio(socio_id)  # type: ignore[attr-defined]
        comidas = self._repo.listar_comidas(socio_id, fecha)
        return {
            "fecha": fecha.isoformat(),
            "comidas": [c.model_dump(mode="json") for c in comidas],
            "kcal": sum(c.kcal for c in comidas),
            "proteina_g": round(sum(c.proteina_g for c in comidas), 1),
            "agua_ml": self._repo.obtener_agua(socio_id, fecha),
        }

    def agregar_comida(self, socio_id: int, datos: ComidaIn) -> Json:
        """Añade una comida y devuelve el diario del día."""
        self._socio(socio_id)  # type: ignore[attr-defined]
        self._repo.agregar_comida(socio_id, datos)
        return self.diario(socio_id, datos.fecha)

    def borrar_comida(self, socio_id: int, comida_id: int, fecha: date) -> Json:
        """Elimina una comida propia y devuelve el diario del día."""
        self._socio(socio_id)  # type: ignore[attr-defined]
        if not self._repo.borrar_comida(socio_id, comida_id):
            raise NoEncontradoError("No existe esa comida.")
        return self.diario(socio_id, fecha)

    def guardar_agua(self, socio_id: int, datos: AguaIn) -> Json:
        """Fija el agua del día y devuelve el diario."""
        self._socio(socio_id)  # type: ignore[attr-defined]
        self._repo.guardar_agua(socio_id, datos.fecha, datos.ml)
        return self.diario(socio_id, datos.fecha)
