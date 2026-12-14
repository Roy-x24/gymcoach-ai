# Guion de la presentación (máximo 4 minutos)

| Tiempo | Lámina | Qué decir |
|---|---|---|
| 0:00–0:30 | 1. GymCoach AI | Problema, outcome y solución. |
| 0:30–1:15 | 2. Arquitectura | De un agente a orquestador, especialistas y revisor; la seguridad es código determinista. |
| 1:15–2:00 | 3. Evidencias | Git (ramas, issues, PRs), pruebas con CI, specs y modelo de datos. |
| 2:00–2:45 | 4. AI Log | Roles, un error real del implementador y qué lo detuvo. |
| 2:45–4:00 | 5. Demo | Los seis pasos de la lámina; si falta tiempo, saltar Telegram. |

## Antes de entrar
- Abrir `Iniciar-GymCoach.bat` (doble clic) antes de salir.
- Docker Desktop, Ollama y la API encendidos; enviar un «hola» al chat para cargar el modelo.
- Sesión ya iniciada en una pestaña y Telegram abierto.
- Plan B si algo falla: capturas de cada paso.

## Preguntas probables
- **¿Por qué multiagentes?** Cada uno recibe solo sus herramientas e instrucciones; menos errores y menos riesgo.
- **¿Cómo decide el orquestador?** Reglas por palabras clave; si no bastan, pregunta al LLM.
- **¿Qué es MCP aquí?** El único camino de los agentes a los datos, limitado al socio de la sesión.
- **¿Qué es el RAG?** Se recuperan las fichas relevantes (BM25; los embeddings locales son opcionales) y se pasan al agente Técnico.
- **¿Cómo evitas inyección de prompts?** Guardrails, datos delimitados, lista blanca de herramientas y aislamiento en el servidor.
- **¿Qué falla todavía?** El modelo local de 3B a veces resume mal; el login con Google depende de la red.

## Novedades para mencionar (si hay tiempo)
- Un solo inicio de sesión con **roles y permisos**; el panel registra cada cambio.
- El entrenador **asigna rutinas**, escribe al socio y gestiona **membresías y clases**.
- El chat muestra **qué hizo cada agente**.

## Más preguntas probables
- **¿Cómo evitas que alguien se haga admin?** El registro rechaza el campo rol, el primer admin se asigna en el equipo, cada ruta comprueba el permiso y nadie puede dar uno que no tiene.
- **¿La app cobra?** No. Los pagos son un registro; no se guardan datos de tarjetas.
