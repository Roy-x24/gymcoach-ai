# Outcome

**Problema:** el socio no tiene una guía personalizada y siempre disponible que le diga qué entrenar, registre su avance y le ayude a ser constante. El detalle original está en `entrega/1-problema-outcome.md`.

**Outcome:** en minutos el socio tiene una rutina a su medida, registra entrenos y cargas, ve su evolución y recibe recordatorios, de forma segura y solo con sus datos.

| Indicador | Meta | Cómo se comprueba |
|---|---|---|
| Rutina que respeta nivel, días y equipo | 100 % | `test_planner.py`, `test_validacion_rutina.py` |
| Consultas médicas rechazadas sin llegar al modelo | 100 % de los casos de prueba | `test_guardrails.py` |
| Accesos a datos de otro socio bloqueados | 100 % de los casos de prueba | `test_ataques.py`, `test_web.py` |
| Recordatorio el día correcto | 100 % | `test_api.py` |

## Cambios de alcance respecto al planteamiento original
Se añadieron: cargas y récords, estimación nutricional orientativa (no planes de dieta), diario, medidas y fotos, panel de entrenador, cuentas con contraseña o Google, bot de Telegram interactivo, PWA, multiagentes y RAG. Siguen fuera: consejo médico, planes de dieta, cobro de membresías (los pagos solo se registran) y despliegue público.
