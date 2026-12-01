"""Filtro de herramientas por intención: las escrituras solo si el mensaje las pide."""

from __future__ import annotations

import pytest

from agent.intencion import HERRAMIENTAS_ESCRITURA, escrituras_permitidas

GENERAR = {"generar_rutina", "guardar_rutina"}


@pytest.mark.parametrize(
    "mensaje",
    [
        "hola",
        "buenas, ¿qué tal?",
        "muéstrame mi rutina",
        "Ver mi rutina",
        "¿Cómo voy de progreso?",
        "¿cómo voy de peso?",
        "¿qué ejercicios hago hoy?",
        "gracias",
    ],
)
def test_consultas_y_saludos_no_autorizan_escrituras(mensaje: str) -> None:
    assert escrituras_permitidas(mensaje) == frozenset()


@pytest.mark.parametrize(
    "mensaje",
    ["Quiero mi rutina", "Genera mi rutina semanal", "hazme una rutina nueva", "Créame otra rutina", "dame una rutina"],
)
def test_pedir_una_rutina_autoriza_generarla(mensaje: str) -> None:
    assert GENERAR <= escrituras_permitidas(mensaje)
    assert "registrar_progreso" not in escrituras_permitidas(mensaje)


@pytest.mark.parametrize(
    "mensaje",
    ["hoy pesé 71.5 kg y completé mi entrenamiento", "80", "Registra mi progreso", "anota que entrené", "hoy no fui, me salté el entreno"],
)
def test_registrar_progreso_se_autoriza_con_datos_o_verbo(mensaje: str) -> None:
    assert "registrar_progreso" in escrituras_permitidas(mensaje)


def test_cambiar_un_ejercicio_autoriza_guardar_rutina() -> None:
    assert "guardar_rutina" in escrituras_permitidas("Cambia las sentadillas del lunes por otro ejercicio")


@pytest.mark.parametrize("mensaje", ["sí", "Sí, por favor", "dale", "ok hazlo"])
def test_una_confirmacion_corta_autoriza_la_accion_propuesta(mensaje: str) -> None:
    assert escrituras_permitidas(mensaje) == HERRAMIENTAS_ESCRITURA


def test_una_frase_larga_que_empieza_por_si_no_es_confirmacion() -> None:
    assert escrituras_permitidas("si me dices cómo voy con mi avance de estas semanas te lo agradezco") == frozenset()
