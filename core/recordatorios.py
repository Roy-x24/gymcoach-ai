"""Construcción de recordatorios diarios (socios que entrenan en una fecha)."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict

from core.models import Dia, DiaRutinaOut, EjercicioRutina, Medida
from core.repositorio import Repositorio


class Recordatorio(BaseModel):
    """Recordatorio listo para enviar por n8n."""

    model_config = ConfigDict(extra="forbid")

    socio_id: int
    nombre: str
    telegram_chat_id: str | None
    fecha: date
    dia: Dia
    ejercicios: list[EjercicioRutina]
    mensaje: str


def _linea(e: EjercicioRutina) -> str:
    """Una línea de texto plano por ejercicio."""
    unidad = " s" if e.medida is Medida.SEGUNDOS else ""
    return f"- {e.nombre}: {e.series} x {e.repeticiones}{unidad}"


def componer_mensaje(nombre: str, dia: Dia, ejercicios: list[EjercicioRutina]) -> str:
    """Mensaje de texto plano (sin marcado) para el recordatorio."""
    lineas = "\n".join(_linea(e) for e in ejercicios)
    return f"Hola {nombre}, hoy ({dia.value}) toca entrenar.\n{lineas}\n¡Tú puedes!"


def recordatorios_del_dia(repo: Repositorio, fecha: date) -> list[Recordatorio]:
    """Recordatorios de todos los socios cuya rutina incluye el día de `fecha`."""
    dia = Dia.de_fecha(fecha)
    resultado: list[Recordatorio] = []
    for socio in repo.socios_que_entrenan(dia):
        sesion: DiaRutinaOut = next(d for d in repo.obtener_rutina(socio.id) if d.dia is dia)
        resultado.append(
            Recordatorio(
                socio_id=socio.id,
                nombre=socio.nombre,
                telegram_chat_id=socio.telegram_chat_id,
                fecha=fecha,
                dia=dia,
                ejercicios=sesion.ejercicios,
                mensaje=componer_mensaje(socio.nombre, dia, sesion.ejercicios),
            )
        )
    return resultado
