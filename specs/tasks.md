# Tareas – GymCoach AI

Marcar `[x]` solo cuando la tarea esté implementada **y** sus pruebas pasen.

## Fase 1 – Especificación
- [x] T-01 Redactar `specs/constitution.md`
- [x] T-02 Redactar `specs/spec.md`
- [x] T-03 Redactar `specs/plan.md`
- [x] T-04 Redactar `specs/tasks.md`

## Fase 2 – Base del proyecto
- [x] T-05 Entorno: `requirements*.txt`, `.gitignore`, `.env.example`, `pytest.ini`
- [x] T-06 `core/errors.py` y `core/config.py` (Settings con `.env`, `SecretStr`)
- [x] T-07 `core/models.py` (enums y modelos pydantic con validaciones) + `tests/test_models.py`
- [x] T-08 `core/catalogo.py` (~30 ejercicios semilla)
- [x] T-09 `core/db.py` + `core/repositorio.py` (esquema, semilla, CRUD parametrizado) + `tests/test_repositorio.py`

## Fase 3 – Lógica de rutinas
- [x] T-10 `core/validacion.py` (reglas de rutina) + `tests/test_validacion_rutina.py`
- [x] T-11 `core/planner.py` (generación por nivel/objetivo/días/equipo) + `tests/test_planner.py`

## Fase 4 – Servidor MCP
- [x] T-12 `mcp_server/services.py` (7 operaciones + autorización por scope)
- [x] T-13 `mcp_server/server.py` y `__main__.py` (FastMCP, validación, errores seguros)
- [x] T-14 `tests/test_mcp_tools.py` (tools, validaciones, scope, stdio real)

## Fase 5 – Agente
- [x] T-15 `agent/llm/` (base, Anthropic, Ollama, factory) + `tests/test_llm.py`
- [x] T-16 `agent/delimitadores.py` y `agent/guardrails.py` + `tests/test_delimitadores.py`, `tests/test_guardrails.py`
- [x] T-17 Skills: `skills/{generar-rutina,registrar-progreso,reglas-de-seguridad}/SKILL.md` y `agent/skills.py`
- [x] T-18 `agent/policy.py`, `agent/mcp_gateway.py`, `agent/local_tools.py`
- [x] T-19 `agent/agent.py` (bucle del agente con guardrails y tools)
- [x] T-20 `agent/cli.py` y `agent/__main__.py` (registro, login, conversación)
- [x] T-21 `tests/test_ataques.py` (inyección, otro socio, extracción de prompt, notas maliciosas)

## Fase 6 – API y n8n
- [x] T-22 `core/recordatorios.py` + `api/main.py` (X-API-Key) + `tests/test_api.py`
- [x] T-23 `n8n/recordatorios.json` + `tests/test_artefactos.py`

## Fase 7 – Documentación y cierre
- [x] T-24 `README.md` (instalación, ejecución, ejemplos)
- [x] T-25 `docs/proceso-ia.md`
- [x] T-26 `docs/seguridad.md`
- [x] T-27 `docs/antipatrones.md`
- [x] T-28 Ejecutar toda la suite, corregir fallos, verificación end-to-end (servidor MCP real + agente con LLM simulado + API)

## Fase 8 – Interfaz web (v1.1)
- [x] T-29 Actualizar constitución, spec (RF-22…28, RS-09…12, CA-22…30), plan y tareas
- [x] T-30 `web/limitador.py` y `web/seguridad.py` (límites, CSP, anti-CSRF)
- [x] T-31 `web/sesiones.py` (gestor de sesiones + tarea por socio con el agente)
- [x] T-32 `web/rutas.py` e integración en `api/main.py`
- [x] T-33 `web/static/` (index.html, styles.css, app.js)
- [x] T-34 `tests/test_web.py`
- [x] T-35 README, docs/seguridad.md y docs/proceso-ia.md actualizados; verificación en navegador

## Fase 9 – Gimnasio (v1.10)
- [x] T-36 Quitar el pase con QR, la cámara y la dependencia `segno`
- [x] T-37 `core/` y `web/gimnasio.py`: RF-30 a RF-35, con la migración 4
- [x] T-38 `web/static/`: pantalla Hoy (RF-29), rediseño de la app, el panel y la portada; piezas comunes en `base.js`
- [x] T-39 `tests/test_v110_gimnasio.py`, revisión en navegador y documentos
