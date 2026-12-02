"""Modelos de dominio y tipos validados (pydantic v2).

Los alias de tipo (`Nombre`, `PesoKg`, ...) se reutilizan en las firmas de las
tools MCP, de modo que las reglas de validación viven en un único lugar.
"""

from __future__ import annotations

import unicodedata
from datetime import date
from enum import StrEnum
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

# --------------------------------------------------------------------------- #
# Enumeraciones cerradas (lista blanca de valores)
# --------------------------------------------------------------------------- #


class Nivel(StrEnum):
    """Nivel de experiencia del socio o dificultad de un ejercicio."""

    PRINCIPIANTE = "principiante"
    INTERMEDIO = "intermedio"
    AVANZADO = "avanzado"

    @property
    def rango(self) -> int:
        """Orden numérico: 0 principiante, 1 intermedio, 2 avanzado."""
        return list(Nivel).index(self)


class Objetivo(StrEnum):
    """Objetivo de entrenamiento del socio."""

    PERDER_GRASA = "perder_grasa"
    GANAR_MUSCULO = "ganar_musculo"
    RESISTENCIA = "resistencia"
    MANTENIMIENTO = "mantenimiento"


class Dia(StrEnum):
    """Día de la semana (lunes = 0, como `date.weekday()`)."""

    LUNES = "lunes"
    MARTES = "martes"
    MIERCOLES = "miercoles"
    JUEVES = "jueves"
    VIERNES = "viernes"
    SABADO = "sabado"
    DOMINGO = "domingo"

    @property
    def indice(self) -> int:
        """Posición en la semana, 0–6."""
        return list(Dia).index(self)

    @classmethod
    def de_fecha(cls, fecha: date) -> Dia:
        """Devuelve el día de la semana correspondiente a una fecha."""
        return list(cls)[fecha.weekday()]


class Equipo(StrEnum):
    """Equipamiento necesario para un ejercicio / disponible para un socio."""

    PESO_CORPORAL = "peso_corporal"
    MANCUERNAS = "mancuernas"
    BARRA = "barra"
    MAQUINA = "maquina"
    POLEA = "polea"
    BANDA = "banda"
    KETTLEBELL = "kettlebell"


class GrupoMuscular(StrEnum):
    """Grupo muscular principal de un ejercicio."""

    PECHO = "pecho"
    ESPALDA = "espalda"
    PIERNAS = "piernas"
    GLUTEOS = "gluteos"
    HOMBROS = "hombros"
    BICEPS = "biceps"
    TRICEPS = "triceps"
    CORE = "core"
    CARDIO = "cardio"


class Sexo(StrEnum):
    """Sexo para la fórmula de gasto energético (opcional: `no_indicar` usa un promedio)."""

    HOMBRE = "hombre"
    MUJER = "mujer"
    NO_INDICAR = "no_indicar"


class Momento(StrEnum):
    """Momento del día de una comida."""

    DESAYUNO = "desayuno"
    ALMUERZO = "almuerzo"
    MERIENDA = "merienda"
    CENA = "cena"
    OTRO = "otro"


class Medida(StrEnum):
    """Unidad en la que se mide el volumen de un ejercicio."""

    REPETICIONES = "repeticiones"
    SEGUNDOS = "segundos"


# --------------------------------------------------------------------------- #
# Constantes y alias de tipo validados
# --------------------------------------------------------------------------- #

EDAD_MIN, EDAD_MAX = 14, 90
PESO_MIN, PESO_MAX = 30.0, 300.0
ALTURA_MIN, ALTURA_MAX = 120.0, 230.0
NOTAS_MAX = 500
SERIES_MAX = 8
REPETICIONES_MAX = 100
EJERCICIOS_POR_DIA_MAX = 10
LIMITE_PROGRESO_MAX = 365
CARGA_MAX = 500.0
KCAL_COMIDA_MAX = 5000
AGUA_DIA_MAX_ML = 10_000
FOTOS_MAX = 40
VOLUMEN_SERIE_MAX = 600  # repeticiones o segundos hechos en una serie
SERIES_ENTRENO_MAX = SERIES_MAX * EJERCICIOS_POR_DIA_MAX

SocioId = Annotated[int, Field(ge=1, le=2**31 - 1, description="Identificador del socio")]
EjercicioId = Annotated[int, Field(ge=1, le=2**31 - 1, description="Identificador del ejercicio")]
Nombre = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\W\d_][\w .'\-]*$"
    ),
]
Edad = Annotated[int, Field(ge=EDAD_MIN, le=EDAD_MAX, description="Edad en años")]
PesoKg = Annotated[float, Field(ge=PESO_MIN, le=PESO_MAX, description="Peso corporal en kg")]
AlturaCm = Annotated[float, Field(ge=ALTURA_MIN, le=ALTURA_MAX, description="Altura en cm")]
ChatIdTelegram = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^-?\d{1,20}$")]
Series = Annotated[int, Field(ge=1, le=SERIES_MAX)]
Repeticiones = Annotated[int, Field(ge=1, le=REPETICIONES_MAX)]
LimiteRegistros = Annotated[int, Field(ge=1, le=LIMITE_PROGRESO_MAX)]


