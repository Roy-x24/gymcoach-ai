"""Catálogo semilla de ejercicios (sin RAG: tabla SQLite con filtros exactos)."""

from __future__ import annotations

from core.models import Equipo as E
from core.models import GrupoMuscular as G
from core.models import Medida as M
from core.models import Nivel as N

# (nombre, grupo muscular, equipo, nivel, medida)
EjercicioSemilla = tuple[str, G, E, N, M]

_REP, _SEG = M.REPETICIONES, M.SEGUNDOS

CATALOGO_SEMILLA: tuple[EjercicioSemilla, ...] = (
    # Pecho
    ("Flexiones de brazos", G.PECHO, E.PESO_CORPORAL, N.PRINCIPIANTE, _REP),
    ("Press de pecho en máquina", G.PECHO, E.MAQUINA, N.PRINCIPIANTE, _REP),
    ("Press con mancuernas en banco", G.PECHO, E.MANCUERNAS, N.PRINCIPIANTE, _REP),
    ("Press de banca con barra", G.PECHO, E.BARRA, N.INTERMEDIO, _REP),
    ("Cruce de poleas", G.PECHO, E.POLEA, N.INTERMEDIO, _REP),
    # Espalda
    ("Superman en el suelo", G.ESPALDA, E.PESO_CORPORAL, N.PRINCIPIANTE, _SEG),
    ("Jalón al pecho en polea", G.ESPALDA, E.POLEA, N.PRINCIPIANTE, _REP),
    ("Remo con mancuerna a una mano", G.ESPALDA, E.MANCUERNAS, N.PRINCIPIANTE, _REP),
    ("Remo con banda elástica", G.ESPALDA, E.BANDA, N.PRINCIPIANTE, _REP),
    ("Remo con barra", G.ESPALDA, E.BARRA, N.INTERMEDIO, _REP),
    ("Dominadas", G.ESPALDA, E.PESO_CORPORAL, N.AVANZADO, _REP),
    # Piernas
    ("Sentadilla con peso corporal", G.PIERNAS, E.PESO_CORPORAL, N.PRINCIPIANTE, _REP),
    ("Prensa de piernas", G.PIERNAS, E.MAQUINA, N.PRINCIPIANTE, _REP),
    ("Sentadilla goblet con kettlebell", G.PIERNAS, E.KETTLEBELL, N.PRINCIPIANTE, _REP),
    ("Zancadas con mancuernas", G.PIERNAS, E.MANCUERNAS, N.INTERMEDIO, _REP),
    ("Sentadilla con barra", G.PIERNAS, E.BARRA, N.INTERMEDIO, _REP),
    ("Peso muerto rumano con barra", G.PIERNAS, E.BARRA, N.AVANZADO, _REP),
    # Glúteos
    ("Puente de glúteos", G.GLUTEOS, E.PESO_CORPORAL, N.PRINCIPIANTE, _REP),
    ("Patada de glúteo en polea", G.GLUTEOS, E.POLEA, N.INTERMEDIO, _REP),
    ("Hip thrust con barra", G.GLUTEOS, E.BARRA, N.INTERMEDIO, _REP),
    # Hombros
    ("Press de hombros en máquina", G.HOMBROS, E.MAQUINA, N.PRINCIPIANTE, _REP),
    ("Elevaciones laterales con mancuernas", G.HOMBROS, E.MANCUERNAS, N.PRINCIPIANTE, _REP),
    ("Press militar con mancuernas", G.HOMBROS, E.MANCUERNAS, N.INTERMEDIO, _REP),
    ("Flexiones pike", G.HOMBROS, E.PESO_CORPORAL, N.INTERMEDIO, _REP),
    # Bíceps
    ("Curl de bíceps con mancuernas", G.BICEPS, E.MANCUERNAS, N.PRINCIPIANTE, _REP),
    ("Curl de bíceps con banda elástica", G.BICEPS, E.BANDA, N.PRINCIPIANTE, _REP),
    ("Curl de bíceps con barra", G.BICEPS, E.BARRA, N.INTERMEDIO, _REP),
    # Tríceps
    ("Fondos en banco", G.TRICEPS, E.PESO_CORPORAL, N.PRINCIPIANTE, _REP),
    ("Extensión de tríceps en polea", G.TRICEPS, E.POLEA, N.PRINCIPIANTE, _REP),
    ("Press francés con barra", G.TRICEPS, E.BARRA, N.AVANZADO, _REP),
    # Core
    ("Plancha frontal", G.CORE, E.PESO_CORPORAL, N.PRINCIPIANTE, _SEG),
    ("Crunch abdominal", G.CORE, E.PESO_CORPORAL, N.PRINCIPIANTE, _REP),
    ("Elevación de piernas tumbado", G.CORE, E.PESO_CORPORAL, N.INTERMEDIO, _REP),
    ("Giro ruso con kettlebell", G.CORE, E.KETTLEBELL, N.INTERMEDIO, _REP),
    # Cardio
    ("Saltos de tijera", G.CARDIO, E.PESO_CORPORAL, N.PRINCIPIANTE, _SEG),
    ("Escaladores (mountain climbers)", G.CARDIO, E.PESO_CORPORAL, N.INTERMEDIO, _SEG),
    ("Swing con kettlebell", G.CARDIO, E.KETTLEBELL, N.INTERMEDIO, _REP),
    ("Burpees", G.CARDIO, E.PESO_CORPORAL, N.AVANZADO, _REP),
)
