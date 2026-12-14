# AI Development Log

Herramienta de desarrollo: **Claude Code** (modelos Claude). Rol humano: director del proyecto (define alcance, elige opciones, crea credenciales, prueba y decide qué se sube).

La bitácora detallada de la primera versión y la web está en `docs/proceso-ia.md`.

| Fecha | Pedido (humano) | Qué hizo la IA | Decisión o hallazgo |
|---|---|---|---|
| 2026-12-01 | Configurar n8n y Telegram; subir a GitHub | Workflow, script de vinculación, repositorio privado | Mensaje real entregado |
| 2026-12-01 | El chat falla y tarda | Corrigió bucle de tool calls; filtro de herramientas por intención | Modelo `llama3.2:3b` (GPU de 4 GB) |
| 2026-12-01 | Mejorar diseño, landing, más funciones | Entreno guiado, logros, perfil, 38 demos animadas | Animación propia en vez de videos |
| 2026-12-01 | «Se ve básica» | Cargas, nutrición, bot, PWA; después diario, fotos, panel, entreno inteligente | Se cambió el alcance de nutrición con topes de seguridad |
| 2026-12-02 | Login real y Google | Cuentas scrypt, OpenID Connect | La red bloqueaba YouTube y afectaba el inicio de sesión de Google |
| 2026-12-02 | Revisar la guía del proyecto | Auditoría: faltaban multiagentes, ramas, issues, PRs y documentos | Desde aquí: issue → rama → PR |
| 2026-12-02 | Empezar lo que falta | Orquestador, especialistas, revisor, RAG y documentos | El revisor con el modelo local de 3B empeoraba respuestas: solo en nube |
| 2026-12-13 | Ver a los agentes, voz y reporte | Actividad por agente, dictado del navegador, reporte imprimible | El dictado usa el servicio de voz del navegador, no es local |
| 2026-12-13 | Un solo login con roles y un panel funcional | Roles y permisos, usuarios, socios, actividad | Regla contra escalada de privilegios; la clave aparte del panel se eliminó |
| 2026-12-13 | Más funciones de gimnasio | Rutina asignada, mensajes, pagos, clases, recuperar contraseña | El correo queda desactivado hasta configurar SMTP |
| 2026-12-13 | Publicar el repositorio y preparar la entrega | Revisión de secretos en todo el historial, documentos y láminas | No se encontraron secretos |

## Errores de la IA detectados y corregidos
- Dos comentarios HTML sin cerrar dejaron la app en blanco (se añadió una prueba).
- La carpeta de fotos no estaba en `.gitignore`.
- Los modelos pequeños enviaban «hoy» como fecha: se sanean los argumentos.

## Transparencia sobre el historial
Hasta el 2026-12-02 se trabajó directamente en `main`, sin issues ni PRs. No se reescribió el historial. Los commits con asistencia de IA llevan `Co-Authored-By`. Desde el 2026-12-13, a pedido del director, algunos no llevan esa línea: su descripción dice que los preparó un agente de IA.

## Limitaciones conocidas
- El modelo local de 3B a veces resume mal o llama mal a una herramienta.
- Las pruebas del login con Google usan respuestas simuladas; con cuentas reales ya hay accesos enlazados.
- La recuperación de contraseña por correo se probó con Gmail el 2026-12-13 (prueba manual del director).

## Flujo de agentes en el desarrollo (lab 16)
`python -m tools.flujo_agentes proponer|revisar`: **Planificador** e **Implementador** (y luego **Revisor**) con `qwen2.5-coder:3b`,
requisito leído por MCP (`tools/mcp_requisitos.py`), trazas en `evidencias/`. Se usó para el resource y el prompt MCP. La propuesta tenía
errores y se corrigió (ver `evidencias/02b_decisiones.md`). CI en `.github/workflows/ci.yml`.

## Fusión de los PRs
El 2026-12-02 el director pidió a Claude Code fusionar los PRs #2, #5, #7 y #9. No hubo revisión humana línea por línea antes de la fusión.

El 2026-12-04 el director pidió a Claude Code fusionar los PRs #10 y #12, sin revisión humana línea por línea antes de la fusión. El 2026-12-13 el director indicó que sí hizo una revisión humana.

El 2026-12-13 el director pidió subir la v1.8 y publicar el repositorio; Claude Code fusionó el PR #14 sin revisión humana línea por línea antes de la fusión.
