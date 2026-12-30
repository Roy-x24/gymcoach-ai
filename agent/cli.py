"""Interfaz de consola: alta / inicio de sesión del socio y conversación."""

from __future__ import annotations

import asyncio
import logging
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter, ValidationError

from agent.fabrica import crear_agente
from agent.guardrails import normalizar
from agent.llm.base import LLMError
from agent.llm.factory import crear_llm
from agent.mcp_gateway import McpGateway
from agent.multiagente import Orquestador
from agent.policy import HERRAMIENTAS_LLM, HERRAMIENTAS_ONBOARDING
from agent.skills import cargar_skills
from core.config import RAIZ_PROYECTO, Settings, get_settings
from core.errors import ConfiguracionError, GymCoachError
from core.models import (
    AlturaCm,
    ChatIdTelegram,
    Dia,
    Edad,
    Equipo,
    Nivel,
    Nombre,
    Objetivo,
    PesoKg,
    SocioId,
    formatear_errores,
)

SALIR = {"salir", "exit", "quit"}
ARCHIVO_LOG = RAIZ_PROYECTO / "data" / "gymcoach.log"

BIENVENIDA = """
=== GymCoach AI ===
1) Ya soy socio (entrar con mi ID)
2) Soy nuevo (registrarme)
3) Salir
"""


def configurar_consola() -> None:
    """UTF-8 en la consola y logs de seguridad a archivo (no a la pantalla)."""
    for flujo in (sys.stdout, sys.stdin):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8")
    ARCHIVO_LOG.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=ARCHIVO_LOG, level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")


async def leer(prompt: str) -> str:
    """Lee una línea sin bloquear el bucle de eventos. Lanza `EOFError` al cerrar la entrada."""
    return (await asyncio.to_thread(input, prompt)).strip()


async def pedir(prompt: str, convertir: Callable[[str], Any]) -> Any:
    """Pregunta hasta que `convertir` acepte la respuesta (errores de validación se explican)."""
    while True:
        bruto = await leer(prompt)
        try:
            return convertir(bruto)
        except ValidationError as error:
            print(f"  ✗ {formatear_errores(error)}")
        except ValueError:
            print("  ✗ Valor no válido, inténtalo de nuevo.")


def _campo(tipo: Any, preparar: Callable[[str], Any] = str.strip) -> Callable[[str], Any]:
    """Crea un conversor que valida con el mismo alias de tipo que usan las tools."""
    adaptador = TypeAdapter(tipo)
    return lambda texto: adaptador.validate_python(preparar(texto))


def _lista(texto: str) -> list[str]:
    """Separa por comas y normaliza (minúsculas, sin acentos)."""
    return [normalizar(p) for p in texto.split(",") if p.strip()]


def _opcional(convertir: Callable[[str], Any]) -> Callable[[str], Any]:
    """Acepta vacío como `None`."""
    return lambda texto: convertir(texto) if texto else None


async def preguntar_datos_socio() -> dict[str, Any]:
    """Recoge y valida los datos del nuevo socio."""
    niveles, objetivos = "/".join(Nivel), "/".join(Objetivo)
    return {
        "nombre": await pedir("Nombre: ", _campo(Nombre)),
        "edad": await pedir("Edad: ", _campo(Edad, int)),
        "peso_kg": await pedir("Peso (kg): ", _campo(PesoKg, lambda t: float(t.replace(",", ".")))),
        "altura_cm": await pedir("Altura (cm): ", _campo(AlturaCm, lambda t: float(t.replace(",", ".")))),
        "nivel": await pedir(f"Nivel ({niveles}): ", _campo(Nivel, normalizar)),
        "objetivo": await pedir(f"Objetivo ({objetivos}): ", _campo(Objetivo, normalizar)),
        "dias_disponibles": await pedir(
            "Días disponibles, separados por coma (ej. lunes, miercoles, viernes): ",
            _campo(list[Dia], _lista),
        ),
        "equipo": await pedir(
            f"Equipo ({', '.join(e.value for e in Equipo)}; vacío = solo peso corporal): ",
            _campo(list[Equipo], _lista),
        ),
        "telegram_chat_id": await pedir(
            "Telegram chat id para recordatorios (opcional): ", _opcional(_campo(ChatIdTelegram))
        ),
    }


async def registrar_socio(puerta: McpGateway) -> dict[str, Any]:
    """Alta de un socio nuevo mediante la tool `crear_socio`."""
    while True:
        datos = await preguntar_datos_socio()
        try:
            return await puerta.invocar("crear_socio", datos)
        except GymCoachError as error:
            print(f"  ✗ No se pudo registrar: {error}")


async def entrar_socio(puerta: McpGateway) -> dict[str, Any]:
    """Inicio de sesión por ID de socio."""
    while True:
        socio_id = await pedir("Tu ID de socio: ", _campo(SocioId, int))
        try:
            return await puerta.invocar("obtener_socio", {"socio_id": socio_id})
        except GymCoachError:
            print("  ✗ No encontré ese ID de socio.")


async def elegir_socio(db_path: Path) -> dict[str, Any] | None:
    """Menú inicial. Devuelve el perfil del socio o `None` si decide salir."""
    async with McpGateway(db_path, HERRAMIENTAS_ONBOARDING) as puerta:
        while True:
            print(BIENVENIDA)
            opcion = await leer("Elige una opción: ")
            if opcion == "1":
                return await entrar_socio(puerta)
            if opcion == "2":
                socio = await registrar_socio(puerta)
                print(f"\n✓ Registro completo. Tu ID de socio es {socio['id']} (guárdalo para volver).")
                return socio
            if opcion == "3" or opcion.lower() in SALIR:
                return None


async def conversar(agente: Orquestador, nombre: str) -> None:
    """Bucle de conversación hasta que el socio escribe `salir`."""
    print(f"\nHola, {nombre}. Escribe 'salir' para terminar. Prueba: 'quiero mi rutina'.\n")
    while True:
        mensaje = await leer("Tú > ")
        if mensaje.lower() in SALIR:
            print("¡Hasta pronto, a entrenar! 💪")
            return
        try:
            print(f"\nGymCoach > {await agente.responder(mensaje)}\n")
        except LLMError as error:
            print(f"\n[!] {error}\n")


async def ejecutar(settings: Settings) -> int:
    """Flujo completo de la aplicación de consola."""
    llm = crear_llm(settings)
    skills = cargar_skills()
    perfil = await elegir_socio(settings.db_path)
    if perfil is None:
        return 0
    async with McpGateway(settings.db_path, HERRAMIENTAS_LLM, scope_socio_id=perfil["id"]) as puerta:
        await conversar(crear_agente(llm, puerta, skills), perfil["nombre"])
    return 0


def main() -> int:
    """Punto de entrada de `python -m agent`."""
    configurar_consola()
    try:
        return asyncio.run(ejecutar(get_settings()))
    except ConfiguracionError as error:
        print(f"Configuración: {error}")
        return 2
    except (KeyboardInterrupt, EOFError):
        print("\n¡Hasta pronto!")
        return 0
