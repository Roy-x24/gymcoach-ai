"""Cambios que el agente propone y el socio confirma.

El modelo nunca escribe: cuando pide una escritura, aquí se valida y se guarda como propuesta. Solo un
«sí» claro en el mensaje siguiente la ejecuta, tal como se mostró.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

from pydantic import ValidationError

from agent.guardrails import normalizar
from core.errors import GymCoachError, ReglaDeNegocioError
from core.models import DiaRutina, Ejercicio, ProgresoIn, Socio
from core.planner import construir_rutina
from core.validacion import validar_rutina

Json = dict[str, Any]
_EXTRA = r"(,? (si|confirmo|claro|dale|hazlo|guardalo|por favor|gracias|adelante))*"
_SI = re.compile(rf"(si|confirmo|acepto|claro|dale|vale|ok|okay|de acuerdo|hazlo|adelante|perfecto|listo|correcto){_EXTRA}[.! ]*")
_NO = re.compile(r"(no|cancela|cancelar|cancelalo|descarta|descartalo|mejor no|dejalo)(,? (cancela|gracias|mejor no|dejalo))*[.! ]*")
CANCELADA = "De acuerdo, no cambié nada."
DESACTUALIZADA = "Tus datos cambiaron desde que te lo propuse, así que no guardé nada. Pídemelo otra vez."
PREGUNTA = "¿Confirmas el cambio? Responde «sí» o «no»."


class Invocador(Protocol):
    """Lo que se necesita de la puerta MCP."""

    async def invocar(self, nombre: str, argumentos: Json) -> Json:
        """Ejecuta una tool MCP."""
        ...


@dataclass(frozen=True)
class Cambio:
    """Un dato que cambia."""

    campo: str
    antes: str
    despues: str


@dataclass(frozen=True)
class Propuesta:
    """Escritura pendiente de confirmar."""

    titulo: str
    herramienta: str
    argumentos: Json
    cambios: tuple[Cambio, ...]
    hecho: str

    @property
    def texto(self) -> str:
        """La propuesta como mensaje de chat (sirve también en consola y Telegram)."""
        lineas = [f"- {c.campo}: {c.antes} → {c.despues}" for c in self.cambios]
        return "\n".join([f"{self.titulo}:", "", *lineas, "", PREGUNTA])

    def vista(self) -> Json:
        """Lo que necesita la web para mostrarla."""
        return {
            "titulo": self.titulo,
            "cambios": [{"campo": c.campo, "antes": c.antes, "despues": c.despues} for c in self.cambios],
        }


def es_si(texto: str) -> bool:
    """Un «sí» sin condiciones: «sí, pero cambia el lunes» no confirma nada."""
    return bool(_SI.fullmatch(normalizar(texto)))


def es_no(texto: str) -> bool:
    """Un «no» claro."""
    return bool(_NO.fullmatch(normalizar(texto)))


def _resumen_dia(ejercicios: list[Json]) -> str:
    return ", ".join(f"{e['nombre']} {e['series']}×{e['repeticiones']}" for e in ejercicios) or "descanso"


async def _de_rutina(puerta: Invocador, dias: list[DiaRutina] | None) -> Propuesta:
    """Propuesta de rutina: la indicada, o la que calcula el planner si no se indica."""
    socio = Socio(**await puerta.invocar("obtener_socio", {}))
    catalogo = {e["id"]: Ejercicio(**e) for e in (await puerta.invocar("listar_ejercicios", {}))["ejercicios"]}
    dias = dias or construir_rutina(socio, list(catalogo.values()))
    validar_rutina(socio, dias, catalogo)
    antes = {d["dia"]: _resumen_dia(d["ejercicios"]) for d in (await puerta.invocar("obtener_rutina", {}))["dias"]}
    despues = {
        d.dia.value: _resumen_dia([
            {"nombre": catalogo[e.ejercicio_id].nombre, "series": e.series, "repeticiones": e.repeticiones}
            for e in d.ejercicios
        ])
        for d in dias
    }
    orden = [d.value for d in type(dias[0].dia)]
    cambios = tuple(
        Cambio(dia.capitalize(), antes.get(dia, "descanso"), despues.get(dia, "descanso"))
        for dia in orden if antes.get(dia) != despues.get(dia)
    )
    if not cambios:
        raise ReglaDeNegocioError("La rutina que resulta es igual a la que ya tiene el socio: no hay nada que cambiar.")
    argumentos = {"dias": [d.model_dump(mode="json", include={"dia": True, "ejercicios": {
        "__all__": {"ejercicio_id", "series", "repeticiones"}}}) for d in dias]}
    titulo = "Este es el cambio que haría en tu rutina" if antes else "Esta es la rutina que te propongo"
    return Propuesta(titulo, "guardar_rutina", argumentos, cambios, "Listo, guardé tu rutina.")


def _registro(peso: float, hecho: bool, notas: str | None) -> str:
    return f"{peso:g} kg, {'entreno completado' if hecho else 'sin entreno'}{f', nota: {notas}' if notas else ''}"


async def _de_progreso(puerta: Invocador, argumentos: Json) -> Propuesta:
    datos = ProgresoIn.model_validate({"fecha": date.today().isoformat(), **argumentos})
    fecha = datos.fecha.isoformat()
    registros = (await puerta.invocar("consultar_progreso", {"desde": fecha, "hasta": fecha}))["registros"]
    antes = "sin registro"
    if registros:
        r = registros[0]
        antes = _registro(r["peso_kg"], r["entrenamiento_completado"], r.get("notas"))
    despues = _registro(datos.peso_kg, datos.entrenamiento_completado, datos.notas)
    return Propuesta(
        "Esto es lo que anotaría en tu progreso", "registrar_progreso",
        datos.model_dump(mode="json", exclude_none=True),
        (Cambio(f"{datos.fecha:%d/%m/%Y}", antes, despues),), "Listo, lo anoté en tu progreso.",
    )


async def preparar(puerta: Invocador, herramienta: str, argumentos: Json) -> Propuesta:
    """Valida la escritura que pide el modelo y la convierte en propuesta, sin guardar nada."""
    argumentos = {k: v for k, v in argumentos.items() if k != "socio_id"}
    try:
        if herramienta == "registrar_progreso":
            return await _de_progreso(puerta, argumentos)
        if herramienta == "guardar_rutina":
            dias = [DiaRutina.model_validate(d) for d in argumentos.get("dias") or []]
            if not dias:
                raise ReglaDeNegocioError("Faltan los días de la rutina.")
            return await _de_rutina(puerta, dias)
        if herramienta == "generar_rutina":
            return await _de_rutina(puerta, None)
    except (ValidationError, TypeError) as error:
        raise ReglaDeNegocioError("Faltan datos o no son válidos. Pídeselos al socio.") from error
    raise GymCoachError("Herramienta no permitida.")


async def ejecutar(puerta: Invocador, propuesta: Propuesta) -> str:
    """Guarda lo confirmado, si los datos siguen como cuando se mostró la propuesta."""
    try:
        actual = await preparar(puerta, propuesta.herramienta, propuesta.argumentos)
    except ReglaDeNegocioError:
        return DESACTUALIZADA
    if actual.cambios != propuesta.cambios:
        return DESACTUALIZADA
    await puerta.invocar(propuesta.herramienta, propuesta.argumentos)
    return propuesta.hecho