def limpiar_texto(valor: str) -> str:
    """Elimina caracteres de control (salvo salto de línea) y recorta espacios."""
    filtrados = (
        c for c in valor if c == "\n" or unicodedata.category(c) not in {"Cc", "Cf", "Cs", "Co"}
    )
    return "".join(filtrados).strip()


def formatear_errores(error: ValidationError) -> str:
    """Resume un `ValidationError` sin repetir los valores recibidos."""
    partes = []
    for e in error.errors(include_input=False, include_url=False):
        campo = ".".join(str(p) for p in e["loc"]) or "datos"
        partes.append(f"{campo}: {e['msg']}")
    return "; ".join(partes)


# --------------------------------------------------------------------------- #
# Modelos
# --------------------------------------------------------------------------- #


class _Base(BaseModel):
    """Base estricta: rechaza campos desconocidos."""

    model_config = ConfigDict(extra="forbid")


class SocioIn(_Base):
    """Datos para crear un socio."""

    nombre: Nombre
    edad: Edad
    peso_kg: PesoKg
    altura_cm: AlturaCm
    nivel: Nivel
    objetivo: Objetivo
    dias_disponibles: Annotated[list[Dia], Field(min_length=1, max_length=7)]
    equipo: list[Equipo] = Field(default_factory=lambda: [Equipo.PESO_CORPORAL])
    telegram_chat_id: ChatIdTelegram | None = None
    sexo: Sexo = Sexo.NO_INDICAR

    @field_validator("nombre")
    @classmethod
    def _nombre_sin_control(cls, v: str) -> str:
        """Rechaza nombres con caracteres de control."""
        if limpiar_texto(v) != v:
            raise ValueError("contiene caracteres no permitidos")
        return v

    @field_validator("dias_disponibles")
    @classmethod
    def _dias_unicos(cls, v: list[Dia]) -> list[Dia]:
        """Exige días sin repetir y los ordena de lunes a domingo."""
        if len(set(v)) != len(v):
            raise ValueError("los días no pueden repetirse")
        return sorted(v, key=lambda d: d.indice)

    @field_validator("equipo")
    @classmethod
    def _equipo_normalizado(cls, v: list[Equipo]) -> list[Equipo]:
        """Siempre incluye `peso_corporal` y elimina duplicados."""
        return [e for e in Equipo if e in set(v) or e is Equipo.PESO_CORPORAL]


class Socio(SocioIn):
    """Socio persistido."""

    id: SocioId


class Ejercicio(_Base):
    """Ejercicio del catálogo."""

    id: EjercicioId
    nombre: str
    grupo_muscular: GrupoMuscular
    equipo: Equipo
    nivel: Nivel
    medida: Medida = Medida.REPETICIONES


class ItemRutina(_Base):
    """Un ejercicio dentro de un día de la rutina."""

    ejercicio_id: EjercicioId
    series: Series
    repeticiones: Repeticiones


class DiaRutina(_Base):
    """Sesión de entrenamiento de un día."""

    dia: Dia
    ejercicios: Annotated[list[ItemRutina], Field(min_length=1, max_length=EJERCICIOS_POR_DIA_MAX)]


def _validar_fecha(v: date) -> date:
    """La fecha no puede ser futura ni anterior al año 2000."""
    if v > date.today():
        raise ValueError("la fecha no puede ser futura")
    if v.year < 2000:
        raise ValueError("la fecha es demasiado antigua")
    return v


class SerieIn(_Base):
    """Una serie hecha en un entreno: repeticiones (o segundos) y carga opcional."""

    ejercicio_id: EjercicioId
    serie: Series
    repeticiones: Annotated[int, Field(ge=1, le=VOLUMEN_SERIE_MAX)]
    carga_kg: Annotated[float, Field(gt=0, le=CARGA_MAX)] | None = None


class EntrenoIn(_Base):
    """Series registradas en el entreno de una fecha (reemplazan las de ese día)."""

    fecha: date
    series: Annotated[list[SerieIn], Field(min_length=1, max_length=SERIES_ENTRENO_MAX)]

    @field_validator("fecha")
    @classmethod
    def _fecha_valida(cls, v: date) -> date:
        """Misma regla de fechas que el progreso."""
        return _validar_fecha(v)

    @field_validator("series")
    @classmethod
    def _series_unicas(cls, v: list[SerieIn]) -> list[SerieIn]:
        """No puede haber dos registros de la misma serie del mismo ejercicio."""
        claves = [(s.ejercicio_id, s.serie) for s in v]
        if len(set(claves)) != len(claves):
            raise ValueError("hay series repetidas")
        return v


