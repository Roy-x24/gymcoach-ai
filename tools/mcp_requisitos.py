"""Servidor MCP de solo lectura con el requisito aprobado para el flujo de agentes (lab 16)."""

from mcp.server.fastmcp import FastMCP

REQUISITO = (
    "En mcp_server/server.py, además de las tools existentes (que no cambian): "
    "1) exponer un recurso MCP de solo lectura con URI gymcoach://reglas que devuelva en texto las "
    "reglas para armar rutinas (máximo de días y de series por nivel, tomados de core.validacion); "
    "2) exponer un prompt MCP llamado plan_semanal(objetivo) que pida un plan usando las tools. "
    "No añadir herramientas, no leer archivos, no incluir datos de socios. Añadir pruebas."
)

mcp = FastMCP("requisitos-gymcoach")


@mcp.tool()
def requisito_mejora() -> str:
    """Devuelve el requisito autorizado de la mejora."""
    return REQUISITO
