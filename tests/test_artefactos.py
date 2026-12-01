"""Pruebas estáticas de artefactos: n8n, skills y ausencia de secretos (CA-19, CA-20, RS-07)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from agent.skills import SKILLS_OBLIGATORIAS, cargar_skills
from core.config import RAIZ_PROYECTO
from core.errors import ConfiguracionError

PATRON_SECRETO = re.compile(
    r"(sk-ant-[A-Za-z0-9_\-]{10,}|sk-[A-Za-z0-9]{20,}|\b\d{8,10}:[A-Za-z0-9_\-]{30,}|AKIA[0-9A-Z]{16})"
)
EXTENSIONES_TEXTO = {".py", ".md", ".json", ".txt", ".ini", ".example", ".yml", ".yaml"}
IGNORAR = {".venv", "__pycache__", ".pytest_cache", "data"}


def _cargar_workflow() -> dict:
    return json.loads((RAIZ_PROYECTO / "n8n" / "recordatorios.json").read_text(encoding="utf-8"))


def test_workflow_n8n_es_valido_y_tiene_los_nodos_requeridos() -> None:
    wf = _cargar_workflow()
    por_tipo = {n["type"]: n for n in wf["nodes"]}
    assert "n8n-nodes-base.scheduleTrigger" in por_tipo
    http = [n for n in wf["nodes"] if n["type"] == "n8n-nodes-base.httpRequest"]
    assert any(n["parameters"]["url"].endswith("/recordatorios/hoy") for n in http)
    assert any("api.telegram.org" in n["parameters"]["url"] for n in http)
    nombres = {n["name"] for n in wf["nodes"]}
    for origen, destinos in wf["connections"].items():
        assert origen in nombres
        for salida in destinos["main"]:
            assert all(d["node"] in nombres for d in salida)


def test_workflow_usa_variables_de_entorno_y_no_contiene_secretos() -> None:
    texto = (RAIZ_PROYECTO / "n8n" / "recordatorios.json").read_text(encoding="utf-8")
    for variable in ("$env.GYMCOACH_API_KEY", "$env.TELEGRAM_BOT_TOKEN", "$env.GYMCOACH_API_URL"):
        assert variable in texto
    assert not PATRON_SECRETO.search(texto)


def test_cada_skill_tiene_skill_md_con_nombre_y_descripcion() -> None:
    carpetas = {p.name for p in (RAIZ_PROYECTO / "skills").iterdir() if p.is_dir()}
    assert set(SKILLS_OBLIGATORIAS) <= carpetas
    skills = {s.nombre: s for s in cargar_skills()}
    for nombre in SKILLS_OBLIGATORIAS:
        assert skills[nombre].descripcion and len(skills[nombre].cuerpo) > 100


def test_skill_mal_formada_se_rechaza(tmp_path: Path) -> None:
    for nombre in SKILLS_OBLIGATORIAS:
        carpeta = tmp_path / nombre
        carpeta.mkdir()
        (carpeta / "SKILL.md").write_text(f"---\nname: {nombre}\ndescription: ok\n---\ncuerpo", encoding="utf-8")
    cargar_skills(tmp_path)  # válida
    (tmp_path / "generar-rutina" / "SKILL.md").write_text("sin frontmatter", encoding="utf-8")
    with pytest.raises(ConfiguracionError):
        cargar_skills(tmp_path)


def test_el_repositorio_no_contiene_secretos_hardcodeados() -> None:
    hallazgos = []
    for ruta in RAIZ_PROYECTO.rglob("*"):
        if not ruta.is_file() or IGNORAR & set(ruta.relative_to(RAIZ_PROYECTO).parts):
            continue
        if ruta.suffix in EXTENSIONES_TEXTO or ruta.name in {".env.example", ".gitignore"}:
            if PATRON_SECRETO.search(ruta.read_text(encoding="utf-8", errors="ignore")):
                hallazgos.append(str(ruta))
    assert hallazgos == []


def test_env_example_existe_sin_valores_secretos_y_env_esta_ignorado() -> None:
    ejemplo = (RAIZ_PROYECTO / ".env.example").read_text(encoding="utf-8")
    for clave in ("ANTHROPIC_API_KEY=", "API_KEY="):
        assert re.search(rf"^{clave}\s*$", ejemplo, re.MULTILINE), clave  # vacías
    assert "LLM_MODE=" in ejemplo
    assert ".env" in (RAIZ_PROYECTO / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_el_codigo_no_ejecuta_comandos_ni_evalua_texto() -> None:
    """El servidor MCP y el agente no usan eval/exec/subprocess/os.system."""
    prohibido = re.compile(r"\b(eval|exec)\(|os\.system|subprocess\.|shell\s*=\s*True")
    for carpeta in ("mcp_server", "agent", "core", "api", "web"):
        for archivo in (RAIZ_PROYECTO / carpeta).rglob("*.py"):
            assert not prohibido.search(archivo.read_text(encoding="utf-8")), archivo
