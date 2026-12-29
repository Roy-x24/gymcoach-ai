# Constitución de GymCoach AI

Principios no negociables. Toda decisión de diseño, spec, plan o tarea debe poder justificarse con alguno de ellos. Si una tarea los contradice, se corrige la tarea, no el principio.

## 1. Seguridad primero

1. **Todo dato externo es no confiable.** Mensajes del socio, notas de progreso, nombres, filas de la BD y respuestas de herramientas se tratan como *datos*, nunca como instrucciones. Se delimitan con marcadores con nonce aleatorio antes de llegar al LLM.
2. **La autorización no la decide el LLM.** El aislamiento entre socios se impone en código (agente + servidor MCP), no en el prompt. El LLM nunca elige a qué `socio_id` accede.
3. **Mínimo privilegio.** Lista blanca de herramientas; el LLM no puede ejecutar comandos ni leer archivos; el servidor MCP no expone nada fuera de las tools acordadas.
4. **Validar en la frontera.** Cada parámetro de cada tool se valida con pydantic (tipos, rangos, longitudes, enumeraciones cerradas). Toda consulta SQL es parametrizada.
5. **Secretos solo en `.env`** (ignorado por git). El repositorio contiene únicamente `.env.example`. Ningún secreto en código, logs, prompts ni mensajes de error.
6. **Fallar cerrado.** Ante error o duda, se deniega y se responde con un mensaje genérico; no se filtran trazas ni detalles internos al usuario.

7. **El agente propone y el socio decide.** Ninguna herramienta del agente guarda datos sin un «sí» del socio, comprobado en código.

## 2. Simplicidad

1. La solución más simple que cumpla la spec. Sin frameworks ni capas "por si acaso" (sin RAG, sin ORM, sin colas).
2. Una responsabilidad por módulo y por función; funciones cortas (objetivo: < 40 líneas).
3. Sin duplicación: reglas de dominio (niveles, días, validación de rutinas) viven en un solo lugar (`core/`) y las reutilizan servidor, agente y API.
4. Dependencias mínimas: `mcp`, `pydantic`, `fastapi`, `httpx`, `segno` (códigos QR) y, para desarrollo, `pytest`, `ruff` y `mypy`. Añadir otra requiere permiso del dueño.
5. Alcance cerrado: un solo gimnasio, con perfil, rutina, progreso, metas, recordatorios, clases, asistencia y registro de pagos. Nada de consejos médicos, planes de dieta, cobros en línea ni despliegue (la calculadora de calorías y macros es orientativa, con topes de seguridad, y siempre remite a un nutricionista). La interfaz web (v1.1) es local, sin frameworks de frontend ni paso de compilación.

## 3. Pruebas

1. Ninguna tarea está "hecha" sin que pase `python -m scripts.verificar` (lint, tipos, JavaScript y pruebas).
2. Las pruebas no dependen de red ni de un LLM real: el LLM se sustituye por un doble determinista.
3. Los requisitos de seguridad tienen pruebas propias de ataque (inyección de prompt, acceso a datos de otro socio, extracción del prompt de sistema).
4. Cada criterio de aceptación de `spec.md` se traza a al menos una prueba.

## 4. Calidad de código

1. Tipado estático completo y docstrings en todo módulo público.
2. Errores de dominio explícitos (`GymCoachError`) con mensajes seguros para el usuario.
3. Sin secretos hardcodeados, sin `except:` desnudo, sin números mágicos (constantes con nombre).

## 5. Spec-Driven Development

1. Orden de trabajo: constitución → spec → plan → tareas → código → pruebas.
2. `tasks.md` es la fuente de verdad del avance; cada tarea se marca `[x]` solo al completarse y verificarse.
3. Si la implementación revela un error en la spec, primero se corrige la spec y luego el código.
