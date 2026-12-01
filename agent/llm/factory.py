"""Selección del proveedor de LLM según `.env` (RF-15)."""

from __future__ import annotations

import httpx

from agent.llm.anthropic_client import AnthropicClient
from agent.llm.base import LLMClient
from agent.llm.ollama_client import OllamaClient
from core.config import ModoLLM, Settings
from core.errors import ConfiguracionError


def crear_llm(settings: Settings, http: httpx.AsyncClient | None = None) -> LLMClient:
    """Crea el cliente de LLM del modo configurado.

    Raises:
        ConfiguracionError: si el modo nube no tiene API key o el host local es inválido.
    """
    if settings.llm_mode is ModoLLM.NUBE:
        clave = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else ""
        if not clave.strip():
            raise ConfiguracionError("Modo nube: falta ANTHROPIC_API_KEY en el archivo .env.")
        return AnthropicClient(clave.strip(), settings.anthropic_model, http)
    if not settings.ollama_host.startswith(("http://", "https://")):
        raise ConfiguracionError("OLLAMA_HOST debe empezar por http:// o https://.")
    return OllamaClient(settings.ollama_host, settings.ollama_model, http)
