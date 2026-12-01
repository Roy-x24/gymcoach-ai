"""Punto de entrada: `python -m mcp_server` (transporte stdio).

Variables de entorno:
    GYMCOACH_DB_PATH          Ruta de la base SQLite (opcional).
    GYMCOACH_SCOPE_SOCIO_ID   Si se define, el servidor solo atiende a ese socio.
"""

import logging
import os
import sys

from core.config import get_settings
from mcp_server.server import create_server

VAR_SCOPE = "GYMCOACH_SCOPE_SOCIO_ID"


def leer_scope() -> int | None:
    """Lee y valida el socio de la sesión desde el entorno (falla cerrado)."""
    bruto = os.environ.get(VAR_SCOPE, "").strip()
    if not bruto:
        return None
    if not bruto.isdigit() or int(bruto) < 1:
        raise SystemExit(f"{VAR_SCOPE} inválido")
    return int(bruto)


def main() -> None:
    """Arranca el servidor MCP por stdio (los logs van a stderr)."""
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    create_server(get_settings().db_path, leer_scope()).run(transport="stdio")


if __name__ == "__main__":
    main()
