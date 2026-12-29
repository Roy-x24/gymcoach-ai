"""Operaciones de v1.9 de `GymService`: historial de rutinas y metas (misma autorización)."""

from __future__ import annotations

from datetime import date
from typing import Any

from core.errors import NoEncontradoError, ReglaDeNegocioError
from core.metas import METAS_ACTIVAS_MAX, Meta, MetaIn, Metas, TipoMeta, avance, validar
from core.models import DiaRutina, ItemRutina

Json = dict[str, Any]
REGISTROS_MAX = 1000


class ServiciosPlan:
    """Mixin: requiere `self._repo`, `self._socio()` y `self.guardar_rutina()`."""

    _repo: Any

    # ------------------------------ historial de rutinas ------------------------------ #

    def historial_rutinas(self, socio_id: int) -> Json:
        """Rutinas anteriores del socio."""
        self._socio(socio_id)  # type: ignore[attr-defined]
        return {"rutinas": self._repo.historial_rutinas(socio_id)}

    def restaurar_rutina(self, socio_id: int, historial_id: int) -> Json:
        """Vuelve a una rutina anterior. Se valida de nuevo: el perfil pudo cambiar."""
        anteriores = self.historial_rutinas(socio_id)["rutinas"]
        elegida = next((r for r in anteriores if r["id"] == historial_id), None)
        if elegida is None:
            raise NoEncontradoError("No existe esa rutina en tu historial.")
        dias = [
            DiaRutina(dia=d["dia"], ejercicios=[
                ItemRutina(ejercicio_id=e["ejercicio_id"], series=e["series"], repeticiones=e["repeticiones"])
                for e in d["ejercicios"]
            ])
            for d in elegida["dias"]
        ]
        return self.guardar_rutina(socio_id, dias)  # type: ignore[attr-defined]

    # -------------------------------------- metas -------------------------------------- #

    def _medidas(self, socio_id: int, meta: Meta | MetaIn, desde: date | None) -> list[tuple[date, float]]:
        """Serie (fecha, valor) con la que se mide una meta, en orden cronológico."""
        if meta.tipo is TipoMeta.CARGA:
            series = self._repo.listar_series(socio_id, desde)
            return sorted((s.fecha, s.carga_kg) for s in series if s.ejercicio_id == meta.ejercicio_id and s.carga_kg)
        registros = sorted(self._repo.listar_progreso(socio_id, desde, None, REGISTROS_MAX), key=lambda r: r.fecha)
        if meta.tipo is TipoMeta.PESO:
            return [(r.fecha, r.peso_kg) for r in registros]
        fechas = [r.fecha for r in registros if r.entrenamiento_completado]
        if isinstance(meta, Meta):
            fechas = [f for f in fechas if f <= meta.limite]
        return [(f, float(n)) for n, f in enumerate(fechas, start=1)]

    def listar_metas(self, socio_id: int) -> Json:
        """Metas del socio con su avance."""
        self._socio(socio_id)  # type: ignore[attr-defined]
        nombres = {e.id: e.nombre for e in self._repo.listar_ejercicios()}
        return {"metas": [
            {
                **m.model_dump(mode="json"),
                "ejercicio": nombres.get(m.ejercicio_id),
                **avance(m, self._medidas(socio_id, m, m.creada), date.today()).model_dump(),
            }
            for m in Metas(self._repo.ruta).listar(socio_id)
        ]}

    def crear_meta(self, socio_id: int, datos: MetaIn) -> Json:
        """Valida y guarda una meta; el punto de partida sale de los datos del socio."""
        socio = self._socio(socio_id)  # type: ignore[attr-defined]
        activas = [m for m in self.listar_metas(socio_id)["metas"] if m["estado"] == "activa"]
        if len(activas) >= METAS_ACTIVAS_MAX:
            raise ReglaDeNegocioError(f"Ya tienes {METAS_ACTIVAS_MAX} metas activas: termina o borra una primero.")
        if datos.ejercicio_id is not None and datos.ejercicio_id not in {e.id for e in self._repo.listar_ejercicios()}:
            raise NoEncontradoError("No existe ese ejercicio.")
        inicial = 0.0
        if datos.tipo is TipoMeta.PESO:
            medidas = self._medidas(socio_id, datos, None)
            inicial = medidas[-1][1] if medidas else socio.peso_kg
        elif datos.tipo is TipoMeta.CARGA:
            inicial = max((v for _, v in self._medidas(socio_id, datos, None)), default=0.0)
        hoy = date.today()
        validar(datos, socio, inicial, hoy)
        Metas(self._repo.ruta).crear(socio_id, datos, inicial, hoy)
        return self.listar_metas(socio_id)

    def borrar_meta(self, socio_id: int, meta_id: int) -> Json:
        """Borra una meta propia."""
        self._socio(socio_id)  # type: ignore[attr-defined]
        Metas(self._repo.ruta).borrar(socio_id, meta_id)
        return self.listar_metas(socio_id)
