# GymCoach AI

Antes de tocar nada, lee en este orden:
1. `docs/CONTEXTO.md`: estado, decisiones y siguiente paso.
2. `docs/PLAN.md`: arquitectura, reglas y fases.
3. `docs/seguridad.md`: amenazas y defensas.
4. La skill `gymcoach` en `.claude/skills/gymcoach/SKILL.md` (local, no está en git).

## Reglas de trabajo
- Habla en español y con palabras sencillas.
- No hagas commit ni subas nada hasta que el dueño lo pida. Entonces: una rama, commits separados por tarea y sin las skills.
- Pide permiso para agregar dependencias, borrar algo que no creaste o gastar dinero.
- No inventes precios, paquetes ni datos. No escribas contraseñas ni datos de socios en documentos ni en git.
- Actualiza `docs/CONTEXTO.md` cada vez que termines algo.
- Al 70 % del contexto: actualiza `docs/CONTEXTO.md`, abre una sesión nueva en esta carpeta y deja de editar en la anterior.

## Comprobaciones
```
python -m scripts.verificar
```
Pasa lint, tipos, sintaxis de JavaScript y las pruebas repartidas en procesos paralelos. Después, prueba el cambio en el navegador.
