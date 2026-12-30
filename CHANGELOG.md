# Historial de cambios

## 1.0 – 2026-12-01
- Agente de consola, servidor MCP, skills, recordatorios con n8n y Telegram.

## 1.1 – 2026-12-01
- Interfaz web; filtro de herramientas por intención; corrección del bucle del agente.

## 1.2 – 2026-12-01
- Cargas y récords, nutrición orientativa, bot de Telegram, resumen semanal, PWA.
- Entreno guiado, logros, perfil editable, fichas con demo animada, landing.

## 1.3 – 2026-12-02
- Calentamiento, cambio de ejercicio, semana de descarga, diario, medidas y fotos, panel de entrenador.

## 1.4 – 2026-12-02
- Cuentas con correo y contraseña, acceso con Google, sexo en el perfil.

## 1.5 – 2026-12-02
- Multiagentes: orquestador, entrenador, analista, técnico y revisor.
- RAG sobre las fichas de ejercicios.
- Specs, modelo de datos, arquitectura final y AI log.

## 1.6 – 2026-12-02
- Resource y prompt MCP, RAG con embeddings, CI en GitHub Actions, frase con IA en el resumen de n8n, trazabilidad y flujo de agentes de desarrollo.

## 1.7 – 2026-12-04
- Animaciones de los 37 movimientos de calentamiento y estiramiento (botón «Ver»).

## 1.8 – 2026-12-13
- El chat muestra qué hizo cada agente en cada respuesta.
- Dictado por voz en el chat (lo procesa el navegador; el mensaje no se envía solo).
- Reporte semanal imprimible o en PDF.
- Un solo inicio de sesión con roles (socio y admin); se elimina la clave aparte del panel.
- Panel de entrenador: buscador, orden, «necesitan atención», reparto por objetivo y nivel, evolución del peso y exportar CSV.
- Roles y permisos: crear roles, asignarlos, gestionar usuarios y socios, y registro de actividad.
- Rutina asignada por el entrenador, mensajes al socio, membresías y pagos, clases con cupo y recuperación de contraseña por correo.

## 1.9 – sin publicar
- El agente pide confirmación antes de guardar y muestra el antes y el después. El chat enseña cada paso en vivo.
- Historial de rutinas con restauración, y metas de peso, carga o constancia.
- Lista de espera para clases llenas.
- Demostración para el dueño, con datos inventados y base aparte.
- Rediseño sobrio de la portada, la app y el panel; navegación con teclado y ajustes para celular.
- Copias diarias, restauración y migraciones versionadas.
- Evaluación automática del agente, lint, tipos y `scripts.verificar`.
- Corrección: preguntar «¿cómo voy?» ya no responde que no hay registros cuando el modelo pide solo los de hoy.

## 1.10 – sin publicar
- Se quitan el pase con QR, la lectura con cámara y la dependencia `segno`. La recepción registra la entrada buscando al socio por su nombre y puede anular la de hoy.
- La app abre en «Hoy»: entreno, semana, membresía, próxima clase y mensajes sin leer.
- Membresías vencidas o por vencer en el panel, con aviso en un clic.
- El socio puede responder a su entrenador, y el gimnasio puede avisar a todos.
- Clases que se repiten hasta 12 semanas.
- Visitas del mes y afluencia por hora.
- Diseño: menú lateral en el panel, barra inferior en el celular, listas en lugar de tarjetas y un ejercicio animado en la portada.
- Corrección: la ficha del socio mostraba «30 kg» en ejercicios sin peso; ahora dice segundos o repeticiones.
