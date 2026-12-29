"""Bot de Telegram: comandos rápidos y chat con el coach.

Seguridad:
- Solo chats privados (en un grupo, otros verían los datos del socio).
- Un chat solo accede a datos tras vincularse con un código de un solo uso emitido en la
  web; el socio sale siempre del vínculo guardado, nunca del texto del mensaje.
- Límite de mensajes por chat y de intentos de vinculación.
- El texto libre pasa por el mismo agente que la web (guardrails, filtro de intención,
  aislamiento por socio en el servidor MCP).
- Respuestas en texto plano (sin `parse_mode`).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import date
from typing import Any, Protocol

from agent.policy import MAX_ENTRADA
from core.errors import GymCoachError
from core.models import Dia, Medida, ProgresoIn, Socio
from core.repositorio import Repositorio
from core.resumen import racha_de, resumen_semanal
from mcp_server.services import GymService
from telegram_bot.api import ErrorTelegram
from telegram_bot.vinculos import CodigosVinculo
from web.limitador import LimitadorVentana
from web.sesiones import GestorSesiones

LOG = logging.getLogger("gymcoach.telegram")
MENSAJES_POR_MINUTO = 20
INTENTOS_VINCULO, VENTANA_VINCULO = 5, 10 * 60
PAUSA_ERROR = 5.0
MAX_RECORDS = 6

AYUDA = (
    "Esto es lo que puedo hacer:\n"
    "/hoy – tu entreno de hoy\n"
    "/rutina – tu semana completa\n"
    "/hecho – marcar el entreno de hoy como hecho\n"
    "/peso 72.5 – anotar tu peso de hoy\n"
    "/racha – tu racha de entrenos\n"
    "/records – tus récords y la carga que toca\n"
    "/semana – resumen de los últimos 7 días\n"
    "/desvincular – desconectar este chat\n\n"
    "También puedes escribirme normal, por ejemplo: «¿qué ejercicios hago el viernes?»"
)
NO_VINCULADO = (
    "Hola 👋 Soy GymCoach AI. Este chat aún no está vinculado a tu cuenta.\n\n"
    "Abre la app web → tu perfil → «Vincular Telegram» y toca el enlace (o envíame "
    "/vincular seguido del código)."
)
SOLO_PRIVADO = "Por privacidad solo funciono en chats privados."
DEMASIADO_RAPIDO = "Vas muy rápido 😅 Espera unos segundos."
CODIGO_INVALIDO = "Ese código no es válido o ya caducó. Genera uno nuevo en la app (dura 10 minutos)."
DEMASIADOS_INTENTOS = "Demasiados intentos. Espera unos minutos y genera un código nuevo en la app."
ERROR_COACH = "No pude responder ahora mismo. Inténtalo de nuevo en un momento."


class Mensajero(Protocol):
    """Lo que el bot necesita de la API de Telegram."""

    async def enviar(self, chat_id: str, texto: str) -> None: ...  # noqa: D102
    async def escribiendo(self, chat_id: str) -> None: ...  # noqa: D102
    async def actualizaciones(self, offset: int | None) -> list[dict[str, Any]]: ...  # noqa: D102
    async def yo(self) -> dict[str, Any]: ...  # noqa: D102


class Coach(Protocol):
    """Responde texto libre en nombre del socio."""

    async def responder(self, chat_id: str, socio_id: int, texto: str) -> str: ...  # noqa: D102


class CoachConSesiones:
    """Adaptador: una sesión de agente (la misma que usa la web) por chat de Telegram."""

    def __init__(self, gestor: GestorSesiones) -> None:
        """Crea el adaptador sobre el gestor de sesiones de la API."""
        self._gestor = gestor
        self._tokens: dict[str, tuple[int, str]] = {}

    async def responder(self, chat_id: str, socio_id: int, texto: str) -> str:
        """Reutiliza la sesión del chat si sigue vigente y es del mismo socio."""
        previo = self._tokens.get(chat_id)
        sesion = await self._gestor.obtener(previo[1]) if previo and previo[0] == socio_id else None
        if sesion is None:
            if previo:
                await self._gestor.cerrar(previo[1])
            token = await self._gestor.crear(socio_id)
            self._tokens[chat_id] = (socio_id, token)
            sesion = await self._gestor.obtener(token)
        if sesion is None:  # pragma: no cover - se acaba de crear
            raise RuntimeError("No se pudo abrir la sesión del chat")
        return await self._gestor.responder(sesion, texto)

    async def olvidar(self, chat_id: str) -> None:
        """Cierra la sesión del chat (al desvincular)."""
        previo = self._tokens.pop(chat_id, None)
        if previo:
            await self._gestor.cerrar(previo[1])


def _num(valor: float) -> str:
    return f"{valor:g}".replace(".", ",")


def _linea_ejercicio(e: Any) -> str:
    unidad = " s" if e.medida is Medida.SEGUNDOS else ""
    return f"• {e.nombre}: {e.series} × {e.repeticiones}{unidad}"


def _limpiar_markdown(texto: str) -> str:
    """El coach puede usar **negritas**; en texto plano se verían los asteriscos."""
    return texto.replace("**", "").replace("__", "")


class BotTelegram:
    """Atiende las actualizaciones de Telegram."""

    def __init__(
        self,
        api: Mensajero,
        repo: Repositorio,
        codigos: CodigosVinculo,
        coach: Coach | None = None,
        hoy: Callable[[], date] = date.today,
    ) -> None:
        """Crea el bot (todas las dependencias se inyectan para poder probarlo sin red)."""
        self._api = api
        self._repo = repo
        self._codigos = codigos
        self._coach = coach
        self._hoy = hoy
        self._mensajes = LimitadorVentana(MENSAJES_POR_MINUTO, 60)
        self._intentos = LimitadorVentana(INTENTOS_VINCULO, VENTANA_VINCULO)
        self._bloqueos: dict[str, asyncio.Lock] = {}
        self._tareas: set[asyncio.Task[None]] = set()
        self.usuario: str | None = None

    # ------------------------------------------------------------- bucle

    async def correr(self) -> None:
        """Long polling hasta que se cancele la tarea."""
        offset: int | None = None
        while True:
            try:
                if self.usuario is None:
                    self.usuario = (await self._api.yo()).get("username")
                    LOG.info("Bot de Telegram activo como @%s", self.usuario)
                actualizaciones = await self._api.actualizaciones(offset)
            except ErrorTelegram as error:
                LOG.warning("%s", error)
                await asyncio.sleep(PAUSA_ERROR)
                continue
            for actualizacion in actualizaciones:
                offset = int(actualizacion["update_id"]) + 1
                tarea = asyncio.create_task(self.atender(actualizacion))
                self._tareas.add(tarea)
                tarea.add_done_callback(self._tareas.discard)

    async def atender(self, actualizacion: dict[str, Any]) -> None:
        """Procesa una actualización; los mensajes de un mismo chat van en orden."""
        mensaje = actualizacion.get("message") or {}
        chat = mensaje.get("chat") or {}
        texto = mensaje.get("text")
        if "id" not in chat or not isinstance(texto, str):
            return
        chat_id = str(chat["id"])
        async with self._bloqueos.setdefault(chat_id, asyncio.Lock()):
            try:
                respuesta = await self.procesar(chat_id, chat.get("type", ""), texto)
                if respuesta:
                    await self._api.enviar(chat_id, respuesta)
            except ErrorTelegram as error:
                LOG.warning("%s", error)
            except Exception:  # noqa: BLE001 - un mensaje no debe tumbar el bot
                LOG.exception("Error atendiendo un mensaje de Telegram")

    # -------------------------------------------------------- despacho

    async def procesar(self, chat_id: str, tipo_chat: str, texto: str) -> str | None:
        """Devuelve la respuesta a un mensaje (o `None` si no hay que responder)."""
        if tipo_chat != "private":
            return SOLO_PRIVADO
        if not self._mensajes.permitir(chat_id):
            return DEMASIADO_RAPIDO
        texto = texto.strip()[:MAX_ENTRADA]
        comando, _, argumento = texto.partition(" ")
        comando = comando.split("@", 1)[0].lower() if comando.startswith("/") else ""
        argumento = argumento.strip()

        if comando in {"/start", "/vincular"} and argumento:
            return self._vincular(chat_id, argumento)
        socio = self._repo.socio_por_telegram(chat_id)
        if socio is None:
            return NO_VINCULADO
        if comando in {"/start", "/ayuda", "/help"}:
            return f"¡Hola, {socio.nombre}! 💪\n\n{AYUDA}"
        acciones: dict[str, Callable[[Socio, str], Any]] = {
            "/hoy": self._hoy_cmd,
            "/rutina": self._rutina,
            "/hecho": self._hecho,
            "/peso": self._peso,
            "/racha": self._racha,
            "/records": self._records,
            "/cargas": self._records,
            "/semana": self._semana,
        }
        if comando == "/desvincular":
            return await self._desvincular(chat_id, socio)
        if comando in acciones:
            return acciones[comando](socio, argumento)
        if comando:
            return f"No conozco ese comando.\n\n{AYUDA}"
        return await self._charlar(chat_id, socio, texto)

    # --------------------------------------------------------- comandos

    def _vincular(self, chat_id: str, codigo: str) -> str:
        if not self._intentos.permitir(chat_id):
            return DEMASIADOS_INTENTOS
        socio_id = self._codigos.canjear(codigo)
        if socio_id is None:
            return CODIGO_INVALIDO
        self._repo.liberar_telegram(chat_id)
        self._repo.actualizar_telegram(socio_id, chat_id)
        self._intentos.olvidar(chat_id)
        socio = self._repo.obtener_socio(socio_id)
        nombre = socio.nombre if socio else ""
        return f"✅ ¡Listo, {nombre}! Este chat quedó vinculado a tu cuenta.\n\n{AYUDA}"

    async def _desvincular(self, chat_id: str, socio: Socio) -> str:
        self._repo.actualizar_telegram(socio.id, None)
        if isinstance(self._coach, CoachConSesiones):
            await self._coach.olvidar(chat_id)
        return "Listo, desvinculé este chat. Ya no recibirás recordatorios aquí."

    def _hoy_cmd(self, socio: Socio, _: str) -> str:
        hoy = self._hoy()
        dia = Dia.de_fecha(hoy)
        rutina = self._repo.obtener_rutina(socio.id)
        if not rutina:
            return "Aún no tienes rutina. Pídemela: «genérame una rutina»."
        sesion = next((d for d in rutina if d.dia is dia), None)
        if sesion is None:
            dias = [d.dia for d in rutina]
            proximo = next((d for d in list(Dia)[dia.indice + 1:] + list(Dia) if d in dias), dias[0])
            return f"Hoy ({dia.value}) es día de descanso 😌\nTu próximo entreno: {proximo.value}."
        hecho = any(
            r.entrenamiento_completado for r in self._repo.listar_progreso(socio.id, hoy, hoy, 1)
        )
        lineas = "\n".join(_linea_ejercicio(e) for e in sesion.ejercicios)
        estado = "\n\n✅ Ya lo marcaste como hecho." if hecho else "\n\nCuando termines, envía /hecho."
        return f"🏋️ Hoy ({dia.value}):\n{lineas}{estado}"

    def _rutina(self, socio: Socio, _: str) -> str:
        rutina = self._repo.obtener_rutina(socio.id)
        if not rutina:
            return "Aún no tienes rutina. Pídemela: «genérame una rutina»."
        bloques = [
            f"{d.dia.value.capitalize()}:\n" + "\n".join(_linea_ejercicio(e) for e in d.ejercicios)
            for d in rutina
        ]
        return "📅 Tu rutina semanal\n\n" + "\n\n".join(bloques)

    def _ultimo_peso(self, socio: Socio) -> float:
        registros = self._repo.listar_progreso(socio.id, None, None, 1)
        return registros[0].peso_kg if registros else socio.peso_kg

    def _registro_de_hoy(self, socio: Socio) -> Any:
        hoy = self._hoy()
        registros = self._repo.listar_progreso(socio.id, hoy, hoy, 1)
        return registros[0] if registros else None

    def _guardar(self, socio: Socio, peso: float, completado: bool, notas: str | None) -> None:
        datos = ProgresoIn(fecha=self._hoy(), peso_kg=peso, entrenamiento_completado=completado, notas=notas)
        GymService(self._repo, socio.id).registrar_progreso(socio.id, datos)

    def _hecho(self, socio: Socio, _: str) -> str:
        previo = self._registro_de_hoy(socio)
        if previo and previo.entrenamiento_completado:
            return "Ya tenías el entreno de hoy marcado ✅"
        peso = previo.peso_kg if previo else self._ultimo_peso(socio)
        notas = previo.notas if previo else "Marcado desde Telegram"
        self._guardar(socio, peso, True, notas)
        racha = racha_de(self._repo, socio, self._hoy())
        return f"💪 ¡Entreno de hoy anotado! Racha: {racha} {'día' if racha == 1 else 'días'} 🔥"

    def _peso(self, socio: Socio, argumento: str) -> str:
        try:
            peso = float(argumento.replace(",", ".").lower().removesuffix("kg").strip())
        except ValueError:
            return "Escríbelo así: /peso 72.5"
        previo = self._registro_de_hoy(socio)
        try:
            self._guardar(
                socio, peso, bool(previo and previo.entrenamiento_completado), previo.notas if previo else None
            )
        except (GymCoachError, ValueError):
            return "Ese peso no parece válido (debe estar entre 30 y 300 kg)."
        anterior = self._repo.listar_progreso(socio.id, None, None, 2)
        cambio = ""
        if len(anterior) == 2:
            delta = round(anterior[0].peso_kg - anterior[1].peso_kg, 1)
            cambio = f" ({'+' if delta > 0 else ''}{_num(delta)} kg desde tu último registro)" if delta else ""
        return f"⚖️ Anotado: {_num(peso)} kg hoy{cambio}."

    def _racha(self, socio: Socio, _: str) -> str:
        racha = racha_de(self._repo, socio, self._hoy())
        if racha == 0:
            return "Tu racha está en 0. ¡Hoy es buen día para empezar una! 💪"
        return f"🔥 Llevas {racha} {'entreno' if racha == 1 else 'entrenos'} seguidos sin fallar. ¡Sigue así!"

    def _records(self, socio: Socio, _: str) -> str:
        ejercicios = GymService(self._repo, socio.id).consultar_cargas(socio.id)["ejercicios"]
        con_datos = [e for e in ejercicios if e["sesiones"]][:MAX_RECORDS]
        if not con_datos:
            return "Aún no hay cargas anotadas. Usa el entreno guiado de la app y anota el peso de cada serie."
        bloques = []
        for e in con_datos:
            r = e["records"]
            if r["carga"]:
                record = f"{_num(r['carga']['valor'])} kg × {r['carga']['repeticiones']}"
            else:
                unidad = "s" if e["medida"] == Medida.SEGUNDOS.value else "reps"
                record = f"{_num(r['repeticiones']['valor'])} {unidad}"
            bloques.append(f"🏆 {e['nombre']}: {record}\n   ➜ {e['sugerencia']['texto']}")
        return "Tus récords y lo que toca:\n\n" + "\n".join(bloques)

    def _semana(self, socio: Socio, _: str) -> str:
        return resumen_semanal(self._repo, socio, self._hoy()).mensaje

    async def _charlar(self, chat_id: str, socio: Socio, texto: str) -> str:
        if self._coach is None:
            return f"Por ahora solo entiendo comandos.\n\n{AYUDA}"
        try:
            await self._api.escribiendo(chat_id)
        except ErrorTelegram:
            pass
        try:
            return _limpiar_markdown(await self._coach.responder(chat_id, socio.id, texto))
        except GymCoachError as error:
            return str(error)
        except Exception:  # noqa: BLE001 - p. ej. Ollama apagado
            LOG.exception("El coach no pudo responder por Telegram")
            return ERROR_COACH
