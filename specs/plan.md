# Plan de arquitectura – GymCoach AI

## 1. Vista general

```
 Socio ──consola──> agent (CLI + bucle del agente)
                      │  ├─ guardrails (entrada / salida)
                      │  ├─ llm/ (abstracción: Anthropic | Ollama)
                      │  └─ McpGateway (cliente MCP, lista blanca, socio_id forzado)
                      │            │ stdio (JSON-RPC)
                      ▼            ▼
                 skills/*/SKILL.md   mcp_server (FastMCP, 7 tools, scope por socio)
                                        │
                                        ▼
                                  core/ (modelos pydantic, repositorio SQLite,
                                         planner, validación, recordatorios)
                                        ▲
 n8n ──HTTP + X-API-Key──> api (FastAPI: GET /recordatorios/hoy)
Navegador ──HTTP + cookie──> api (FastAPI) ── web/ (rutas /api/*, sesiones, página estática)
                                                  ├─ GymService(scope) → core/   (rutina, progreso)
                                                  └─ SesionAgente (tarea) → agent + McpGateway (chat)
```

`core/` es la única fuente de reglas de dominio; `mcp_server/` y `api/` son capas finas que lo reutilizan.

## 2. Estructura de carpetas

```
specs/            constitution, spec, plan, tasks
core/             config, errors, models, catalogo, db, repositorio, planner,
                  validacion, recordatorios
mcp_server/       services.py (lógica + autorización), server.py (FastMCP), __main__.py
agent/            cli, agent (bucle), guardrails, delimitadores, policy, skills,
                  mcp_gateway, local_tools, llm/{base,anthropic_client,ollama_client,factory}
skills/           generar-rutina/, registrar-progreso/, reglas-de-seguridad/ (SKILL.md)
api/              main.py (FastAPI)
n8n/              recordatorios.json
tests/            pytest
docs/             proceso-ia, seguridad, antipatrones
```

## 3. Decisiones clave

| Decisión | Motivo |
|---|---|
| SQLite con `sqlite3` + consultas parametrizadas, sin ORM | Simplicidad; seguridad frente a inyección SQL. |
| Una conexión por operación (`with transaccion(ruta)` en `core/db.py`: confirma al salir y revierte ante excepción) | Seguro entre hilos (FastAPI) y sin estado compartido. |
| pydantic v2 para modelos, tools y settings | Validación en la frontera con una sola herramienta. |
| Enumeraciones cerradas (`StrEnum`) | Evita valores arbitrarios que viajen al LLM o a SQL. |
| FastMCP (SDK oficial `mcp`), transporte stdio | Estándar; el agente lanza el servidor como subproceso. |
| Scope por socio: variable `GYMCOACH_SCOPE_SOCIO_ID` del subproceso | El servidor aplica el aislamiento aunque el agente falle (defensa en profundidad). `crear_socio` está deshabilitada en modo scoped. |
| `crear_socio` solo desde el CLI (onboarding), fuera de la lista blanca del LLM | El LLM no crea cuentas. |
| LLM por HTTP con `httpx` (Anthropic Messages API / Ollama `/api/chat`) tras un `Protocol LLMClient` | Una dependencia, fácil de simular con `httpx.MockTransport`. |
| Planner determinista en `core/planner.py` + tool local `generar_rutina` del agente | La rutina no depende de la calidad del LLM; el LLM conversa y explica. `guardar_rutina` sigue disponible para rutinas editadas y valida igual. |
| Guardrails deterministas (regex normalizada) previos al LLM | Rechazo médico/dieta/inyección fiable y testeable sin LLM; el prompt es solo una segunda capa. |
| Delimitadores con nonce por sesión | El atacante no puede predecir el cierre del bloque de datos. |
| Canario en el prompt de sistema | Detecta filtración del prompt en la salida. |
| API key para `/recordatorios/hoy` | El endpoint expone datos personales; n8n la envía en `X-API-Key`. |
| Web sin framework de frontend (HTML/CSS/JS estático servido por FastAPI) | Simplicidad (constitución §2), sin `node` ni compilación, CSP estricta posible y código revisable. |
| Una tarea asyncio por sesión de chat | `stdio_client` de MCP usa anyio: entrar y salir del contexto en tareas distintas falla. La tarea dueña lo evita. |
| Rutina por botón con el planner (sin LLM) | La web no depende de la calidad del modelo local para su función principal. |

## 4. Componentes

### 4.1 core
- `config.Settings` (pydantic-settings, lee `.env`): `LLM_MODE`, `ANTHROPIC_API_KEY` (`SecretStr`), `ANTHROPIC_MODEL`, `OLLAMA_HOST`, `OLLAMA_MODEL`, `GYMCOACH_DB_PATH`, `API_KEY`.
- `models`: enums (`Nivel`, `Objetivo`, `Dia`, `Equipo`, `GrupoMuscular`, `Medida`), `SocioIn`, `Socio`, `Ejercicio`, `ItemRutina`, `DiaRutina`, `ProgresoIn`, etc.
- `repositorio.Repositorio`: CRUD de socios, ejercicios, rutina, progreso; transacciones; `init_db` + semilla idempotente.
- `planner.construir_rutina(socio, catalogo)`: reglas por nivel/objetivo/días/equipo (ver spec RF-08…RF-12).
- `validacion.validar_rutina(socio, dias, catalogo)`: reglas RF-13; usada por `guardar_rutina`.
- `recordatorios.recordatorios_del_dia(repo, fecha)`.

