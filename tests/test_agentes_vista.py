from agent.llm.base import Message
from agent.multiagente import describir_pasos


def test_pasos_describen_herramientas_sin_filtrar_datos() -> None:
    nuevos = [
        Message("user", "como voy"),
        Message("tool", "peso 80", tool_call_id="1", tool_name="consultar_progreso"),
        Message("tool", "ERROR: no permitido", tool_call_id="2", tool_name="guardar_rutina"),
    ]
    assert describir_pasos("analista", nuevos) == [
        "Analista: consultó tu progreso",
        "Analista: preparó un cambio de rutina para que lo confirmes (no se permitió o falló)",
    ]


def test_pasos_del_tecnico_mencionan_las_fichas() -> None:
    nuevos = [Message("user", "x\nFICHAS recuperadas:\ny")]
    assert describir_pasos("tecnico", nuevos) == ["Técnico: buscó en las fichas de ejercicios (RAG)"]
