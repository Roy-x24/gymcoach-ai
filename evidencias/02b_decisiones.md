# Decisiones sobre la propuesta del implementador

La propuesta del modelo local (`qwen2.5-coder:3b`) **no se aplicó tal cual**:
- Importaba `obtener_reglas_rutinas`, que no existe.
- Llamaba a `mcp.call(...)`, que no es la API del SDK.
- El plan trataba el prompt como un recurso (`gymcoach://plan_semanal`).

El código aplicado lo escribió el asistente Claude Code a partir del requisito leído por MCP, con las reglas
tomadas de `core.validacion`, y se comprobó con `tests/test_mcp_recursos.py`. La aprobación final es la
revisión humana del PR.