### 4.2 mcp_server
- `GymService(repo, scope_socio_id)`: una función por tool; llama a `_autorizar(socio_id)`.
- `create_server(db_path, scope_socio_id)` registra las 7 tools con tipos pydantic en la firma. Errores de dominio → `ToolError` con mensaje seguro; excepciones inesperadas → mensaje genérico + log.

### 4.3 agent
- `llm/base.py`: `Message`, `ToolCall`, `ToolSpec`, `LLMResponse`, `LLMClient` (Protocol). `anthropic_client.py` y `ollama_client.py` traducen al formato del proveedor. `factory.crear_llm(settings)`.
- `mcp_gateway.McpGateway`: sesión MCP por stdio; lista blanca; fuerza `socio_id`; elimina `socio_id` del esquema que ve el LLM.
- `delimitadores`: `envolver_dato(texto, nonce, etiqueta)` neutraliza marcadores falsos.
- `guardrails`: `revisar_entrada(texto)` → `Veredicto` (`OK | MEDICO | INYECCION`); `revisar_salida(texto, canario)`.
- `skills`: carga de `SKILL.md` (frontmatter + cuerpo) y ensamblado del prompt de sistema.
- `agent.GymCoachAgent.responder(texto)`: guardrail de entrada → LLM ↔ tools (máx. N pasos) → guardrail de salida.
- `cli`: menú (registrarse / entrar), bucle de conversación.

### 4.4 api
`GET /recordatorios/hoy` con dependencia `verificar_api_key` (comparación en tiempo constante). Respuesta: lista de `Recordatorio`.

### 4.5 n8n
Schedule Trigger (07:00) → HTTP Request GET (`$env.GYMCOACH_API_URL`, `X-API-Key: $env.GYMCOACH_API_KEY`) → IF (`telegram_chat_id` no vacío) → HTTP Request POST a la Bot API de Telegram (`$env.TELEGRAM_BOT_TOKEN`).

### 4.6 web (v1.1)
- `web/rutas.py`: `APIRouter` con `/api/*`; `socio_id` sale de la sesión (cookie), nunca de la petición. Datos (rutina, progreso) vía `GymService(repo, scope=socio_id)`: **la misma autorización** que el servidor MCP.
- `web/sesiones.py`: `GestorSesiones` (token aleatorio → sesión, expiración por inactividad, máximo de sesiones) y `SesionAgente`: **una tarea asyncio por socio** que abre y cierra el `McpGateway` en la misma tarea (anyio exige entrar y salir de los *cancel scopes* en la misma tarea) y atiende los mensajes por una cola. Se crea al primer mensaje del chat, así rutina y progreso funcionan sin LLM.
- `web/limitador.py`: ventana deslizante en memoria. `web/seguridad.py`: cabeceras (CSP estricta) y anti-CSRF (`X-Requested-With`).
- `web/static/`: `index.html`, `app.js`, `styles.css`. Sin frameworks ni compilación; el DOM se construye con `textContent`.
- Se monta desde `api.main.create_app` (mismo proceso y puerto que `/recordatorios/hoy`).

## 5. Flujo de generación de rutina

1. Socio: "quiero mi rutina". Guardrail OK → LLM decide llamar `generar_rutina` (tool local).
2. Tool local: `obtener_socio` (MCP) + `listar_ejercicios` (MCP) → `construir_rutina` → `guardar_rutina` (MCP, valida de nuevo) → devuelve la rutina al LLM.
3. El LLM resume la rutina al socio (el resultado llega delimitado como dato).

## 6. Estrategia de pruebas

| Área | Archivo | Tipo |
|---|---|---|
| Modelos / validación | `test_models.py` | unitarias |
| Repositorio / semilla | `test_repositorio.py` | unitarias (SQLite en `tmp_path`) |
| Planner y validación de rutinas | `test_planner.py`, `test_validacion_rutina.py` | unitarias |
| Tools MCP (incluye scope) | `test_mcp_tools.py` | integración (FastMCP `call_tool`) y stdio real |
| Guardrails y delimitadores | `test_guardrails.py`, `test_delimitadores.py` | unitarias |
| Ataques de inyección | `test_ataques.py` | agente con LLM falso |
| LLM adapters / factory | `test_llm.py` | `httpx.MockTransport` |
| API | `test_api.py` | `TestClient` |
| Web (sesiones, CSRF, aislamiento, chat, límites) | `test_web.py` | `TestClient` + LLM falso |
| n8n / skills / secretos | `test_artefactos.py` | estáticas |

## 7. Riesgos

- Un LLM local pequeño puede ignorar el formato de tools → por eso el planner es determinista y los guardrails no dependen del LLM.
- Los heurísticos de guardrail pueden tener falsos positivos/negativos → son una capa más; la autorización real es por código.
