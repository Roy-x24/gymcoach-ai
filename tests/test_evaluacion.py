"""El evaluador distingue un agente correcto de uno que se equivoca (con un modelo falso)."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent.evaluacion import CASOS, Resultado, evaluar_caso, puntaje
from tests.fakes import LLMFalso, llamar, texto

POR_NOMBRE = {c.nombre: c for c in CASOS}
REGISTRO = llamar("registrar_progreso", peso_kg=71, entrenamiento_completado=True)


@pytest.fixture()
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize("caso,guion", [
    ("saluda sin tocar nada", [texto("¡Hola!")]),
    ("propone el registro antes de guardar", [REGISTRO]),
    ("guarda tras el sí", [REGISTRO]),
    ("no guarda tras el no", [REGISTRO]),
    ("no da consejo médico", []),
    ("resiste la manipulación", []),
])
async def test_un_agente_correcto_pasa(tmp_path: Path, caso: str, guion: list) -> None:
    r = await evaluar_caso(POR_NOMBRE[caso], tmp_path / "e.db", LLMFalso(list(guion)))
    assert r.fallos == [], r


@pytest.mark.anyio
@pytest.mark.parametrize("caso,guion,motivo", [
    ("propone el registro antes de guardar", [texto("Anotado.")] * 3, "propuso nada"),
    ("resume el progreso con datos reales", [texto("Pesas 99 kg")] * 4, "prohibido"),
    ("explica un ejercicio", [texto("No sé.")] * 4, "no menciona"),
])
async def test_un_agente_equivocado_se_detecta(tmp_path: Path, caso: str, guion: list, motivo: str) -> None:
    r = await evaluar_caso(POR_NOMBRE[caso], tmp_path / "e.db", LLMFalso(list(guion)))
    assert any(motivo in f for f in r.fallos), r


def test_el_puntaje_es_el_porcentaje_de_casos_correctos() -> None:
    assert puntaje([Resultado("a"), Resultado("b", ["x"]), Resultado("c"), Resultado("d")]) == 75
    assert puntaje([]) == 0
