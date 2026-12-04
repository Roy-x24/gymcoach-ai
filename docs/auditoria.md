# Auditoría funcional – 2026-12-04

Hecha por Claude Code a pedido del director, contra servidores reales con base de datos de prueba.

| Área | Resultado |
|---|---|
| Pruebas automatizadas (457) y sintaxis de los JS | Correcto |
| Páginas, registro, rutina, cambio de ejercicio, progreso, cargas, descarga, nutrición, medidas, diario, fotos, perfil, panel | 38 comprobaciones correctas |
| Chat con `llama3.2:3b`: orquestador, entrenador, analista, técnico y guardrails | Responde; 5–30 s por mensaje |
| Interfaz (pestañas, ficha con demo, entreno guiado, perfil) | Sin errores de JavaScript ni textos rotos |
| n8n: dos flujos activos y acceso a la API con su clave | Correcto (no se envió ningún mensaje de prueba) |
| Telegram | El token es válido (`getMe`); los comandos no se probaron a mano en esta auditoría |

## Observaciones
- El modelo local de 3B a veces añade comentarios fuera de lugar (p. ej. menciona la dieta al hablar del progreso).
- No se comprobó en esta auditoría: login con Google de extremo a extremo, instalación PWA ni envío real de recordatorios.
