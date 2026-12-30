"""RAG sobre las fichas de ejercicios: embeddings (Ollama) o BM25 + generación con el LLM.

Los documentos son las fichas del repositorio (`web/static/fichas.json`). Los fragmentos más
relevantes se añaden al contexto del agente técnico para que responda con la información del
gimnasio en lugar de inventarla. Con `RAG_EMBEDDINGS=true` se usan embeddings locales
(`nomic-embed-text`); si Ollama no responde, se recurre a BM25.
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import httpx

from agent.guardrails import normalizar
from core.config import RAIZ_PROYECTO, get_settings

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

    @property
    def documentos(self) -> list[Documento]:
        return self._documentos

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


SIMILITUD_MINIMA = 0.55
Embeber = Callable[[Sequence[str]], list[list[float]]]


def _coseno(a: Sequence[float], b: Sequence[float]) -> float:
    norma = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b, strict=True)) / norma if norma else 0.0


class IndiceVectorial:
    """Índice de embeddings en memoria."""

    def __init__(self, documentos: Sequence[Documento], embeber: Embeber) -> None:
        self._documentos = list(documentos)
        self._embeber = embeber
        self._vectores = embeber([f"search_document: {d.texto}" for d in self._documentos])

    def buscar(self, consulta: str, k: int = 3) -> list[Documento]:
        vector = self._embeber([f"search_query: {consulta}"])[0]
        puntuados = sorted(((_coseno(vector, v), d.titulo, d) for v, d in zip(self._vectores, self._documentos, strict=True)),
                           key=lambda p: (-p[0], p[1]))
        return [d for s, _, d in puntuados[:k] if s >= SIMILITUD_MINIMA]


def _embeber_ollama(textos: Sequence[str]) -> list[list[float]]:
    ajustes = get_settings()
    r = httpx.post(f"{ajustes.ollama_host}/api/embed", json={"model": ajustes.ollama_embed_model, "input": list(textos)}, timeout=60)
    r.raise_for_status()
    return r.json()["embeddings"]


@lru_cache(maxsize=1)
def indice_vectorial() -> IndiceVectorial:
    return IndiceVectorial(indice_fichas().documentos, _embeber_ollama)


def recuperar(consulta: str, k: int) -> list[Documento]:
    """Híbrido: primero las fichas nombradas en la pregunta, luego embeddings y después BM25."""
    lexicos = indice_fichas().buscar(consulta, k)
    if not get_settings().rag_embeddings:
        return lexicos
    try:
        vectoriales = indice_vectorial().buscar(consulta, k)
    except (httpx.HTTPError, KeyError, ValueError):
        logging.getLogger("gymcoach.rag").warning("Embeddings no disponibles; se usa BM25")
        return lexicos
    palabras = set(tokens(consulta))
    nombradas = [d for d in lexicos if set(tokens(d.titulo)) <= palabras]
    unidos = {d.titulo: d for d in [*nombradas, *vectoriales, *lexicos]}
    return list(unidos.values())[:k]


def contexto_para(consulta: str, k: int = 2) -> str | None:
    """Fragmentos recuperados listos para el prompt, o `None` si no hay nada relevante."""
    documentos = recuperar(consulta, k)
    return "\n\n".join(d.texto for d in documentos) or None
