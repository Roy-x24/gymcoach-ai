"""Flujo de desarrollo con tres agentes: Planificador → Implementador → Revisor.

El requisito se lee por MCP. Los agentes solo producen texto en `evidencias/`: no escriben en el
código ni ejecutan comandos propuestos por el modelo. Una persona decide qué se aplica.

Uso:  python -m tools.flujo_agentes proponer | revisar
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

import httpx
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import TextContent

from core.config import RAIZ_PROYECTO, get_settings
from tools.mcp_requisitos import mcp

MODELO = "qwen2.5-coder:3b"
EVIDENCIAS = RAIZ_PROYECTO / "evidencias"
OBJETIVO = RAIZ_PROYECTO / "mcp_server" / "server.py"
PRUEBAS = ["tests/test_mcp_tools.py"]

ROLES = {
    "planificador": "Eres el PLANIFICADOR. Define pasos, criterios de aceptación y pruebas. No escribas código "
                    "ni inventes requisitos.",
    "implementador": "Eres el IMPLEMENTADOR. Propón solo el código nuevo (Python, FastMCP) y sus pruebas, "
                     "conservando lo existente. No uses paquetes nuevos.",
    "revisor": "Eres el REVISOR. Evalúa requisito, seguridad y pruebas. Señala faltantes y no afirmes que algo "
               "pasa si no hay evidencia.",
}


async def leer_requisito() -> str:
    """Llama a la tool MCP de solo lectura."""
    async with create_connected_server_and_client_session(mcp._mcp_server) as cliente:  # noqa: SLF001
        resultado = await cliente.call_tool("requisito_mejora", {})
    if resultado.isError:
        raise RuntimeError("La herramienta MCP falló")
    return "\n".join(x.text for x in resultado.content if isinstance(x, TextContent))


def consultar(rol: str, datos: str) -> str:
    """Una llamada al modelo local con las instrucciones del rol."""
    respuesta = httpx.post(
        f"{get_settings().ollama_host}/api/chat",
        json={"model": MODELO, "stream": False, "options": {"num_ctx": 8192, "temperature": 0.2},
              "messages": [{"role": "system", "content": ROLES[rol]}, {"role": "user", "content": datos}]},
        timeout=600,
    )
    respuesta.raise_for_status()
    return str(respuesta.json()["message"]["content"])


def guardar(nombre: str, texto: str) -> None:
    EVIDENCIAS.mkdir(exist_ok=True)
    (EVIDENCIAS / nombre).write_text(texto.strip() + "\n", encoding="utf-8")
    print(f"-> evidencias/{nombre}")


async def proponer() -> None:
    requisito = await leer_requisito()
    codigo = OBJETIVO.read_text(encoding="utf-8")
    guardar("00_requisito_mcp.md", requisito)
    plan = consultar("planificador", f"REQUISITO (MCP):\n{requisito}\n\nCÓDIGO ACTUAL:\n{codigo}")
    guardar("01_plan.md", plan)
    propuesta = consultar("implementador", f"REQUISITO:\n{requisito}\n\nPLAN:\n{plan}\n\nCÓDIGO ACTUAL:\n{codigo}")
    guardar("02_propuesta.md", propuesta)


async def revisar() -> None:
    requisito = await leer_requisito()
    pruebas = subprocess.run(  # comando fijo: nunca generado por el modelo
        [sys.executable, "-m", "pytest", "-q", *PRUEBAS], capture_output=True, text=True, timeout=300, cwd=RAIZ_PROYECTO,
    )
    codigo = OBJETIVO.read_text(encoding="utf-8")
    informe = consultar(
        "revisor",
        f"REQUISITO:\n{requisito}\n\nCÓDIGO:\n{codigo}\n\nSALIDA DE PRUEBAS (código {pruebas.returncode}):\n"
        f"{pruebas.stdout[-2000:]}{pruebas.stderr[-1000:]}",
    )
    guardar("03_revision.md", f"Código de salida de las pruebas: {pruebas.returncode}\n\n{informe}")


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "proponer"
    asyncio.run(revisar() if modo == "revisar" else proponer())
