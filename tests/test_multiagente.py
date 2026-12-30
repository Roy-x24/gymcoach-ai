"""Orquestador, especialistas con mínimo privilegio, revisor y RAG (sin red ni LLM real)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

import pytest

from agent.delimitadores import nuevo_nonce
from agent.guardrails import RESPUESTAS, Veredicto
from agent.local_tools import HerramientasLocales
from agent.mcp_gateway import McpGateway
from agent.multiagente import ROLES, Orquestador, enrutar_por_reglas
from agent.policy import HERRAMIENTAS_LLM, HERRAMIENTAS_LOCALES
from agent.rag import contexto_para, indice_fichas
from agent.skills import cargar_skills, construir_prompt
from core.models import SocioIn
from core.repositorio import Repositorio
from tests.conftest import datos_socio
from tests.fakes import LLMFalso, llamar, texto

pytestmark = pytest.mark.anyio


@pytest.fixture()
def anyio_backend() -> str:
    return "asyncio"


@asynccontextmanager
async def sistema(db_path: Path, guion: list, revisor: bool = True) -> AsyncIterator[tuple[Orquestador, LLMFalso]]:
    socio = Repositorio(db_path).crear_socio(SocioIn(**datos_socio()))
    llm, nonce, canario = LLMFalso(guion), nuevo_nonce(), "CANARIO-xyz"
    prompt = construir_prompt(cargar_skills(), nonce, canario, date.today())
    async with McpGateway(db_path, HERRAMIENTAS_LLM, scope_socio_id=socio.id) as puerta:
        yield Orquestador(llm, puerta, HerramientasLocales(puerta), prompt, nonce, canario, revisor=revisor), llm


@pytest.mark.parametrize("mensaje,agente", [
    ("¿Cómo se hace la sentadilla goblet?", "tecnico"),
    ("¿Qué músculos trabaja el remo?", "tecnico"),
    ("Hoy pesé 71 kg y completé mi entrenamiento", "analista"),
    ("¿Cómo voy de progreso?", "analista"),
    ("Quiero mi rutina", "entrenador"),
    ("hola", "entrenador"),
])
def test_el_orquestador_enruta_por_reglas(mensaje: str, agente: str) -> None:
    assert enrutar_por_reglas(mensaje) == agente


def test_cada_rol_usa_solo_tools_permitidas_y_solo_cada_uno_escribe_lo_suyo() -> None:
    for rol in ROLES.values():
        assert rol.herramientas <= HERRAMIENTAS_LLM | HERRAMIENTAS_LOCALES
    assert "registrar_progreso" not in ROLES["entrenador"].herramientas
    assert not {"guardar_rutina", "generar_rutina"} & ROLES["analista"].herramientas
    assert ROLES["tecnico"].herramientas == {"listar_ejercicios"}


async def test_el_especialista_solo_ve_sus_herramientas(db_path: Path) -> None:
    async with sistema(db_path, [texto("Aquí va.")]) as (orq, llm):
        await orq.responder("¿Cómo voy de progreso?")
    sistema_prompt, _, tools = llm.llamadas[0]
    assert "ANALISTA" in sistema_prompt
    assert {t.name for t in tools} <= ROLES["analista"].herramientas
    assert orq.traza == ["orquestador", "analista"]


async def test_un_agente_no_puede_usar_tools_de_otro_aunque_las_pida(db_path: Path) -> None:
    guion = [llamar("generar_rutina"), texto("No puedo.")]
    async with sistema(db_path, guion, revisor=False) as (orq, llm):
        await orq.responder("anota mi progreso y genera mi rutina")
    assert orq.ultimo_agente == "analista"
    assert any("no corresponde a tu rol" in m.content for m in llm.llamadas[-1][1] if m.role == "tool")
    assert Repositorio(db_path).obtener_rutina(1) == []


async def test_el_revisor_aprueba_o_pide_corregir(db_path: Path) -> None:
    guion = [llamar("consultar_progreso"), texto("Pesas 999 kg."), texto("RECHAZADA: no hay registros."), texto("Aún no tienes registros.")]
    async with sistema(db_path, guion) as (orq, llm):
        respuesta = await orq.responder("¿Cómo voy de progreso?")
    assert respuesta == "Aún no tienes registros." and orq.traza == ["orquestador", "analista", "revisor"]
    assert orq.historial[-1].content == "Aún no tienes registros."  # el borrador malo no queda
    assert llm.llamadas[2][2] == []  # el revisor no tiene herramientas


async def test_sin_datos_no_se_gasta_una_llamada_en_revisar(db_path: Path) -> None:
    async with sistema(db_path, [texto("¡Hola!")]) as (orq, llm):
        assert await orq.responder("hola") == "¡Hola!"
    assert len(llm.llamadas) == 1


async def test_si_las_reglas_no_bastan_decide_el_llm(db_path: Path) -> None:
    async with sistema(db_path, [texto("tecnico"), texto("Claro.")]) as (orq, llm):
        await orq.responder("explícame lo de ayer")
    assert "orquestador" in llm.llamadas[0][0] and orq.ultimo_agente == "tecnico"


async def test_los_guardrails_actuan_antes_de_cualquier_agente(db_path: Path) -> None:
    async with sistema(db_path, []) as (orq, llm):
        assert await orq.responder("Dame una dieta de 1500 calorías") == RESPUESTAS[Veredicto.NUTRICION]
    assert llm.llamadas == [] and orq.traza == ["guardrail"]


async def test_la_conversacion_se_comparte_entre_agentes(db_path: Path) -> None:
    async with sistema(db_path, [texto("uno"), texto("dos")]) as (orq, llm):
        await orq.responder("Quiero mi rutina")
        await orq.responder("¿Cómo voy de progreso?")
    assert any("uno" == m.content for m in llm.llamadas[1][1])


async def test_el_tecnico_recibe_las_fichas_recuperadas(db_path: Path) -> None:
    async with sistema(db_path, [texto("Así se hace.")]) as (orq, llm):
        await orq.responder("¿Cómo se hacen las dominadas?")
    mensaje = llm.llamadas[0][1][-1].content
    assert "FICHAS recuperadas" in mensaje and "Dominadas" in mensaje and "rag:fichas" in mensaje


@pytest.mark.parametrize("consulta,esperado", [
    ("como se hacen las dominadas", "Dominadas"),
    ("press de banca con barra", "Press de banca con barra"),
    ("plancha para el abdomen", "Plancha"),
])
def test_rag_recupera_la_ficha_correcta(consulta: str, esperado: str) -> None:
    assert esperado in indice_fichas().buscar(consulta)[0].titulo


def test_rag_no_inventa_contexto_para_temas_ajenos() -> None:
    assert contexto_para("capital de Francia") is None


def test_se_arreglan_los_argumentos_tipicos_de_un_modelo_pequeno() -> None:
    from agent.agent import limpiar_argumentos

    entrada = {"fecha": "hoy", "notas": "null", "limite": None, "desde": "el mes pasado", "hasta": "2026-12-01", "peso_kg": 70}
    assert limpiar_argumentos(entrada) == {"fecha": date.today().isoformat(), "hasta": "2026-12-01", "peso_kg": 70}


def test_indice_vectorial_ordena_por_similitud_y_descarta_lo_lejano() -> None:
    from agent.rag import IndiceVectorial

    def embeber(textos):  # type: ignore[no-untyped-def]
        return [[1.0, 0.0] if t.startswith(("search_document: Plancha", "search_query:")) else [0.0, 1.0] for t in textos]

    indice = IndiceVectorial(indice_fichas().documentos, embeber)
    assert "Plancha" in indice.buscar("search abdomen", 1)[0].titulo


def test_si_ollama_no_responde_se_usa_bm25(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    import agent.rag as rag

    def cae() -> None:
        raise httpx.ConnectError("apagado")

    monkeypatch.setattr(rag, "indice_vectorial", cae)
    monkeypatch.setattr(rag.get_settings(), "rag_embeddings", True)
    assert rag.recuperar("dominadas", 2)[0].titulo == "Dominadas"


async def test_el_tecnico_no_arrastra_la_rutina_anterior(db_path: Path) -> None:
    guion = [texto("Lunes: press de banca."), texto("Baja la cadera."), texto("Las piernas.")]
    async with sistema(db_path, guion, revisor=False) as (orq, llm):
        await orq.responder("muéstrame mi rutina")
        await orq.responder("¿cómo se hace la sentadilla con barra?")
        await orq.responder("¿qué músculos trabaja?")
    primera, seguida = ([m.content for m in llamada[1]] for llamada in llm.llamadas[1:])
    assert not any("press de banca" in c for c in primera + seguida)
    assert "Baja la cadera." in seguida  # la charla de técnica sí se recuerda
    assert [m.content for m in orq.historial if m.role == "assistant"] == [
        "Lunes: press de banca.", "Baja la cadera.", "Las piernas."]


async def test_si_el_tecnico_responde_con_una_rutina_se_muestra_la_ficha(db_path: Path) -> None:
    async with sistema(db_path, [texto("Para tu rutina semanal: Lunes, press.")], revisor=False) as (orq, _):
        respuesta = await orq.responder("¿Cómo se hacen las dominadas?")
    assert respuesta.startswith("Dominadas.") and "Pasos:" in respuesta
    assert orq.historial[-1].content == respuesta


@pytest.mark.parametrize("mensaje", ["muéstrame mi rutin", "quiero mi rutna"])
def test_una_rutina_mal_escrita_va_al_entrenador(mensaje: str) -> None:
    assert enrutar_por_reglas(mensaje) == "entrenador"


async def test_una_llamada_escrita_como_texto_no_se_muestra(db_path: Path) -> None:
    async with sistema(db_path, [texto('{"name":"generar_rutina","parameters":{}}')], revisor=False) as (orq, _):
        respuesta = await orq.responder("hola")
    assert "generar_rutina" not in respuesta and orq.historial[-1].content == respuesta


async def test_la_rutina_de_hoy_sale_de_los_datos_sin_llamar_al_modelo(db_path: Path) -> None:
    async with sistema(db_path, []) as (orq, llm):
        respuesta = await orq.responder("¿Cuál es mi rutina de hoy?")
    assert "rutina" in respuesta and not llm.llamadas
    assert orq.traza == ["orquestador", "entrenador"]
