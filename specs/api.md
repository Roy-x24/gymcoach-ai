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
| GET `/api/reporte` | socio | Resumen y registros de los últimos 7 días |
| GET/POST `/api/medidas`; GET/POST `/api/fotos`; GET/DELETE `/api/fotos/{id}` | socio | Medidas y fotos |
| GET `/api/telegram`, POST `/api/telegram/codigo`, `/desvincular` | socio | Vincular Telegram |
| POST `/api/chat` | socio | Devuelve `{respuesta, agentes}` |
| GET `/api/admin/yo`, `/resumen`, `/socios`, `/socios/{id}`, `/socios.csv`, `/usuarios`, `/roles`, `/actividad`; POST `/usuarios`, `/roles`, `/socios/{id}/rutina`; PUT `/socios/{id}`, `/usuarios/{id}/rol`, `/usuarios/{id}/acceso`, `/roles/{nombre}`; DELETE `/socios/{id}`, `/roles/{nombre}` | sesión con el permiso de cada ruta | Panel de administración |
| GET `/recordatorios/hoy`, `/recordatorios/resumen-semanal` | `X-API-Key` | n8n |

## Tools MCP
`crear_socio` (no disponible para el LLM), `obtener_socio`, `listar_ejercicios`, `guardar_rutina`, `obtener_rutina`, `registrar_progreso`, `consultar_progreso`, `consultar_cargas`. Tool local: `generar_rutina`.

| Rutas | Acceso | Uso |
|---|---|---|
| GET `/api/gimnasio`; POST `/api/gimnasio/mensajes` (10 por hora), `/mensajes/leidos`; POST/DELETE `/api/gimnasio/clases/{id}/reserva`, `/espera` | socio | Membresía, clases, visitas, afluencia y mensajes |
| GET `/api/admin/socios/{id}/gimnasio`, `/ejercicios`; PUT `/rutina`; POST `/mensajes`, `/pagos`; GET/POST/DELETE `/api/admin/clases` (`semanas`, de 1 a 12) | permiso de cada acción | Gestión del gimnasio |
| GET/POST `/api/admin/asistencia`; DELETE `/api/admin/asistencia/{socio_id}` | `asistencia.registrar` | Entradas de hoy |
| GET `/api/admin/vencimientos`; POST `/api/admin/socios/{id}/vencimiento` | `pagos.gestionar` | Membresías por vencer y su aviso |
| GET/POST `/api/admin/mensajes`; GET `/api/admin/socios/{id}/mensajes`; POST `/mensajes/leidos` | `mensajes.enviar` | Conversaciones y aviso a todos |
| POST `/api/recuperar`, `/api/restablecer` | público con límite de intentos | Recuperar contraseña |
