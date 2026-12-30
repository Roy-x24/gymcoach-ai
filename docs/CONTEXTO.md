# Contexto

## Estado
v1.9 guardada en la rama `fix/rutina-de-hoy` (commit `8c31db0`). v1.10 terminada en la misma rama, **sin commit**. Plan: `docs/PLAN.md`.

| Fase | Estado |
|---|---|
| 0 Documentos y herramientas | lista |
| 1 Migraciones y copias | lista |
| 2 Rediseño y demostración | lista |
| 3 Historial y metas | lista |
| 4 Espera y entradas | lista |
| 5 Agente | lista |
| 6 Revisión final | lista |
| v1.10 Sin QR, diseño y RF-29 a RF-35 | lista |

## Decisiones
- Un solo gimnasio, en Panamá, sin cobros. Vender a varios exigiría separar los datos por gimnasio.
- El chat muestra en vivo los pasos de los agentes, y el texto solo después del control de salida.
- La demostración usa una base aparte.
- `docs/SEGURIDAD.md` es `docs/seguridad.md`: Windows no distingue mayúsculas.
- Las escrituras del agente son propuestas (`agent/propuestas.py`); solo un «sí» claro las ejecuta.
- Las páginas de demostración mandan `X-GymCoach-Demo`: si la demostración vence, el servidor responde 401 y nunca datos reales.
- `scripts.evaluar` no corre en CI: con un modelo de pago tiene costo.
- El dueño pidió quitar el QR (2026-12-28). La entrada se registra por nombre; no volver a proponerlo.
- Lo que comparten la app, el panel y la portada está en `web/static/base.js`, que se carga primero.
- La skill `webapp-testing` no se instaló: ejecuta comandos y ya hay navegador.

## Pendientes del dueño
- `test/socios-gymcoach.csv` es una exportación de socios. No se sube a git; decidir si se borra.
- `segno` ya no se usa. Sigue instalado en `.venv` y no molesta; se quita con `pip uninstall segno`.

## Sin comprobar
- Un celular real: el tamaño se probó en el navegador, a 360 y 375 px.
- Los PDF y las láminas de la entrega no se actualizaron con la v1.10.
- Correo, Google y Telegram con cuentas reales.
- El modelo local a veces resume mal el progreso, aunque recibe los datos correctos. Ver `python -m scripts.evaluar`.

## Siguiente paso
Esperar a que el dueño pruebe la v1.10 y pida los commits: una rama, uno por tarea, sin las skills.

## Bitácora
- 2026-12-28: plan aprobado; skills instaladas desde commits fijos; 480 pruebas pasaban antes de empezar.
- 2026-12-28: fases 0 a 6 terminadas. `scripts.verificar` pasa completo. Revisado en navegador a 360, 375 y 1280 px, en claro y oscuro.
- 2026-12-28: dos fugas de la demostración hacia los datos reales, corregidas con prueba: una cookie ajena con formato raro y una demostración vencida con la página abierta.
- 2026-12-28: la evaluación con el modelo local encontró que «¿cómo voy?» pedía solo los registros de hoy; corregido en `limpiar_argumentos`.
- 2026-12-29: v1.10. Fuera el QR; pantalla Hoy, entradas por nombre, vencimientos, mensajes en dos sentidos, aviso a todos, clases repetidas y afluencia. Rediseño de la app, el panel y la portada, revisado en navegador con datos inventados.
