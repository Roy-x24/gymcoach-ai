# Plan – v1.9 y v1.10

Un solo gimnasio en Panamá, sin cobros en línea. Aprobado por el dueño el 2026-12-28.

## Arquitectura
Se mantiene FastAPI + SQLite + MCP + web sin framework: está probada y basta para un gimnasio.

```
Navegador ─ cookie ─> web/ ─┐
Telegram ─> telegram_bot/ ──┼─> mcp_server/services.py ─> core/ ─> SQLite (data/gymcoach.db)
Agente ─> servidor MCP ─────┘
Modo demostración ─> la misma app con su propia base (data/demo/demo.db)
```

| Carpeta | Responsabilidad |
|---|---|
| `core/` | Reglas de negocio, base de datos, migraciones y copias |
| `mcp_server/` | Autorización por socio y herramientas del agente |
| `agent/` | Orquestador, especialistas, guardrails y evaluación |
| `web/` | Rutas, sesiones, permisos y páginas |
| `scripts/` | Tareas del dueño por consola |

## Base de datos nueva
| Tabla | Para qué |
|---|---|
| `rutinas_historial` | Conservar las rutinas anteriores y poder volver a ellas |
| `metas` | Peso, carga o constancia con fecha límite |
| `lista_espera` | Turno para clases llenas |
| `asistencias` | Entradas al gimnasio, una por socio y día |

La versión del esquema se guarda en `PRAGMA user_version`. Antes de migrar una base con datos se hace una copia.

## Reglas
Están en `specs/constitution.md` y `specs/business-rules.md`. Las de trabajo, en `CLAUDE.md`.

## Fases
| Fase | Contenido | Criterio de listo |
|---|---|---|
| 0 | Documentos, skills, lint y tipos | Una sesión nueva puede continuar solo con los documentos |
| 1 | Migraciones y copias | Una prueba restaura una copia con fotos y una base antigua migra sin perder datos |
| 2 | Rediseño y modo demostración | Se usa a 375 px, en escritorio y con teclado; la demostración no toca la base real |
| 3 | Historial de rutinas y metas | Se restaura una rutina validándola otra vez; las metas calculan su avance con datos reales |
| 4 | Lista de espera y entradas al gimnasio | Las pruebas impiden superar el cupo y registrar dos entradas el mismo día |
| 5 | Confirmaciones, avance en vivo y evaluación | El agente no cambia datos sin un «sí» |
| 6 | Seguridad y revisión final | Pasan pruebas, tipos, lint y navegador |

## v1.10
Pedida por el dueño el 2026-12-28: quitar el QR, mejorar el diseño y añadir requisitos. Los requisitos son RF-29 a RF-35 de `specs/spec.md`.
