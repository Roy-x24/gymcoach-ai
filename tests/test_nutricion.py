"""Estimación nutricional orientativa (core/nutricion.py): fórmulas y topes de seguridad."""

from __future__ import annotations

import pytest

from core.models import Sexo, Socio
from core.nutricion import KCAL_MINIMAS, estimar, factor_actividad, metabolismo_basal
from tests.conftest import datos_socio


def socio(**cambios: object) -> Socio:
    return Socio(id=1, **datos_socio(peso_kg=70, altura_cm=175, edad=30, **cambios))


def test_mifflin_st_jeor_por_sexo() -> None:
    s = socio()
    assert metabolismo_basal(s, Sexo.HOMBRE) == pytest.approx(1648.75)
    assert metabolismo_basal(s, Sexo.MUJER) == pytest.approx(1482.75)
    assert metabolismo_basal(s, Sexo.NO_INDICAR) == pytest.approx(1565.75)  # promedio de ambas


@pytest.mark.parametrize("dias,factor", [(1, 1.375), (2, 1.375), (3, 1.55), (5, 1.55), (6, 1.725), (7, 1.725)])
def test_el_factor_de_actividad_depende_de_los_dias_de_entreno(dias: int, factor: float) -> None:
    assert factor_actividad(dias) == factor


def test_perder_grasa_recorta_pero_nunca_mas_de_500_kcal() -> None:
    e = estimar(socio(objetivo="perder_grasa"), Sexo.HOMBRE)  # mantenimiento ≈ 2556 → 20 % serían 511
    assert e.mantenimiento - e.calorias_objetivo == 500 and e.ajuste_porcentaje < 0


def test_ganar_musculo_suma_pero_nunca_mas_de_300_kcal() -> None:
    e = estimar(socio(objetivo="ganar_musculo"), Sexo.HOMBRE)
    assert e.calorias_objetivo - e.mantenimiento == 255  # 10 % de 2556
    grande = estimar(Socio(id=1, **datos_socio(peso_kg=120, altura_cm=190, edad=25, objetivo="ganar_musculo")), Sexo.HOMBRE)
    assert grande.calorias_objetivo - grande.mantenimiento == 300


def test_mantenimiento_no_ajusta() -> None:
    e = estimar(socio(objetivo="mantenimiento"), Sexo.HOMBRE)
    assert e.calorias_objetivo == e.mantenimiento and e.ajuste_porcentaje == 0


def test_nunca_baja_del_minimo_seguro() -> None:
    pequena = Socio(id=1, **datos_socio(peso_kg=50, altura_cm=150, edad=40, objetivo="perder_grasa",
                                        dias_disponibles=["lunes", "jueves"]))
    e = estimar(pequena, Sexo.MUJER)
    assert e.calorias_objetivo >= KCAL_MINIMAS and e.calorias_objetivo >= e.metabolismo_basal


def test_menores_de_18_no_tienen_deficit() -> None:
    e = estimar(Socio(id=1, **datos_socio(edad=16, objetivo="perder_grasa")), Sexo.HOMBRE)
    assert e.calorias_objetivo == e.mantenimiento
    assert any("menor de 18" in n for n in e.notas)


def test_los_macros_suman_las_calorias_y_la_proteina_sigue_al_objetivo() -> None:
    e = estimar(socio(objetivo="ganar_musculo"), Sexo.HOMBRE)
    total = e.proteina.kcal + e.carbohidratos.kcal + e.grasa.kcal
    assert abs(total - e.calorias_objetivo) <= 5
    assert e.proteina.gramos == round(1.8 * 70)
    assert abs(e.proteina.porcentaje + e.carbohidratos.porcentaje + e.grasa.porcentaje - 100) <= 2


def test_el_reparto_por_comidas_suma_el_dia_y_tiene_ejemplos() -> None:
    e = estimar(socio(), Sexo.NO_INDICAR)
    assert abs(sum(c.kcal for c in e.comidas) - e.calorias_objetivo) <= 3
    assert len(e.comidas) == 4 and all(len(c.ejemplos) >= 2 for c in e.comidas)


def test_siempre_aclara_que_es_orientativo_y_remite_a_un_nutricionista() -> None:
    e = estimar(socio(), Sexo.HOMBRE)
    assert any("nutricionista" in n for n in e.notas)
    assert all("promedio" not in n for n in e.notas)  # con sexo indicado no hay aviso de promedio
    assert any("promedio" in n for n in estimar(socio(), Sexo.NO_INDICAR).notas)


def test_el_agua_crece_con_el_peso() -> None:
    assert estimar(socio(), Sexo.HOMBRE).agua_litros == 2.5
    assert estimar(socio(), Sexo.HOMBRE).agua_litros_entreno == 3.0
