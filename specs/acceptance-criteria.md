# Criterios de aceptación (v1.2 en adelante)

Los CA-01…CA-30 (primera versión y web) están en `spec.md` §7.

| ID | Criterio (Dado / Cuando / Entonces) | Prueba |
|---|---|---|
| CA-31 | Dado un entreno con cargas, cuando supero mi mejor marca, entonces se avisa del récord | `test_progresion.py` |
| CA-32 | Dado un menor de 18, cuando pide su estimación, entonces no hay déficit | `test_nutricion.py` |
| CA-33 | Dado un chat sin vincular, cuando escribe al bot, entonces no recibe datos | `test_bot_telegram.py` |
| CA-34 | Dado un socio, cuando pide la foto de otro, entonces recibe 404 | `test_v13.py` |
| CA-35 | Dado un visitante sin sesión, cuando accede al panel, entonces responde 401 | `test_v13.py` |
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

## v1.10
Las pruebas están en `tests/test_v110_gimnasio.py`.

| ID | Criterio (Dado / Cuando / Entonces) | Requisito | Prueba |
|---|---|---|---|
| CA-40 | Dado un socio, cuando entra, entonces ve la pantalla Hoy, y una parte que falla no tapa las demás | RF-29 | `test_la_app_abre_en_hoy_y_una_parte_que_falla_no_tapa_las_demas` |
| CA-41 | Dado un socio que ya entró hoy, cuando se registra otra vez, entonces no se duplica; al anularla desaparece. Sin el permiso responde 403 | RF-30 | `test_la_recepcion_registra_la_entrada_por_socio_y_la_puede_anular`, `test_un_socio_no_registra_entradas_ni_ve_a_los_demas` |
| CA-42 | Dada una membresía por vencer, cuando se avisa dos veces, entonces la segunda se rechaza; al renovar deja de aparecer | RF-31 | `test_los_vencimientos_listan_lo_cercano_y_el_aviso_no_se_repite`, `test_avisar_vencimientos_exige_el_permiso_de_pagos` |
| CA-43 | Dado un socio que escribe, cuando alguien sin `mensajes.enviar` abre su ficha, entonces no ve sus mensajes | RF-32 | `test_el_socio_responde_y_solo_lo_lee_quien_puede_contestar`, `test_el_socio_no_puede_inundar_de_mensajes` |
| CA-44 | Dado un aviso a todos, cuando se envía, entonces llega a cada socio y no abre conversaciones | RF-33 | `test_un_aviso_llega_a_todos_los_socios` |
| CA-45 | Dada una clase con 3 semanas, cuando se crea, entonces hay 3 clases; con 0 o 13 responde 422 | RF-34 | `test_una_clase_se_repite_cada_semana` |
| CA-46 | Dadas entradas de varias semanas, cuando se pide la afluencia, entonces solo cuenta el mismo día de las últimas 4, sin hoy | RF-35 | `test_la_afluencia_promedia_el_mismo_dia_de_la_semana`, `test_visitas_del_mes_y_del_anterior` |
