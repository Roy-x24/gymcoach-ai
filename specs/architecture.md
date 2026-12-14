# Arquitectura (final)

```mermaid
flowchart LR
  subgraph Clientes
    W[Web / PWA]
    T[Telegram]
    A[Panel /admin por roles]
    C[Consola]
  end
  subgraph API[FastAPI]
    AUTH[Login único: correo o Google]
    RBAC[Permisos por rol]
    GYM[Gimnasio: clases, pagos, mensajes]
    RUTAS[Rutas /api]
    BOT[Bot long polling]
  end
  subgraph Agentes
    G[Guardrails deterministas]
    O[Orquestador]
    E[Entrenador]
    P[Analista]
    X[Técnico + RAG]
    V[Revisor]
  end
  LLM[(Ollama local / Anthropic nube)]
  MCP[Servidor MCP: 8 tools, scope por socio]
  CORE[core: planner, progresión, nutrición]
  DB[(SQLite + fotos locales)]
  N8N[n8n + cron]

  W --> AUTH --> RUTAS
  A --> AUTH
  RUTAS --> RBAC
  RUTAS --> GYM --> DB
  AUTH --> SMTP[(Correo SMTP opcional)]
  T --> BOT
  C --> G
  RUTAS --> G
  BOT --> G
  G --> O
  O --> E & P & X
  E & P --> V
  X --> V
  O & E & P & X & V -.-> LLM
  E & P & X --> MCP --> CORE --> DB
  RUTAS --> CORE
  BOT --> CORE
  N8N -->|X-API-Key| RUTAS
  N8N --> T
```

## Agentes

| Agente | Rol | Herramientas |
|---|---|---|
| Orquestador | Elige especialista (reglas; si no bastan, el LLM) | ninguna |
| Entrenador | Rutina y ejercicios | `obtener_socio`, `listar_ejercicios`, `obtener_rutina`, `generar_rutina`, `guardar_rutina` |
| Analista | Progreso y cargas | `obtener_socio`, `consultar_progreso`, `registrar_progreso`, `consultar_cargas` |
| Técnico | Cómo se hace cada ejercicio, con RAG (BM25 sobre 38 fichas) | `listar_ejercicios` |
| Revisor | Contrasta la respuesta con los datos | ninguna |

Modalidad: **orquestador con especialistas** (enrutamiento) más **revisor** (evaluador). El revisor se activa por defecto solo con el modelo en la nube.

## Decisiones
- La seguridad no depende de los agentes: guardrails, filtro de intención, mínimo privilegio y scope del servidor MCP son código determinista.
- Planner, progresión y nutrición son deterministas; el LLM conversa y elige herramientas.
- RAG léxico (BM25) por defecto, suficiente para 38 documentos; embeddings locales opcionales con `RAG_EMBEDDINGS=true`.
- Un solo inicio de sesión; cada ruta del panel exige un permiso concreto y nadie puede dar uno que no tiene.
