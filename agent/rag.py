"""RAG sobre las fichas de ejercicios: recuperación léxica BM25 + generación con el LLM.

Los documentos son las fichas del repositorio (`web/static/fichas.json`). Los fragmentos más
relevantes se añaden al contexto del agente técnico para que responda con la información del
gimnasio en lugar de inventarla. Sin embeddings ni dependencias externas.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from agent.guardrails import normalizar
from core.config import RAIZ_PROYECTO

RUTA_FICHAS = RAIZ_PROYECTO / "web" / "static" / "fichas.json"
K1, B = 1.5, 0.75
PESO_TITULO = 4  # el nombre del ejercicio pesa más que el cuerpo de la ficha
PUNTAJE_MINIMO = 1.0
VACIAS = frozenset(
    "a al como con cual de del el en es esta este hace hacer hago la las lo los me mi para por que se "
    "sirve su un una y o ejercicio ejercicios musculo musculos trabaja tecnica".split()
)


def tokens(texto: str) -> list[str]:
    """Palabras normalizadas, sin vacías y con un recorte simple de plurales."""
    palabras = re.findall(r"[a-z0-9]+", normalizar(texto))
    return [p[:-1] if len(p) > 4 and p.endswith("s") else p for p in palabras if p not in VACIAS]


@dataclass(frozen=True)
class Documento:
    """Una ficha indexada."""

    titulo: str
    texto: str
    terminos: Counter[str]


class Indice:
    """Índice BM25 en memoria."""

    def __init__(self, fichas: dict[str, dict[str, object]]) -> None:
        """Indexa las fichas `{nombre: {que_es, musculos, pasos, consejos}}`."""
        self._documentos: list[Documento] = []
        for nombre, f in fichas.items():
            texto = (
                f"{nombre}. {f['que_es']} Músculos: {', '.join(f['musculos'])}. "  # type: ignore[arg-type]
                f"Pasos: {' '.join(f['pasos'])} Consejos: {' '.join(f['consejos'])}"  # type: ignore[arg-type]
            )
            terminos = Counter(tokens(texto) + tokens(nombre) * PESO_TITULO)
            self._documentos.append(Documento(nombre, texto, terminos))
        self._medio = sum(sum(d.terminos.values()) for d in self._documentos) / max(len(self._documentos), 1)
        self._frecuencia = Counter(t for d in self._documentos for t in d.terminos)

    def buscar(self, consulta: str, k: int = 3) -> list[Documento]:
        """Los `k` documentos más relevantes (lista vacía si nada se parece)."""
        puntuados = []
        total = len(self._documentos)
        for d in self._documentos:
            largo = sum(d.terminos.values())
            puntaje = 0.0
            for t in set(tokens(consulta)):
                f = d.terminos.get(t, 0)
                if not f:
                    continue
                idf = math.log(1 + (total - self._frecuencia[t] + 0.5) / (self._frecuencia[t] + 0.5))
                puntaje += idf * f * (K1 + 1) / (f + K1 * (1 - B + B * largo / self._medio))
            if puntaje >= PUNTAJE_MINIMO:
                puntuados.append((puntaje, d.titulo, d))
        return [d for _, _, d in sorted(puntuados, key=lambda p: (-p[0], p[1]))[:k]]


@lru_cache(maxsize=1)
def indice_fichas(ruta: Path = RUTA_FICHAS) -> Indice:
    """Índice de las fichas del repositorio (se construye una vez)."""
    return Indice(json.loads(ruta.read_text(encoding="utf-8")))


def contexto_para(consulta: str, k: int = 2) -> str | None:
    """Fragmentos recuperados listos para el prompt, o `None` si no hay nada relevante."""
    documentos = indice_fichas().buscar(consulta, k)
    return "\n\n".join(d.texto for d in documentos) or None
