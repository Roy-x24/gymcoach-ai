# Criterios de aceptación (v1.2 en adelante)

Los CA-01…CA-30 (primera versión y web) están en `spec.md` §7.

| ID | Criterio (Dado / Cuando / Entonces) | Prueba |
|---|---|---|
| CA-31 | Dado un entreno con cargas, cuando supero mi mejor marca, entonces se avisa del récord | `test_progresion.py` |
| CA-32 | Dado un menor de 18, cuando pide su estimación, entonces no hay déficit | `test_nutricion.py` |
| CA-33 | Dado un chat sin vincular, cuando escribe al bot, entonces no recibe datos | `test_bot_telegram.py` |
| CA-34 | Dado un socio, cuando pide la foto de otro, entonces recibe 404 | `test_v13.py` |
| CA-35 | Dado el panel sin clave configurada, cuando se accede, entonces responde 503 | `test_v13.py` |
| CA-36 | Dado un correo o clave erróneos, cuando entro, entonces el mensaje es el mismo | `test_acceso.py` |
| CA-37 | Dada una pregunta de técnica, cuando llega al chat, entonces responde el técnico con fichas recuperadas | `test_multiagente.py` |
| CA-38 | Dado un agente, cuando pide una tool de otro rol, entonces se deniega | `test_multiagente.py` |
| CA-39 | Dado un borrador que contradice los datos, cuando el revisor lo rechaza, entonces se reescribe | `test_multiagente.py` |

## v1.8
| Criterio | Prueba |
|---|---|
| Sin sesión el panel responde 401 y sin permiso 403 | `tests/test_v13.py`, `tests/test_roles.py` |
| No se puede escalar privilegios | `test_nadie_puede_darse_ni_dar_mas_permisos_de_los_que_tiene` |
| La rutina asignada se valida | `test_el_entrenador_asigna_una_rutina_valida` |
| Los pagos se acumulan y los mensajes llegan al socio | `test_mensajes_y_membresia_llegan_solo_al_socio` |
| Las clases respetan el cupo | `test_las_clases_respetan_el_cupo` |
| Recuperación de contraseña sin revelar cuentas | `test_recuperar_la_clave_con_el_codigo_del_correo` |
| El chat dice qué hizo cada agente | `tests/test_agentes_vista.py` |
