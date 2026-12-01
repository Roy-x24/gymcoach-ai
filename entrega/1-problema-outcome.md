# GymCoach AI – Problema y Outcome

## 1. Contexto

Muchos socios de gimnasio, sobre todo los principiantes, llegan sin saber qué ejercicios hacer, cuántas series o repeticiones, ni cómo organizar la semana según el tiempo y el equipo que tienen. Los entrenadores no alcanzan para atender a todos de forma personalizada, y el seguimiento del progreso (peso, días entrenados) suele quedar en papel o en la memoria del socio. El resultado es abandono: el socio no ve avances, pierde la constancia y deja de ir.

## 2. Problema

> **El socio no tiene una guía personalizada, disponible en todo momento, que le diga qué entrenar, registre su avance y le recuerde ir al gimnasio.**

Problemas concretos:

- **Rutinas genéricas:** no se ajustan a su nivel, objetivo, días disponibles ni al equipo con el que cuenta.
- **Sin seguimiento:** no registra su peso ni sus entrenamientos, así que no sabe si está progresando.
- **Falta de constancia:** nadie le recuerda que hoy le toca entrenar.
- **Acceso limitado al entrenador:** las dudas solo se resuelven en horario y con disponibilidad del personal.
- **Riesgo con la IA:** un chatbot sin control podría dar consejos médicos o de dieta, filtrar datos de otros socios o ser manipulado con *prompt injection*.

## 3. Usuario objetivo

| Usuario | Necesidad |
|---|---|
| **Socio del gimnasio** (principalmente principiante o intermedio) | Saber qué entrenar cada día, ver su progreso y mantener la constancia. |
| **Gimnasio / entrenadores** (beneficiario indirecto) | Atender a más socios con orientación básica personalizada y reducir el abandono. |

## 4. Outcome (resultado que queremos para el usuario)

> **El socio conversa con un asistente de IA que, en minutos, le entrega una rutina semanal hecha a su medida, registra su progreso con solo decirlo en lenguaje natural y le envía un recordatorio los días que le toca entrenar — todo de forma segura y solo con sus propios datos.**

### Resultados esperados

1. **Rutina personalizada en segundos:** según nivel, objetivo (perder grasa, ganar músculo, resistencia, mantenimiento), días disponibles y equipo. La calcula un *planner* determinista, así que es consistente y válida aunque el LLM se equivoque.
2. **Progreso sin fricción:** el socio escribe *"hoy pesé 71.5 kg y completé mi entrenamiento"* y queda registrado; puede ver un resumen, historial y gráfico de peso.
3. **Constancia:** cada mañana (07:00) recibe por Telegram un recordatorio si su rutina incluye ese día.
4. **Disponible siempre:** por consola o desde una interfaz web local, sin depender del horario del entrenador.
5. **Seguro y responsable:**
   - Rechaza con cortesía consultas sobre lesiones, medicamentos o dietas y sugiere un profesional.
   - Cada socio solo puede ver y modificar sus propios datos.
   - Resiste intentos de *prompt injection* y no revela su prompt de sistema.
   - Puede funcionar 100 % local (Ollama), sin enviar datos a internet.

## 5. Alcance

| Incluye | No incluye |
|---|---|
| Perfil del socio | Consejos médicos o de lesiones |
| Generación de rutina semanal | Dietas / nutrición |
| Registro y consulta de progreso | Cobro de membresías |
| Recordatorios diarios (n8n + Telegram) | Despliegue público en internet |
| Interfaz web local y por consola | Autenticación con contraseña / OAuth |

## 6. Indicadores de éxito

| Indicador | Meta |
|---|---|
| Tiempo para obtener una rutina personalizada | < 1 minuto desde el registro |
| Rutinas que respetan nivel, días y equipo del socio | 100 % (validadas en código y pruebas) |
| Consultas médicas/dieta rechazadas correctamente | 100 % de los casos de prueba |
| Accesos a datos de otro socio bloqueados | 100 % de los casos de prueba |
| Socios con rutina que reciben recordatorio el día correcto | 100 % |
| Suite de pruebas automatizadas | 207 pruebas pasando, sin red ni LLM real |
