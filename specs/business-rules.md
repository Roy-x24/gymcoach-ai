# Reglas de negocio

## Rutina (`core/planner.py`, `core/validacion.py`)
- Solo días disponibles del socio; máximo 4 (principiante), 5 (intermedio), 6 (avanzado).
- Solo su equipo (peso corporal siempre) y nivel no superior al suyo.
- Series máximas por ejercicio: 4 / 5 / 6 según nivel. Sin ejercicios repetidos en el día.
- Cambiar un ejercicio: mismo grupo muscular, equipo y nivel permitidos.

## Progresión (`core/progresion.py`, `core/descarga.py`)
- Series completas → subir carga (+2,5 kg barra/máquina/polea, +2 mancuernas, +4 kettlebell); sin carga, +2 repeticiones o +5 s.
- Faltan repeticiones → mantener; dos veces seguidas con la misma carga → −10 %.
- Descarga: recomendada tras 5 semanas seguidas y 4 desde la anterior; dura 7 días, cargas −10 % y mitad de series.

## Nutrición (`core/nutricion.py`)
- Mifflin-St Jeor; déficit máximo 500 kcal, superávit 300; mínimo 1 200 kcal o el basal; menores de 18 sin déficit. Es orientativa.

## Cuentas y datos
- Correo único; contraseña de 8 a 128 caracteres. Google no se enlaza solo a una cuenta con contraseña.
- Telegram solo se vincula con un código de un solo uso (10 min).
- Cada socio solo ve y modifica sus datos. El panel de entrenador es de solo lectura.
- Fotos: JPG/PNG/WebP, 6 MB, máximo 40 por socio.

## Agente
- Escribe (generar, guardar, registrar) solo si el mensaje lo pide.
- Consultas médicas y de dieta se rechazan antes del modelo.
- Máximo 1 000 caracteres por mensaje y 6 pasos de herramientas por turno.
