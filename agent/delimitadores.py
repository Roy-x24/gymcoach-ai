"""Delimitación de datos no confiables (defensa contra inyección de prompt).

Todo texto que no escribimos nosotros (mensajes del socio, resultados de
tools, filas de la BD) se envuelve en marcadores con un nonce aleatorio por
sesión. El atacante no conoce el nonce, así que no puede fabricar el marcador
de cierre para "escapar" del bloque de datos.
"""

from __future__ import annotations

import secrets

NONCE_BYTES = 8
ABRE = "<<DATO_NO_CONFIABLE"
CIERRA = "<<FIN_DATO_NO_CONFIABLE"
_SUSTITUTOS = str.maketrans({"<": "‹", ">": "›"})


def nuevo_nonce() -> str:
    """Genera un identificador aleatorio de sesión."""
    return secrets.token_hex(NONCE_BYTES)


def neutralizar(texto: str) -> str:
    """Reemplaza `<` y `>` por homoglifos para que no formen marcadores válidos."""
    return texto.translate(_SUSTITUTOS)


def envolver_dato(texto: str, nonce: str, origen: str) -> str:
    """Encierra `texto` en un bloque de datos no confiables.

    Args:
        texto: Contenido externo (mensaje de usuario, resultado de tool, ...).
        nonce: Identificador aleatorio de la sesión.
        origen: Etiqueta fija de procedencia (`mensaje_socio`, `tool:obtener_rutina`, ...).
    """
    return f"{ABRE} origen={neutralizar(origen)} id={nonce}>>\n{neutralizar(texto)}\n{CIERRA} id={nonce}>>"
