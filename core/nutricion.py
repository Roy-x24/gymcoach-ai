"""Estimación orientativa de calorías, macronutrientes e hidratación.

No es un plan de dieta ni un consejo médico: son fórmulas estándar (Mifflin-St Jeor y
factores de actividad) con topes de seguridad. La interfaz y el coach remiten a un
nutricionista para cualquier plan personalizado.

Topes de seguridad:
- Déficit máximo del 20 % y nunca más de 500 kcal; superávit máximo de 300 kcal.
- Las calorías objetivo nunca bajan del metabolismo basal ni de 1 200 kcal.
- Menores de 18 años: sin déficit (no se recortan calorías durante el crecimiento).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from core.models import Objetivo, Sexo, Socio

EDAD_ADULTA = 18
KCAL_MINIMAS = 1200
DEFICIT_MAX_KCAL = 500
SUPERAVIT_MAX_KCAL = 300
KCAL_POR_G = {"proteina": 4, "carbohidratos": 4, "grasa": 9}
GRASA_PCT = 0.25
GRASA_MIN_G_KG = 0.6
AGUA_ML_KG = 35
AGUA_EXTRA_ENTRENO_ML = 500

_CONSTANTE_SEXO = {Sexo.HOMBRE: 5, Sexo.MUJER: -161, Sexo.NO_INDICAR: -78}
# Ajuste calórico (fracción) y proteína (g por kg de peso) según el objetivo.
_AJUSTE = {
    Objetivo.PERDER_GRASA: -0.20,
    Objetivo.GANAR_MUSCULO: 0.10,
    Objetivo.RESISTENCIA: 0.05,
    Objetivo.MANTENIMIENTO: 0.0,
}
_PROTEINA_G_KG = {
    Objetivo.PERDER_GRASA: 2.0,
    Objetivo.GANAR_MUSCULO: 1.8,
    Objetivo.RESISTENCIA: 1.4,
    Objetivo.MANTENIMIENTO: 1.6,
}
# (nombre, fracción de las calorías del día, ejemplos)
_COMIDAS: tuple[tuple[str, float, tuple[str, ...]], ...] = (
    ("Desayuno", 0.25, (
        "Avena con leche, guineo y un puñado de maní",
        "2–3 huevos revueltos con tortilla de maíz y fruta",
        "Yogur griego con granola y fresas",
    )),
    ("Almuerzo", 0.35, (
        "Arroz, pechuga de pollo a la plancha, frijoles y ensalada",
        "Pescado con papas o yuca y vegetales salteados",
        "Pasta integral con carne molida magra y tomate",
    )),
    ("Merienda", 0.15, (
        "Batido de leche con fruta",
        "Sándwich de pan integral con pavo o queso",
        "Fruta con un puñado de nueces",
    )),
    ("Cena", 0.25, (
        "Tortilla de huevos con vegetales y pan integral",
        "Pollo o atún con arroz y aguacate",
        "Lentejas o garbanzos con ensalada",
    )),
)


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Macro(_Base):
    """Un macronutriente."""

    gramos: int
    kcal: int
    porcentaje: int


class Comida(_Base):
    """Reparto orientativo de una comida."""

    nombre: str
    kcal: int
    proteina_g: int
    ejemplos: list[str]


class EstimacionNutricional(_Base):
    """Resultado de la estimación."""

    sexo: Sexo
    metabolismo_basal: int
    factor_actividad: float
    mantenimiento: int
    ajuste_porcentaje: int
    calorias_objetivo: int
    proteina: Macro
    carbohidratos: Macro
    grasa: Macro
    agua_litros: float
    agua_litros_entreno: float
    comidas: list[Comida]
    notas: list[str]


def metabolismo_basal(socio: Socio, sexo: Sexo) -> float:
    """Mifflin-St Jeor: 10·peso + 6,25·altura − 5·edad + constante por sexo."""
    return 10 * socio.peso_kg + 6.25 * socio.altura_cm - 5 * socio.edad + _CONSTANTE_SEXO[sexo]


def factor_actividad(dias_entreno: int) -> float:
    """Factor de actividad según los días de entreno por semana."""
    if dias_entreno <= 2:
        return 1.375
    if dias_entreno <= 5:
        return 1.55
    return 1.725


def _ajuste(socio: Socio, mantenimiento: float) -> tuple[float, list[str]]:
    """Kcal a sumar o restar al mantenimiento, con sus topes y notas."""
    fraccion = _AJUSTE[socio.objetivo]
    notas: list[str] = []
    if fraccion < 0 and socio.edad < EDAD_ADULTA:
        notas.append("Eres menor de 18: no se recortan calorías. Prioriza comer bien y entrenar.")
        return 0.0, notas
    delta = mantenimiento * fraccion
    return max(-DEFICIT_MAX_KCAL, min(SUPERAVIT_MAX_KCAL, delta)), notas


def _macro(gramos: float, kcal_por_g: int, total: int) -> Macro:
    kcal = round(gramos * kcal_por_g)
    return Macro(gramos=round(gramos), kcal=kcal, porcentaje=round(100 * kcal / total))


def estimar(socio: Socio, sexo: Sexo = Sexo.NO_INDICAR) -> EstimacionNutricional:
    """Estimación de calorías, macros, agua y reparto por comidas del socio."""
    basal = metabolismo_basal(socio, sexo)
    factor = factor_actividad(len(socio.dias_disponibles))
    mantenimiento = basal * factor
    delta, notas = _ajuste(socio, mantenimiento)
    objetivo = round(max(mantenimiento + delta, basal, KCAL_MINIMAS))

    proteina_g = _PROTEINA_G_KG[socio.objetivo] * socio.peso_kg
    grasa_g = max(objetivo * GRASA_PCT / KCAL_POR_G["grasa"], GRASA_MIN_G_KG * socio.peso_kg)
    resto = objetivo - proteina_g * KCAL_POR_G["proteina"] - grasa_g * KCAL_POR_G["grasa"]
    carbos_g = max(resto, 0) / KCAL_POR_G["carbohidratos"]

    if sexo is Sexo.NO_INDICAR:
        notas.append("Sin indicar sexo se usa un promedio; elige uno para afinar el cálculo.")
    notas.append(
        "Es una estimación orientativa, no un plan de dieta. Para un plan personalizado, "
        "o si tienes alguna condición de salud, consulta a un nutricionista."
    )
    agua = AGUA_ML_KG * socio.peso_kg / 1000
    return EstimacionNutricional(
        sexo=sexo,
        metabolismo_basal=round(basal),
        factor_actividad=factor,
        mantenimiento=round(mantenimiento),
        ajuste_porcentaje=round(100 * (objetivo - mantenimiento) / mantenimiento),
        calorias_objetivo=objetivo,
        proteina=_macro(proteina_g, KCAL_POR_G["proteina"], objetivo),
        carbohidratos=_macro(carbos_g, KCAL_POR_G["carbohidratos"], objetivo),
        grasa=_macro(grasa_g, KCAL_POR_G["grasa"], objetivo),
        agua_litros=round(agua, 1),
        agua_litros_entreno=round(agua + AGUA_EXTRA_ENTRENO_ML / 1000, 1),
        comidas=[
            Comida(nombre=n, kcal=round(objetivo * f), proteina_g=round(proteina_g * f), ejemplos=list(e))
            for n, f, e in _COMIDAS
        ],
        notas=notas,
    )
