# API

Los `POST/PUT/DELETE` de la web exigen la cabecera `X-Requested-With: gymcoach`. La sesión es una cookie HttpOnly.

| Método y ruta | Acceso | Descripción |
|---|---|---|
| POST `/api/registro`, `/api/entrar`, `/api/salir` | público | Cuenta con correo y contraseña |
| GET `/api/google/estado`, `/entrar`, `/callback`; POST `/api/google/completar` | público | Acceso con Google |
| GET `/api/yo`, PUT `/api/perfil`, GET `/api/opciones` | socio | Perfil |
| GET `/api/rutina`, POST `/api/rutina/generar`, GET `/api/rutina/alternativas`, POST `/api/rutina/cambiar` | socio | Rutina |
| GET/POST `/api/progreso`, POST `/api/series`, GET `/api/cargas` | socio | Progreso y récords |
| GET/POST/DELETE `/api/descarga` | socio | Semana de descarga |
| GET `/api/nutricion`, GET `/api/diario`, POST/DELETE `/api/diario/comida`, PUT `/api/diario/agua` | socio | Nutrición y diario |
| GET/POST `/api/medidas`; GET/POST `/api/fotos`; GET/DELETE `/api/fotos/{id}` | socio | Medidas y fotos |
| GET `/api/telegram`, POST `/api/telegram/codigo`, `/desvincular` | socio | Vincular Telegram |
| POST `/api/chat` | socio | Devuelve `{respuesta, agentes}` |
| POST `/api/admin/entrar`, `/salir`; GET `/api/admin/estado`, `/resumen`, `/socios`, `/socios/{id}` | entrenador | Panel |
| GET `/recordatorios/hoy`, `/recordatorios/resumen-semanal` | `X-API-Key` | n8n |

## Tools MCP
`crear_socio` (no disponible para el LLM), `obtener_socio`, `listar_ejercicios`, `guardar_rutina`, `obtener_rutina`, `registrar_progreso`, `consultar_progreso`, `consultar_cargas`. Tool local: `generar_rutina`.
