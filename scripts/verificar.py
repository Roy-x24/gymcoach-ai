"""Todas las comprobaciones: lint, tipos, sintaxis de JavaScript y pruebas en paralelo.

python -m scripts.verificar
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
GRUPOS = max(1, min(6, (os.cpu_count() or 2) - 2))


def _correr(tarea: tuple[str, list[str]]) -> tuple[str, int, str, float]:
    nombre, orden = tarea
    inicio = time.monotonic()
    r = subprocess.run(orden, cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", errors="replace")  # noqa: S603
    return nombre, r.returncode, r.stdout + r.stderr, time.monotonic() - inicio


def _tareas() -> list[tuple[str, list[str]]]:
    py = sys.executable
    tareas = [("lint", [py, "-m", "ruff", "check", "."]), ("tipos", [py, "-m", "mypy"])]
    if node := shutil.which("node"):
        tareas += [(f"js {a.name}", [node, "--check", str(a)]) for a in sorted((RAIZ / "web/static").glob("*.js"))]
    # Cada archivo es una tarea y los grandes van primero: así ningún proceso se queda esperando a otro.
    archivos = sorted((RAIZ / "tests").glob("test_*.py"), key=lambda p: p.stat().st_size, reverse=True)
    tareas += [(a.name, [py, "-m", "pytest", "-p", "no:cacheprovider", str(a)]) for a in archivos]
    return tareas


def main() -> int:
    """Ejecuta todo y devuelve 1 si algo falla."""
    fallos = 0
    if not shutil.which("node"):
        print("AVISO: no hay Node; la sintaxis de JavaScript no se comprueba.")
    with ThreadPoolExecutor(GRUPOS) as grupo:
        for nombre, codigo, salida, segundos in grupo.map(_correr, _tareas()):
            if codigo:
                fallos += 1
                print(f"FALLA  {nombre}\n{salida[-6000:]}")
            elif not nombre.startswith("js "):
                ultima = [x for x in salida.splitlines() if x.strip()][-1:]
                print(f"bien   {nombre} ({segundos:.0f} s) {''.join(ultima)}")
    print("Todo correcto." if not fallos else f"{fallos} comprobación(es) con fallos.")
    return int(bool(fallos))


if __name__ == "__main__":
    raise SystemExit(main())
