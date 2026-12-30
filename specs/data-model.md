# Modelo de datos

SQLite, generado a partir de `core/db.py`. Las fotos se guardan en `data/fotos/<socio>/`; la tabla solo guarda el nombre.

```mermaid
erDiagram
  socios ||--o| cuentas : tiene
  socios ||--o{ rutina_ejercicios : tiene
  socios ||--o{ progreso : tiene
  socios ||--o{ series : tiene
  socios ||--o{ medidas : tiene
  socios ||--o{ fotos : tiene
  socios ||--o{ comidas : tiene
  socios ||--o{ agua : tiene
  socios ||--o{ descargas : tiene
  roles ||--o{ cuentas : agrupa
  socios ||--o{ mensajes : recibe
  socios ||--o{ pagos : tiene
  socios ||--o{ reservas : hace
  clases ||--o{ reservas : tiene
  ejercicios ||--o{ rutina_ejercicios : aparece
  ejercicios ||--o{ series : registra
  socios {
    INTEGER id
    TEXT nombre
    INTEGER edad
    REAL peso_kg
    REAL altura_cm
    TEXT nivel
    TEXT objetivo
    TEXT dias_disponibles
    TEXT equipo
    TEXT telegram_chat_id
    TEXT sexo
  }
  cuentas {
    INTEGER socio_id
    TEXT correo
    TEXT clave_hash
    TEXT google_sub
    TEXT rol
  }
  roles {
    TEXT nombre
    TEXT descripcion
    TEXT permisos
  }
  auditoria {
    INTEGER id
    TEXT fecha
    TEXT actor
    TEXT accion
  }
  mensajes {
    INTEGER id
    INTEGER socio_id
    TEXT autor
    TEXT texto
    TEXT fecha
    INTEGER leido
    INTEGER del_socio
  }
  pagos {
    INTEGER id
    INTEGER socio_id
    TEXT plan
    REAL monto
    TEXT desde
    TEXT hasta
    TEXT registrado_por
  }
  clases {
    INTEGER id
    TEXT nombre
    TEXT inicio
    INTEGER cupo
  }
  reservas {
    INTEGER clase_id
    INTEGER socio_id
  }
  ejercicios {
    INTEGER id
    TEXT nombre
    TEXT grupo_muscular
    TEXT equipo
    TEXT nivel
    TEXT medida
  }
  rutina_ejercicios {
    INTEGER socio_id
    TEXT dia
    INTEGER orden
    INTEGER ejercicio_id
    INTEGER series
    INTEGER repeticiones
  }
  progreso {
    INTEGER id
    INTEGER socio_id
    TEXT fecha
    REAL peso_kg
    INTEGER entrenamiento_completado
    TEXT notas
  }
  series {
    INTEGER socio_id
    TEXT fecha
    INTEGER ejercicio_id
    INTEGER serie
    INTEGER repeticiones
    REAL carga_kg
  }
  medidas {
    INTEGER socio_id
    TEXT fecha
    REAL cintura_cm
    REAL pecho_cm
    REAL brazo_cm
    REAL muslo_cm
    REAL grasa_pct
  }
  fotos {
    INTEGER id
    INTEGER socio_id
    TEXT fecha
    TEXT archivo
  }
  comidas {
    INTEGER id
    INTEGER socio_id
    TEXT fecha
    TEXT momento
    TEXT descripcion
    INTEGER kcal
    REAL proteina_g
  }
  agua {
    INTEGER socio_id
    TEXT fecha
    INTEGER ml
  }
  descargas {
    INTEGER socio_id
    TEXT inicio
  }
```

## Roles y actividad
- `cuentas.rol`: nombre del rol de la cuenta (`socio` por defecto).
- `roles(nombre, descripcion, permisos)`: `admin` y `socio` son fijos; el resto se gestiona desde el panel.
- `auditoria(id, fecha, actor, accion)`: cambios hechos desde el panel.
- `mensajes`, `pagos` y `reservas`: ligados al socio; se borran en cascada con él. `clases` no depende de un socio.
- `mensajes.del_socio` (migración 4): 1 si lo escribió el socio y 0 si lo escribió el gimnasio. `leido` se refiere a quien lo recibe.
- `asistencias`: una entrada por socio y día, con la hora y quién la registró.
