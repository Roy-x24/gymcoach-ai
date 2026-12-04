# Proceso de desarrollo con IA

n> Bitácora de las primeras versiones. Lo posterior (cuentas, multiagentes, RAG) está en `specs/ai-log.md`.
El proyecto se desarrolló con **Claude Code** como asistente de ingeniería, siguiendo **Spec-Driven Development (SDD)**: la IA no empezó escribiendo código, sino especificaciones que luego gobernaron la implementación y las pruebas. El orden fue el de `specs/constitution.md` §5: constitución → spec → plan → tareas → código → pruebas → documentación.

> Rol de cada parte: la persona define el alcance, los entregables y las restricciones y revisa los resultados; la IA redacta, implementa, ejecuta las pruebas y propone correcciones. Las decisiones de diseño se registran abajo con su motivo.

## Fase 1 – Especificación (T-01 a T-04)

**Qué hizo la IA:** a partir del enunciado redactó los cuatro documentos de `specs/`.

| Documento | Contenido y uso posterior |
|---|---|
| `constitution.md` | Principios no negociables: seguridad primero, simplicidad, pruebas, calidad, SDD. Sirvió de criterio para descartar opciones (p. ej. RAG, ORM, colas). |
| `spec.md` | Modelo de datos, 21 requisitos funcionales (RF), 8 de seguridad (RS) y 21 criterios de aceptación (CA) en formato Dado/Cuando/Entonces. Cada CA se trazó a pruebas. |
| `plan.md` | Arquitectura, decisiones clave, estrategia de pruebas y riesgos. |
| `tasks.md` | 28 tareas ordenadas por dependencias; cada una se marca `[x]` solo cuando está implementada **y** sus pruebas pasan. |

**Decisiones de esta fase**

- *Alcance cerrado:* se dejó explícito lo que **no** se hace (médico, dietas, cobros, web, despliegue) para que el agente y las skills lo rechacen de forma consistente.
- *Autenticación por ID de socio:* se aceptó como simplificación local y se documentó como riesgo residual en lugar de añadir contraseñas fuera del alcance.
- *Telegram como canal principal* (correo documentado como alternativa): menos configuración que SMTP y credenciales por variable de entorno.

## Fase 2 – Base y dominio (T-05 a T-11)

**Qué hizo la IA:** entorno (`requirements*.txt`, `.gitignore`, `.env.example`, `pytest.ini`), modelos pydantic, catálogo semilla de ~30 ejercicios, SQLite, validación y *planner*.

**Decisiones**

- **SQLite con `sqlite3` y SQL parametrizado, sin ORM.** Simplicidad y menor superficie de inyección SQL.
- **Alias de tipo pydantic reutilizables** (`Nombre`, `PesoKg`, …) que se usan en las firmas de las tools y en el CLI: una sola definición de rangos (evita duplicación).
- **Planner determinista** (`core/planner.py`) en lugar de pedirle al LLM que invente la rutina. *Motivo:* un modelo local pequeño puede producir rutinas inválidas; con el planner la rutina siempre cumple nivel/objetivo/días/equipo y el LLM solo conversa y explica. `guardar_rutina` sigue validando cualquier rutina editada.
- **Sin RAG:** el catálogo es una tabla consultada con filtros exactos.

## Fase 3 – Servidor MCP (T-12 a T-14)

**Qué hizo la IA:** `GymService` (lógica + autorización) separado de `server.py` (FastMCP) para poder probar la lógica sin transporte, y pruebas que incluyen un **servidor real por stdio**.

**Decisiones**

- **Scope por socio dentro del servidor** (`GYMCOACH_SCOPE_SOCIO_ID`): el aislamiento no depende del agente (defensa en profundidad). `crear_socio` se deshabilita en modo con scope.
- **Errores seguros:** dominio → mensaje claro; excepción inesperada → mensaje genérico y detalle solo al log.

## Fase 4 – Agente (T-15 a T-21)

**Qué hizo la IA:** abstracción de LLM (Anthropic y Ollama por HTTP con `httpx` tras un `Protocol`), guardrails, delimitadores, carga de skills, puerta MCP con lista blanca, bucle del agente, CLI y las pruebas de ataque.

**Decisiones**

- **Guardrails deterministas antes del LLM.** El rechazo de consejos médicos/dietas e inyecciones es fiable, testeable y no consume el modelo; el prompt de sistema es solo una segunda capa.
- **Nonce por sesión en los delimitadores** y **canario** en el prompt para detectar filtraciones.
- **El LLM nunca ve ni elige `socio_id`:** se elimina del esquema de las tools y la puerta lo inyecta; si el LLM manipulado envía otro, se deniega (no se corrige en silencio).
- **`crear_socio` fuera de la lista blanca del LLM:** solo el CLI crea cuentas.
- **Las skills son carpetas con `SKILL.md`** cargadas e incorporadas al prompt; la skill `reglas-de-seguridad` refuerza lo que el código ya impone.
- **LLM falso en las pruebas** (`tests/fakes.py`): permite simular un modelo "manipulado" que intenta robar datos de otro socio sin red ni API key.

## Fase 5 – API y n8n (T-22 y T-23)

**Qué hizo la IA:** FastAPI mínimo, workflow de n8n exportable y pruebas estáticas del JSON.

**Decisiones**

