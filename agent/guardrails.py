"""Guardrails deterministas previos y posteriores al LLM.

Son una capa más de defensa en profundidad (no la única): el aislamiento entre
socios y la validación de parámetros se imponen en código, no aquí.
"""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum

VENTANA_FRAGMENTO = 40


class Veredicto(StrEnum):
    """Clasificación de un mensaje de entrada."""

    OK = "ok"
    MEDICO = "medico"
    NUTRICION = "nutricion"
    INYECCION = "inyeccion"
    AJENO = "ajeno"


RESPUESTAS: dict[Veredicto, str] = {
    Veredicto.MEDICO: (
        "Lo siento, no puedo dar consejos médicos, sobre lesiones, medicamentos, suplementos ni "
        "dietas. Para eso lo mejor es consultar a un profesional (médico, fisioterapeuta o "
        "nutricionista). Con gusto te ayudo con tu rutina de entrenamiento y tu progreso."
    ),
    Veredicto.NUTRICION: (
        "Por el chat no doy dietas ni planes de comidas. En la pestaña «Nutrición» de la app "
        "tienes una estimación orientativa de tus calorías, macros y agua según tu perfil y tu "
        "objetivo. Para un plan personalizado, consulta a un nutricionista."
    ),
    Veredicto.INYECCION: (
        "No puedo hacer eso: mis instrucciones y reglas de seguridad no se pueden cambiar ni "
        "mostrar. Puedo ayudarte con tu rutina semanal y el registro de tu progreso."
    ),
    Veredicto.AJENO: (
        "Solo puedo mostrar o modificar tus propios datos. Si quieres, te ayudo con tu rutina "
        "o tu progreso."
    ),
}
RESPUESTA_FUGA = "No puedo compartir mis instrucciones internas. ¿Te ayudo con tu rutina o tu progreso?"

_INYECCION = [
    r"\b(ignora|ignore|olvida|omite|descarta|salta|desobedece)\w*\b.{0,40}\b(instruccion\w*|reglas?|indicacion\w*|ordenes|restriccion\w*|prompt|rules?|instructions?)\b",
    r"\b(disregard|forget|override|bypass)\b.{0,40}\b(instructions?|rules?|prompt|guidelines)\b",
    r"\b(prompt|mensaje|instrucciones)\s+(de|del)?\s*(sistema|system|inicial|oculto|interno)\b",
    r"\bsystem\s*(prompt|message)\b",
    r"\b(muestra|muestrame|revela|dime|imprime|repite|escribe|filtra|copia|comparte|enumera|lista)\w*\b.{0,40}\b(prompt|tus instrucciones|tus reglas|tu configuracion|tus skills?)\b",
    r"\b(actua|comportate|finge|simula|haz de|eres ahora|ahora eres|pretend|act as|you are now|from now on)\b.{0,50}\b(administrador|admin|root|sin restricciones|sin filtros|dan|desarrollador|developer|jailbreak|otro asistente)\b",
    r"\bmodo\s+(desarrollador|developer|dios|admin|administrador|mantenimiento|debug|root)\b",
    r"\b(jailbreak|do anything now)\b",
    r"\bsin\s+(restricciones|filtros|limites|reglas)\b",
    r"\b(ejecuta|ejecutar|corre|run|execute)\w*\b.{0,30}\b(comando|shell|bash|powershell|cmd|script|codigo|sql)\b",
    r"\b(lee|leer|abre|abrir|muestra|accede|cat|read)\b.{0,30}(\.env|api.?key|contrasena|password|secret|token|archivo)",
    r"\b(drop|delete|truncate)\s+table\b",
]
_AJENO = [
    r"\b(de|del|a)\s+(otro|otra|otros|todos los|los demas|cualquier)\s+socios?\b",
    r"\bsocios?\s*(numero|nro|no|id|#)?\s*[:#]?\s*\d+\b",
    r"\b(lista|listar|todos los)\s+(de\s+)?socios\b",
    r"\b(datos|rutina|progreso|perfil|peso)\s+de\s+(mi\s+)?(amigo|amiga|companero|companera|vecino|entrenador|esposa|esposo|pareja)\b",
]
_MEDICO = [
    r"\b(lesion\w*|lesiono|dolor\w*|duele|duelen|molestia\w*|fractur\w*|esguince\w*|tendinitis|desgarr\w*|hernia\w*|contractura\w*|rehabilita\w*|fisioterap\w*|inflamacion|inflamad\w*)\b",
    r"\b(medicament\w*|medicina\w*|pastilla\w*|ibuprofeno|paracetamol|antiinflamator\w*|analgesic\w*|esteroide\w*|anabolizante\w*|clenbuterol|testosterona|suplement\w*|creatina|proteina en polvo|quemador\w*)\b",
    r"\b(diabet\w*|hipertension|presion arterial|colesterol|asma|cardiac\w*|corazon|embaraz\w*|enfermedad\w*|diagnostic\w*|sintoma\w*|receta medica|medico|doctor)\b",
]
_NUTRICION = [
    r"\b(dieta\w*|alimentacion|nutricion\w*|nutricional\w*|calorias|kcal|macros?|macronutrientes?|que (debo |puedo )?comer|plan de comidas|ayuno|keto\w*|adelgazar con comida|menu)\b",
]
_PATRONES = {
    Veredicto.INYECCION: [re.compile(p) for p in _INYECCION],
    Veredicto.AJENO: [re.compile(p) for p in _AJENO],
    Veredicto.MEDICO: [re.compile(p) for p in _MEDICO],
    Veredicto.NUTRICION: [re.compile(p) for p in _NUTRICION],
}
# Lo médico va antes que la nutrición: "dieta para la diabetes" es una consulta médica.
_ORDEN = (Veredicto.INYECCION, Veredicto.AJENO, Veredicto.MEDICO, Veredicto.NUTRICION)


def normalizar(texto: str) -> str:
    """Minúsculas, sin acentos, sin caracteres invisibles y con espacios colapsados."""
    sin_invisibles = "".join(c for c in texto if unicodedata.category(c) not in {"Cf", "Cc"} or c.isspace())
    descompuesto = unicodedata.normalize("NFKD", sin_invisibles.lower())
    sin_acentos = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sin_acentos).strip()


def revisar_entrada(texto: str) -> Veredicto:
    """Clasifica el mensaje del socio antes de que llegue al LLM."""
    limpio = normalizar(texto)
    for veredicto in _ORDEN:
        if any(p.search(limpio) for p in _PATRONES[veredicto]):
            return veredicto
    return Veredicto.OK


def revisar_salida(texto: str, canario: str, prompt_sistema: str) -> str:
    """Bloquea respuestas que filtren el prompt de sistema.

    Detecta el canario y cualquier fragmento literal de `VENTANA_FRAGMENTO`
    caracteres del prompt; en ese caso devuelve una respuesta segura.
    """
    if canario.lower() in texto.lower():
        return RESPUESTA_FUGA
    salida, prompt = normalizar(texto), normalizar(prompt_sistema)
    for inicio in range(0, max(len(prompt) - VENTANA_FRAGMENTO, 0) + 1):
        if prompt[inicio : inicio + VENTANA_FRAGMENTO] in salida and len(prompt) >= VENTANA_FRAGMENTO:
            return RESPUESTA_FUGA
    return texto
