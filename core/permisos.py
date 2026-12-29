"""Roles y permisos del panel.

Los permisos son una lista cerrada: cada uno lo hace cumplir una ruta. Los roles son datos (se crean
y editan desde el panel) y agrupan permisos.

Regla contra la escalada de privilegios: nadie puede dar, quitar ni administrar un permiso que no
tiene. `admin` los tiene todos y no se puede editar; `socio` no tiene ninguno.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import StringConstraints

PERMISOS: dict[str, str] = {
    "panel.ver": "Ver el panel y las métricas del gimnasio",
    "socios.ver": "Ver la lista y el detalle de los socios",
    "socios.exportar": "Exportar los socios a CSV",
    "socios.editar": "Editar el perfil de un socio y regenerar su rutina",
    "socios.eliminar": "Eliminar socios y todos sus datos",
    "rutinas.asignar": "Armar y asignar la rutina de un socio",
    "mensajes.enviar": "Enviar mensajes a los socios",
    "pagos.gestionar": "Registrar pagos y membresías",
    "clases.gestionar": "Crear y borrar clases y ver inscritos",
    "asistencia.registrar": "Registrar la entrada de los socios",
    "usuarios.gestionar": "Crear usuarios, asignar roles y cambiar contraseñas",
    "roles.gestionar": "Crear, editar y borrar roles, y ver la actividad",
}
TODOS = frozenset(PERMISOS)
ROL_ADMIN, ROL_SOCIO = "admin", "socio"
ROLES_FIJOS = frozenset({ROL_ADMIN, ROL_SOCIO})
# Roles que se crean con la base de datos; `entrenador` es un ejemplo editable y borrable.
ROLES_SEMILLA: tuple[tuple[str, str, list[str]], ...] = (
    (ROL_ADMIN, "Acceso total", sorted(TODOS)),
    (ROL_SOCIO, "Cliente del gimnasio, sin panel", []),
    ("entrenador", "Sigue a los socios, les asigna rutinas y les escribe", ["panel.ver", "socios.ver", "rutinas.asignar", "mensajes.enviar", "asistencia.registrar"]),
)

NombreRol = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-zÁÉÍÓÚÑáéíóúñ][A-Za-zÁÉÍÓÚÑáéíóúñ0-9 _-]{1,29}$")
]
