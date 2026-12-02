"""Ensamblado del agente de una sesión (compartido por la consola y la web)."""

from __future__ import annotations

from datetime import date

from agent.delimitadores import nuevo_nonce
from agent.llm.base import LLMClient
from agent.local_tools import HerramientasLocales
from agent.mcp_gateway import McpGateway
from agent.multiagente import Orquestador
from agent.skills import Skill, construir_prompt
from core.config import ModoLLM, get_settings

CANARIO_PREFIJO = "CANARIO-"


def crear_agente(
    llm: LLMClient, puerta: McpGateway, skills: list[Skill], hoy: date | None = None
) -> Orquestador:
    """Crea un agente con nonce y canario nuevos (únicos por sesión).

    Args:
        llm: Cliente de LLM ya configurado.
        puerta: Puerta MCP abierta y con `socio_id` forzado.
        skills: Skills cargadas de `skills/*/SKILL.md`.
        hoy: Fecha que verá el prompt (por defecto, la de hoy).
    """
    nonce, canario = nuevo_nonce(), CANARIO_PREFIJO + nuevo_nonce()
    prompt = construir_prompt(skills, nonce, canario, hoy or date.today())
    ajustes = get_settings()
    revisor = ajustes.agente_revisor
    if revisor is None:
        revisor = ajustes.llm_mode is ModoLLM.NUBE
    return Orquestador(
        llm, puerta, HerramientasLocales(puerta), prompt, nonce, canario,
        revisor=revisor,
    )
