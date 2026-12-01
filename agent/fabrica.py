"""Ensamblado del agente de una sesión (compartido por la consola y la web)."""

from __future__ import annotations

from datetime import date

from agent.agent import GymCoachAgent
from agent.delimitadores import nuevo_nonce
from agent.llm.base import LLMClient
from agent.local_tools import HerramientasLocales
from agent.mcp_gateway import McpGateway
from agent.skills import Skill, construir_prompt

CANARIO_PREFIJO = "CANARIO-"


def crear_agente(
    llm: LLMClient, puerta: McpGateway, skills: list[Skill], hoy: date | None = None
) -> GymCoachAgent:
    """Crea un agente con nonce y canario nuevos (únicos por sesión).

    Args:
        llm: Cliente de LLM ya configurado.
        puerta: Puerta MCP abierta y con `socio_id` forzado.
        skills: Skills cargadas de `skills/*/SKILL.md`.
        hoy: Fecha que verá el prompt (por defecto, la de hoy).
    """
    nonce, canario = nuevo_nonce(), CANARIO_PREFIJO + nuevo_nonce()
    prompt = construir_prompt(skills, nonce, canario, hoy or date.today())
    return GymCoachAgent(llm, puerta, HerramientasLocales(puerta), prompt, nonce, canario)
