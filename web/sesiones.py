"""Sesiones web: token de sesión y una tarea de fondo por socio con el agente.

`stdio_client` de MCP usa anyio: el contexto de la puerta MCP debe abrirse y
cerrarse **en la misma tarea**. Por eso cada chat vive en su propia tarea
asyncio (`SesionAgente`) que atiende los mensajes desde una cola, en lugar de
mantener la puerta abierta entre peticiones HTTP distintas.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agent.multiagente import Orquestador
from agent.fabrica import crear_agente
from agent.llm.base import LLMClient
from agent.mcp_gateway import McpGateway
from agent.policy import HERRAMIENTAS_LLM
from agent.skills import cargar_skills
from core.errors import GymCoachError, ReglaDeNegocioError

LOG = logging.getLogger("gymcoach.web")
TTL_SEGUNDOS = 30 * 60
MAX_SESIONES = 50
ESPERA_CIERRE = 10.0
PURGA_SEGUNDOS = 60.0
TOKEN_BYTES = 32
MENSAJE_SESION_CERRADA = "El chat se cerró. Vuelve a enviar tu mensaje."
MENSAJE_LLENO = "Hay demasiadas sesiones activas. Inténtalo en unos minutos."

Avance = Callable[[str], None]
Item = tuple[str, "asyncio.Future[Respuesta]", Avance | None]


@dataclass(frozen=True)
class Respuesta:
    """Resultado de un turno del chat."""

    texto: str
    agentes: list[str]
    pasos: list[str]
    propuesta: dict[str, Any] | None = None


def _resolver(futuro: asyncio.Future[Respuesta], respuesta: Respuesta | None, error: BaseException | None) -> None:
    """Completa un futuro si el cliente no lo canceló (p. ej. por desconexión)."""
    if futuro.done():
        return
    if error is not None:
        futuro.set_exception(error)
    elif respuesta is not None:
        futuro.set_result(respuesta)


class SesionAgente:
    """Chat de un socio: tarea de fondo dueña de la puerta MCP y del agente."""

    def __init__(self, socio_id: int, db_path: Path | str, llm: LLMClient) -> None:
        """Prepara la sesión; el servidor MCP se lanza al llamar a `abrir`."""
        self._socio_id = socio_id
        self._db_path = Path(db_path)
        self._llm = llm
        self._cola: asyncio.Queue[Item | None] = asyncio.Queue()
        self._listo = asyncio.Event()
        self._error: BaseException | None = None
        self._tarea: asyncio.Task[None] | None = None

    async def abrir(self) -> None:
        """Lanza la tarea y espera a que el servidor MCP esté listo."""
        self._tarea = asyncio.create_task(self._correr(), name=f"chat-{self._socio_id}")
        await self._listo.wait()
        if self._error is not None:
            raise self._error

    @property
    def activa(self) -> bool:
        """Indica si la tarea sigue atendiendo mensajes."""
        return self._tarea is not None and not self._tarea.done()

    async def _correr(self) -> None:
        """Abre la puerta, crea el agente y atiende la cola hasta recibir `None`."""
        try:
            skills = cargar_skills()
            async with McpGateway(self._db_path, HERRAMIENTAS_LLM, self._socio_id) as puerta:
                agente = crear_agente(self._llm, puerta, skills)
                self._listo.set()
                await self._atender(agente)
        except Exception as error:  # noqa: BLE001 - se informa al llamante, sin detalles internos
            LOG.exception("Falló la sesión de chat del socio %s", self._socio_id)
            self._error = error if isinstance(error, GymCoachError) else GymCoachError(MENSAJE_SESION_CERRADA)
        finally:
            self._listo.set()
            self._vaciar_cola()

    async def _atender(self, agente: Orquestador) -> None:
        """Procesa los mensajes de uno en uno."""
        while (item := await self._cola.get()) is not None:
            texto, futuro, al_avanzar = item
            if futuro.cancelled():
                continue
            try:
                agente.al_avanzar = al_avanzar
                final = await agente.responder(texto)
                propuesta = agente.propuesta.vista() if agente.propuesta else None
                _resolver(futuro, Respuesta(final, list(agente.traza), list(agente.pasos), propuesta), None)
            except Exception as error:  # noqa: BLE001 - el llamante decide cómo mostrarlo
                _resolver(futuro, None, error)

    def _vaciar_cola(self) -> None:
        """Falla los mensajes pendientes cuando la tarea termina."""
        while not self._cola.empty():
            item = self._cola.get_nowait()
            if item is not None:
                _resolver(item[1], None, GymCoachError(MENSAJE_SESION_CERRADA))

    async def responder(self, texto: str, al_avanzar: Avance | None = None) -> Respuesta:
        """Encola un mensaje y espera la respuesta del agente."""
        if not self.activa:
            raise GymCoachError(MENSAJE_SESION_CERRADA)
        futuro: asyncio.Future[Respuesta] = asyncio.get_running_loop().create_future()
        self._cola.put_nowait((texto, futuro, al_avanzar))
        return await futuro

    async def cerrar(self) -> None:
        """Pide a la tarea que termine (cierra el servidor MCP) y la espera."""
        if self._tarea is None or self._tarea.done():
            return
        self._cola.put_nowait(None)
        try:
            await asyncio.wait_for(asyncio.shield(self._tarea), ESPERA_CIERRE)
        except Exception:  # noqa: BLE001 - cierre best-effort (incluye el tiempo de espera agotado)
            self._tarea.cancel()


@dataclass
class SesionWeb:
    """Sesión de un socio autenticado."""

    token: str
    socio_id: int
    ultimo_uso: float
    chat: SesionAgente | None = None
    bloqueo: asyncio.Lock = field(default_factory=asyncio.Lock)


class GestorSesiones:
    """Almacén de sesiones con expiración por inactividad y tope de sesiones.

    Args:
        db_path: Base de datos que usarán los servidores MCP de los chats.
        crear_llm: Fábrica de cliente LLM (se invoca al abrir un chat).
        ttl: Segundos de inactividad antes de expirar.
        maximo: Número máximo de sesiones simultáneas.
        reloj: Fuente de tiempo monotónico (inyectable en pruebas).
    """

    def __init__(
        self,
        db_path: Path | str,
        crear_llm: Callable[[], LLMClient],
        ttl: float = TTL_SEGUNDOS,
        maximo: int = MAX_SESIONES,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        """Crea un gestor vacío."""
        self._db_path = db_path
        self._crear_llm = crear_llm
        self._ttl = ttl
        self._maximo = maximo
        self._reloj = reloj
        self._sesiones: dict[str, SesionWeb] = {}

    async def crear(self, socio_id: int) -> str:
        """Abre una sesión y devuelve su token aleatorio."""
        await self.purgar()
        if len(self._sesiones) >= self._maximo:
            raise ReglaDeNegocioError(MENSAJE_LLENO)
        token = secrets.token_urlsafe(TOKEN_BYTES)
        self._sesiones[token] = SesionWeb(token, socio_id, self._reloj())
        return token

    async def obtener(self, token: str | None) -> SesionWeb | None:
        """Devuelve la sesión vigente (y renueva su uso) o `None` si no existe o expiró."""
        sesion = self._sesiones.get(token or "")
        if sesion is None:
            return None
        if self._reloj() - sesion.ultimo_uso > self._ttl:
            await self.cerrar(sesion.token)
            return None
        sesion.ultimo_uso = self._reloj()
        return sesion

    async def cerrar(self, token: str) -> None:
        """Cierra una sesión y su chat."""
        sesion = self._sesiones.pop(token, None)
        if sesion is not None and sesion.chat is not None:
            await sesion.chat.cerrar()

    async def cerrar_de(self, socio_id: int) -> None:
        """Cierra todas las sesiones de un socio (cambio de contraseña o cuenta eliminada)."""
        for token in [t for t, s in self._sesiones.items() if s.socio_id == socio_id]:
            await self.cerrar(token)

    async def purgar(self) -> None:
        """Cierra las sesiones expiradas."""
        limite = self._reloj() - self._ttl
        for token in [t for t, s in self._sesiones.items() if s.ultimo_uso < limite]:
            await self.cerrar(token)

    async def purgar_periodicamente(self, intervalo: float = PURGA_SEGUNDOS) -> None:
        """Tarea de fondo: cierra sesiones inactivas aunque nadie haga peticiones."""
        while True:
            await asyncio.sleep(intervalo)
            await self.purgar()

    async def cerrar_todo(self) -> None:
        """Cierra todas las sesiones (apagado del servidor)."""
        for token in list(self._sesiones):
            await self.cerrar(token)

    async def responder(self, sesion: SesionWeb, texto: str) -> str:
        """Texto de la respuesta (lo que usa el bot de Telegram)."""
        return (await self.conversar(sesion, texto)).texto

    async def conversar(self, sesion: SesionWeb, texto: str, al_avanzar: Avance | None = None) -> Respuesta:
        """Envía un mensaje al agente del socio, abriendo su chat si hace falta."""
        async with sesion.bloqueo:
            if sesion.chat is None or not sesion.chat.activa:
                chat = SesionAgente(sesion.socio_id, self._db_path, self._crear_llm())
                await chat.abrir()
                sesion.chat = chat
        return await sesion.chat.responder(texto, al_avanzar)

    @property
    def total(self) -> int:
        """Número de sesiones abiertas."""
        return len(self._sesiones)
