"""Pruebas de la capa de abstracción de LLM, sin red (CA-18)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from agent.llm.anthropic_client import AnthropicClient, convertir_mensajes
from agent.llm.base import LLMError, Message, ToolCall, ToolSpec
from agent.llm.factory import crear_llm
from agent.llm.ollama_client import OllamaClient
from core.config import ModoLLM, Settings
from core.errors import ConfiguracionError

pytestmark = pytest.mark.anyio

HERRAMIENTA = ToolSpec("obtener_rutina", "Devuelve la rutina", {"type": "object", "properties": {}})
CONVERSACION = [
    Message("user", "hola"),
    Message("assistant", "voy a consultar", (ToolCall("t1", "obtener_rutina", {}), ToolCall("t2", "obtener_socio", {}))),
    Message("tool", "{...}", tool_call_id="t1", tool_name="obtener_rutina"),
    Message("tool", "{...}", tool_call_id="t2", tool_name="obtener_socio"),
]


@pytest.fixture()
def anyio_backend() -> str:
    return "asyncio"


def _http(respuesta: dict[str, Any], status: int = 200, capturas: list[httpx.Request] | None = None) -> httpx.AsyncClient:
    def manejador(request: httpx.Request) -> httpx.Response:
        if capturas is not None:
            capturas.append(request)
        return httpx.Response(status, json=respuesta)

    return httpx.AsyncClient(transport=httpx.MockTransport(manejador))


def test_convertir_mensajes_anthropic_agrupa_resultados() -> None:
    convertido = convertir_mensajes(CONVERSACION)
    assert [m["role"] for m in convertido] == ["user", "assistant", "user"]
    assert [b["type"] for b in convertido[1]["content"]] == ["text", "tool_use", "tool_use"]
    assert [b["tool_use_id"] for b in convertido[2]["content"]] == ["t1", "t2"]


async def test_anthropic_envia_peticion_y_parsea_respuesta() -> None:
    capturas: list[httpx.Request] = []
    respuesta = {"content": [{"type": "text", "text": "Hola"}, {"type": "tool_use", "id": "x1", "name": "obtener_rutina", "input": {"a": 1}}]}
    cliente = AnthropicClient("sk-test", "modelo-x", _http(respuesta, capturas=capturas))
    resultado = await cliente.chat("SISTEMA", CONVERSACION[:1], [HERRAMIENTA])
    assert resultado.text == "Hola"
    assert resultado.tool_calls == (ToolCall("x1", "obtener_rutina", {"a": 1}),)
    peticion = capturas[0]
    cuerpo = json.loads(peticion.content)
    assert peticion.headers["x-api-key"] == "sk-test" and peticion.url.host == "api.anthropic.com"
    assert cuerpo["system"] == "SISTEMA" and cuerpo["model"] == "modelo-x"
    assert cuerpo["tools"][0]["input_schema"] == HERRAMIENTA.parameters


async def test_ollama_envia_peticion_y_parsea_respuesta() -> None:
    capturas: list[httpx.Request] = []
    respuesta = {"message": {"content": "", "tool_calls": [{"function": {"name": "obtener_rutina", "arguments": {}}}]}}
    cliente = OllamaClient("http://localhost:11434/", "llama3.1:8b", _http(respuesta, capturas=capturas))
    resultado = await cliente.chat("SISTEMA", CONVERSACION, [HERRAMIENTA])
    assert resultado.tool_calls[0].name == "obtener_rutina" and resultado.text == ""
    cuerpo = json.loads(capturas[0].content)
    assert str(capturas[0].url) == "http://localhost:11434/api/chat"
    assert cuerpo["stream"] is False and cuerpo["messages"][0] == {"role": "system", "content": "SISTEMA"}
    assert cuerpo["messages"][-1]["role"] == "tool" and cuerpo["tools"][0]["type"] == "function"


async def test_solo_texto_impide_pedir_tools_en_ambos_proveedores() -> None:
    capturas: list[httpx.Request] = []
    ollama = OllamaClient("http://h", "m", _http({"message": {"content": "listo"}}, capturas=capturas))
    await ollama.chat("S", CONVERSACION, [HERRAMIENTA], solo_texto=True)
    assert "tools" not in json.loads(capturas[-1].content)

    nube = AnthropicClient("k", "m", _http({"content": [{"type": "text", "text": "listo"}]}, capturas=capturas))
    await nube.chat("S", CONVERSACION, [HERRAMIENTA], solo_texto=True)
    cuerpo = json.loads(capturas[-1].content)
    # Anthropic exige declarar las tools si el historial las usa; tool_choice "none" impide usarlas.
    assert cuerpo["tools"] and cuerpo["tool_choice"] == {"type": "none"}


@pytest.mark.parametrize("clase,args", [(AnthropicClient, ("k", "m")), (OllamaClient, ("http://h", "m"))])
async def test_errores_http_no_filtran_detalles(clase: Any, args: tuple[str, ...]) -> None:
    cliente = clase(*args, _http({"error": "sk-secreto-en-el-cuerpo"}, status=500))
    with pytest.raises(LLMError) as exc:
        await cliente.chat("s", [Message("user", "hola")], [])
    assert "sk-secreto" not in str(exc.value) and "500" in str(exc.value)


def test_factory_modo_local_y_nube() -> None:
    local = crear_llm(Settings(_env_file=None, llm_mode="local"))
    nube = crear_llm(Settings(_env_file=None, llm_mode="nube", anthropic_api_key="sk-x"))
    assert isinstance(local, OllamaClient) and isinstance(nube, AnthropicClient)


def test_factory_errores_de_configuracion() -> None:
    with pytest.raises(ConfiguracionError, match="ANTHROPIC_API_KEY"):
        crear_llm(Settings(_env_file=None, llm_mode=ModoLLM.NUBE, anthropic_api_key=None))
    with pytest.raises(ConfiguracionError, match="OLLAMA_HOST"):
        crear_llm(Settings(_env_file=None, llm_mode="local", ollama_host="file:///etc/passwd"))
    with pytest.raises(ValueError):  # modo inválido
        Settings(_env_file=None, llm_mode="marciano")


def test_la_api_key_no_se_imprime() -> None:
    texto = repr(Settings(_env_file=None, llm_mode="nube", anthropic_api_key="sk-ultra-secreta"))
    assert "sk-ultra-secreta" not in texto