- **`X-API-Key` obligatoria** en `/recordatorios/hoy` (expone datos personales), comparada en tiempo constante y con *fail-closed* (503 si no hay clave configurada). El enunciado no la pedía; se añadió por el principio de mínimo privilegio.
- **Sin `/docs` ni OpenAPI públicos.**
- **El mensaje del recordatorio se compone en el servidor;** n8n solo lo reenvía, de modo que el flujo no depende de plantillas con datos del socio.
- **Credenciales en variables de entorno de n8n** (`$env.*`), nunca en el JSON.

## Fase 6 – Documentación y cierre (T-24 a T-28)

**Qué hizo la IA en la revisión final**

1. **Auditó el repositorio contra `tasks.md`:** T-01…T-23 estaban hechas y con 165 pruebas en verde; faltaban README y los tres documentos (T-24 a T-27) y la verificación final (T-28).
2. **Midió el código en lugar de afirmarlo:** con `ast` encontró `create_server` con **114 líneas** (contra la meta de < 40 de la constitución) y lo dividió en tres funciones; 0 `except` desnudos.
3. **Detectó una codificación rota** (`aquÃ­`) en `.env.example` y la corrigió.
4. **Verificó los ejemplos del README** contra los guardrails reales antes de documentarlos.
5. **Detectó una imprecisión en `plan.md`** (`repo.conexion()` no existe; es `transaccion(ruta)`) y corrigió primero la especificación, como exige SDD, y luego los documentos.
6. **Ejecutó una verificación end-to-end real:** servidor MCP lanzado por stdio, creación de dos socios, generación de rutina, registro de una nota maliciosa, intento de leer datos de otro socio (bloqueado), tool no permitida (bloqueada) y API real con uvicorn (401 sin clave, 200 con clave, solo entrena hoy quien corresponde).

## Fase 7 – Interfaz web (v1.1)

Tras la entrega se pidió una interfaz web, que el alcance original **excluía**. Siguiendo SDD, **primero se cambió la especificación** y luego el código.

**Qué hizo la IA:** actualizó constitución, spec (RF-22…28, RS-09…12, CA-22…30), plan y tareas (T-29…T-35); implementó el paquete `web/`, el frontend estático y `tests/test_web.py`; lo probó contra un servidor real y un navegador real.

**Decisiones**

- **HTML/CSS/JS estático servido por FastAPI, sin framework ni compilación.** Cabe en una CSP estricta y se puede auditar de una lectura.
- **El `socio_id` nunca viene del cliente:** sale de la cookie de sesión. Los datos van por `GymService` con scope (misma autorización que MCP) y el chat reutiliza el agente completo.
- **Una tarea asyncio por sesión de chat.** `stdio_client` de MCP (anyio) exige abrir y cerrar el contexto en la misma tarea; mantener la puerta abierta entre peticiones HTTP distintas lo rompe. La tarea dueña atiende una cola de mensajes.
- **Rutina por botón sin LLM:** la función principal no depende de la calidad del modelo local.
- **`agent/fabrica.py`:** se extrajo el armado del agente que antes vivía en el CLI para no duplicarlo en la web.
- **Seguridad añadida por el nuevo vector:** cookie `HttpOnly`/`SameSite=Strict`, anti-CSRF por cabecera, CSP sin `unsafe-inline`, límites de intentos, expiración y tope de sesiones, errores sin eco del valor recibido.
- **Autenticación:** se mantuvo el ID de socio (sin contraseña) y se documentó como riesgo residual, con la advertencia de no exponerlo a internet. Añadir contraseñas cambiaría el modelo de datos y quedó como siguiente paso.

**Verificación (no solo pruebas unitarias):** servidor uvicorn real en Windows con Ollama y MCP por subproceso; formulario de registro, chat, generación de rutina, progreso con gráfico y vista móvil en Edge controlado por DevTools; una nota `<img onerror=alert(1)>` se mostró como texto sin ejecutar nada.

**Hallazgo con un modelo local pequeño (`qwen2.5:3b`):** a veces responde "aquí está tu registro" sin llamar a la tool, o resume mal una rutina (dijo "30 repeticiones" para 2×15). Por eso la web ofrece rutina y progreso **sin LLM** como fuente de verdad, y el chat es complementario.

## Qué se verificó y qué no

| Verificado automáticamente | No verificado en este entorno |
|---|---|
| 207 pruebas pytest (sin red ni LLM real), 42 de ellas de la web | Conversación con un LLM real: los adaptadores se prueban con `httpx.MockTransport`, no contra Anthropic ni Ollama en la suite. |
| Servidor MCP real por stdio, scope y lista blanca | Importación y ejecución del workflow en una instancia real de n8n y envío real por Telegram (solo se valida su estructura y la ausencia de secretos). |
| API y web reales con uvicorn y Edge (DevTools) | Calidad de las respuestas conversacionales de un modelo local concreto. |

## Lecciones sobre el uso de IA

- **Especificar primero reduce la reescritura:** los criterios de aceptación se convirtieron directamente en pruebas.
- **No delegar la seguridad en el modelo:** lo importante (aislamiento, validación, lista blanca) se implementó en código determinista; el LLM es una pieza no confiable dentro del sistema.
- **Medir en vez de suponer:** la afirmación "no hay funciones gigantes" era falsa hasta que se midió.
- **La IA puede equivocarse en los detalles de sus propios documentos** (nombres de funciones, cuentas): por eso las afirmaciones de los docs se contrastaron con el código.
- **Revisión humana imprescindible** en: alcance, riesgos aceptados (autenticación por ID) y credenciales reales de Telegram/Anthropic, que la IA nunca maneja.
