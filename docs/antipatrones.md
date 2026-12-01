# Antipatrones evitados

Cada fila indica el antipatrón, cómo se evitó y **cómo se verifica** (prueba automática o medición).

| Antipatrón | Cómo se evitó | Verificación |
|---|---|---|
| **Código duplicado** | Las reglas de dominio (niveles, días máximos, validación de rutinas, alias de tipo como `Nombre`, `PesoKg`) viven una sola vez en `core/`. Servidor MCP, agente, CLI y API las reutilizan. El CLI valida con `TypeAdapter` sobre los mismos alias que usan las tools. | Revisión: `mcp_server/` y `api/` solo orquestan; `core/models.py` es la única definición de rangos. |
| **Funciones gigantes** | Meta de la constitución: < 40 líneas. `create_server` llegó a 114 líneas y se dividió en `_registrar_socios`, `_registrar_rutinas` y `_registrar_progreso`. | Medición con `ast` sobre `core/ agent/ mcp_server/ api/ web/`: **177 funciones (incluida `web/`), la mayor mide 39 líneas**, ninguna llega a 40. |
| **Secretos hardcodeados** | Claves solo en `.env` (en `.gitignore`); `.env.example` con valores vacíos; `SecretStr` en `Settings`; n8n usa `$env.*`. | `test_artefactos.py`: búsqueda de patrones de claves en todo el repo, `.env.example` vacío, `.env` ignorado, workflow sin secretos. |
| **Falta de validación** | Todo parámetro de tool se valida con pydantic (rangos, longitudes, enums cerradas, fechas no futuras); rutinas validadas contra días/equipo/nivel; SQL parametrizado; `extra="forbid"` en la base común `_Base` de los modelos. | `test_models.py`, `test_validacion_rutina.py`, `test_mcp_tools.py` (CA-02, CA-07, CA-09). |
| **Falta de manejo de errores** | Jerarquía `GymCoachError` (`core/errors.py`) con mensajes seguros; `@_seguro` en cada tool; el agente captura errores de tools y del LLM (`LLMError`) sin romper la conversación ni dejar el historial a medias. | `test_error_del_llm_no_deja_el_historial_a_medias`, `test_mcp_tools.py`, `test_llm.py`. |
| **`except:` desnudo / tragar excepciones** | Solo se capturan tipos concretos; los `except Exception` son deliberados (marcados `noqa: BLE001`), registran en log y devuelven un mensaje genérico. | Medición con `ast`: **0 `except` desnudos**. |
| **Números mágicos** | Constantes con nombre (`MAX_PASOS`, `MAX_ENTRADA`, `NOTAS_MAX`, `SERIES_MAX`, `VENTANA_FRAGMENTO`, `SERIES_POR_NIVEL`, …). | Revisión de código. |
| **Inyección SQL** | `sqlite3` con consultas parametrizadas; ningún SQL se construye con texto del usuario. | `test_repositorio.py`, `test_mcp_tools.py`. |
| **Confiar en el LLM para autorizar** | La autorización se impone en código (agente y servidor), no en el prompt. | `test_ataques.py` (CA-11). |
| **Ejecución dinámica (`eval`/`exec`/`subprocess`)** | No se usa en `core/`, `agent/`, `mcp_server/`, `api/` ni `web/`. | `test_el_codigo_no_ejecuta_comandos_ni_evalua_texto`. |
| **XSS / inyección de HTML en el frontend** | El JS construye el DOM con nodos de texto (`textContent`); no usa `innerHTML`, `eval` ni `document.write`; CSP `script-src 'self'` sin `unsafe-inline`; el HTML no tiene scripts ni estilos en línea. | `test_web.py`: pruebas estáticas del HTML/JS y navegador real (nota `<img onerror=…>` mostrada como texto, sin diálogos). |
| **Sobreingeniería** (RAG, ORM, colas, frameworks de agentes) | `sqlite3` + filtros exactos para el catálogo; HTTP directo (`httpx`) tras un `Protocol LLMClient`; 6 dependencias directas y `pytest` solo en desarrollo. | `requirements.txt`, `requirements-dev.txt`; `specs/constitution.md` §2. |
| **Duplicar el armado del agente (consola y web)** | `agent/fabrica.py::crear_agente` crea nonce, canario, prompt y agente; lo usan el CLI y la web. | `test_ataques.py`, `test_web.py`. |
| **Acoplamiento a un proveedor de LLM** | `LLMClient` (Protocol) con adaptadores Anthropic y Ollama y una *factory*; el agente solo conoce el protocolo. | `test_llm.py` (CA-18). |
| **Estado global / conexiones compartidas** | Una conexión SQLite por operación (`with transaccion(ruta)`, con commit/rollback y cierre garantizado); `Settings` cacheada solo como lectura. | `test_repositorio.py`, `test_api.py`. |
| **Falta de tipado y documentación** | Anotaciones de tipo y docstrings en los módulos públicos. | Revisión; `from __future__ import annotations` (salvo `server.py`, que necesita anotaciones reales para el esquema de FastMCP, documentado en su cabecera). |
| **Funcionalidad sin pruebas** | Cada criterio de aceptación de `spec.md` se traza a pruebas; las tareas solo se marcan `[x]` si pasan. | `pytest`: 207 pruebas en verde, sin red ni LLM real. |

## Antipatrón detectado y corregido durante la revisión final

Al medir el tamaño de las funciones (T-28) se encontró `create_server` con **114 líneas**, que contradecía la constitución. Se refactorizó en tres funciones de registro por dominio sin cambiar el comportamiento y se re-ejecutaron las pruebas del servidor MCP y de ataques (37 en verde) y después toda la suite.

También se corrigió una codificación rota (`aquÃ­`) en un comentario de `.env.example`.

Al añadir la web (v1.1) se repitió la medición (`_rutas_sesion` rozaba las 40 líneas y se extrajo `/api/opciones`) y la prueba estática de "sin ejecución dinámica" se amplió a `web/`.

## Cómo repetir la medición

```powershell
python -c "import ast,pathlib;r=[];[r.append((n.end_lineno-n.lineno+1,f'{f}:{n.name}')) for d in ('core','agent','mcp_server','api','web') for f in pathlib.Path(d).rglob('*.py') for n in ast.walk(ast.parse(f.read_text(encoding='utf-8'))) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))];r.sort(reverse=True);print(len(r),r[:3])"
```
