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
- Cada socio solo ve y modifica sus datos. En el panel, cada cambio exige el permiso correspondiente y queda registrado en Actividad.
- Fotos: JPG/PNG/WebP, 6 MB, máximo 40 por socio.

## Agente
- Escribe (generar, guardar, registrar) solo si el mensaje lo pide.
- Consultas médicas y de dieta se rechazan antes del modelo.
- Máximo 1 000 caracteres por mensaje y 6 pasos de herramientas por turno.

## Roles, gimnasio y acceso (v1.8)
- Hay un solo inicio de sesión; el rol de la cuenta decide si ve el panel.
- `admin` tiene todos los permisos y `socio` ninguno; ambos son fijos. Los demás roles se crean en el panel.
- Nadie puede dar ni administrar un permiso que no tiene, cambiar su propio rol ni eliminarse.
- El primer admin se asigna en el equipo del gimnasio con `scripts.rol`.
- Una rutina asignada a mano respeta equipo, nivel, días y máximo de series del socio.
- Una membresía nueva se suma a continuación de la vigente. La app registra pagos, no cobra.
- Una clase no admite más reservas que su cupo ni se crea en el pasado.
- El código de recuperación vale 15 minutos, 5 intentos y un solo uso.

## Recepción, avisos y mensajes (v1.10)
- La entrada la registra la recepción, buscando al socio por su nombre: una por socio y día. Solo se anula la de hoy.
- La recepción ve de cada socio el nombre y si su membresía está al día; nada más de su perfil.
- Una membresía sale en «Membresías» si ya venció o vence en 7 días. El mismo aviso no se envía dos veces.
- El socio puede escribir 10 mensajes por hora. Solo los lee quien tiene el permiso de enviar mensajes.
- Un aviso a todos no abre una conversación con cada socio.
- Una clase se repite entre 1 y 12 semanas. Cada una se reserva y se borra por separado.
- La afluencia es la media de las últimas 4 semanas del mismo día; el día en curso no cuenta y no se muestran nombres.