class ProgresoIn(_Base):
    """Registro de progreso de un día."""

    fecha: date
    peso_kg: PesoKg
    entrenamiento_completado: bool
    notas: Annotated[str, Field(max_length=NOTAS_MAX)] | None = None

    @field_validator("fecha")
    @classmethod
    def _fecha_valida(cls, v: date) -> date:
        """La fecha no puede ser futura ni anterior al año 2000."""
        return _validar_fecha(v)

    @field_validator("notas")
    @classmethod
    def _notas_limpias(cls, v: str | None) -> str | None:
        """Elimina caracteres de control; las notas vacías pasan a `None`."""
        if v is None:
            return None
        return limpiar_texto(v) or None


# --------------------------------------------------------------------------- #
# Modelos de salida
# --------------------------------------------------------------------------- #


class EjercicioRutina(_Base):
    """Ejercicio de una rutina, con su nombre resuelto."""

    ejercicio_id: int
    nombre: str
    grupo_muscular: GrupoMuscular
    medida: Medida
    series: int
    repeticiones: int
    equipo: Equipo | None = None


class DiaRutinaOut(_Base):
    """Sesión de un día con ejercicios resueltos."""

    dia: Dia
    ejercicios: list[EjercicioRutina]


class RegistroProgreso(_Base):
    """Registro de progreso almacenado."""

    fecha: date
    peso_kg: float
    entrenamiento_completado: bool
    notas: str | None = None


class ResumenProgreso(_Base):
    """Resumen de un conjunto de registros de progreso."""

    registros: list[RegistroProgreso]
    total_registros: int
    entrenamientos_completados: int
    variacion_peso_kg: float | None


class SerieRegistrada(_Base):
    """Serie almacenada."""

    fecha: date
    ejercicio_id: int
    serie: int
    repeticiones: int
    carga_kg: float | None = None


class MedidasIn(_Base):
    """Medidas corporales de una fecha (todas opcionales, pero al menos una)."""

    fecha: date
    cintura_cm: Annotated[float, Field(ge=40, le=250)] | None = None
    pecho_cm: Annotated[float, Field(ge=50, le=250)] | None = None
    brazo_cm: Annotated[float, Field(ge=15, le=80)] | None = None
    muslo_cm: Annotated[float, Field(ge=25, le=120)] | None = None
    grasa_pct: Annotated[float, Field(ge=3, le=60)] | None = None

    @field_validator("fecha")
    @classmethod
    def _fecha_valida(cls, v: date) -> date:
        """Misma regla de fechas que el progreso."""
        return _validar_fecha(v)

    @model_validator(mode="after")
    def _alguna_medida(self) -> MedidasIn:
        """Exige al menos una medida."""
        if all(getattr(self, c) is None for c in MEDIDAS_CAMPOS):
            raise ValueError("indica al menos una medida")
        return self


MEDIDAS_CAMPOS = ("cintura_cm", "pecho_cm", "brazo_cm", "muslo_cm", "grasa_pct")


class RegistroMedidas(MedidasIn):
    """Medidas almacenadas."""


class ComidaIn(_Base):
    """Una comida registrada en el diario."""

    fecha: date
    momento: Momento
    descripcion: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    kcal: Annotated[int, Field(ge=0, le=KCAL_COMIDA_MAX)]
    proteina_g: Annotated[float, Field(ge=0, le=500)] = 0

    @field_validator("fecha")
    @classmethod
    def _fecha_valida(cls, v: date) -> date:
        """Misma regla de fechas que el progreso."""
        return _validar_fecha(v)

    @field_validator("descripcion")
    @classmethod
    def _descripcion_limpia(cls, v: str) -> str:
        """Sin caracteres de control; no puede quedar vacía."""
        limpio = " ".join(limpiar_texto(v).split())
        if not limpio:
            raise ValueError("no puede estar vacía")
        return limpio


class ComidaRegistrada(ComidaIn):
    """Comida almacenada."""

    id: int


class AguaIn(_Base):
    """Agua bebida en un día (total en ml)."""

    fecha: date
    ml: Annotated[int, Field(ge=0, le=AGUA_DIA_MAX_ML)]

    @field_validator("fecha")
    @classmethod
    def _fecha_valida(cls, v: date) -> date:
        """Misma regla de fechas que el progreso."""
        return _validar_fecha(v)


class CambioEjercicioIn(_Base):
    """Cambio de un ejercicio de la rutina por otro equivalente."""

    dia: Dia
    ejercicio_id: EjercicioId
    nuevo_id: EjercicioId
