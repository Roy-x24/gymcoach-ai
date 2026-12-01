"""Errores de dominio de GymCoach AI.

Los mensajes de estas excepciones son *seguros para el usuario*: nunca
contienen trazas, rutas ni detalles internos.
"""

from __future__ import annotations


class GymCoachError(Exception):
    """Error base de dominio; su mensaje puede mostrarse al usuario."""


class NoEncontradoError(GymCoachError):
    """El recurso solicitado no existe."""


class AccesoDenegadoError(GymCoachError):
    """El socio intenta acceder a datos que no le pertenecen o a una tool no permitida."""


class ReglaDeNegocioError(GymCoachError):
    """Los datos son válidos en forma pero violan una regla de negocio."""


class ConfiguracionError(GymCoachError):
    """Configuración ausente o inválida (p. ej. falta la API key)."""
