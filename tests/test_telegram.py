"""Vinculación de Telegram: repositorio y script `scripts.vincular_telegram` (sin red real)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from core.config import Settings
from core.models import Socio
from core.repositorio import Repositorio
from scripts.vincular_telegram import chats_privados, main

TOKEN = "123456:TOKEN_DE_PRUEBA"


def _update(chat_id: int, nombre: str, tipo: str = "private") -> dict[str, Any]:
    return {"update_id": chat_id, "message": {"chat": {"id": chat_id, "type": tipo, "first_name": nombre}}}


class TelegramFalso:
    """Simula la Bot API y registra las llamadas."""

    def __init__(self, updates: list[dict[str, Any]], falla: bool = False) -> None:
        self.updates = updates
        self.falla = falla
        self.enviados: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.falla:
            raise httpx.ConnectError(f"no conecta a {request.url}")
        metodo = request.url.path.rsplit("/", 1)[-1]
        if metodo == "getUpdates":
            return httpx.Response(200, json={"ok": True, "result": self.updates})
        if metodo == "sendMessage":
            self.enviados.append(json.loads(request.content))
            return httpx.Response(200, json={"ok": True, "result": {}})
        return httpx.Response(404, json={"ok": False, "description": "Not Found"})


def _ejecutar(argv: list[str], db_path: Path, telegram: TelegramFalso, token: str | None = TOKEN) -> int:
    settings = Settings(_env_file=None, gymcoach_db_path=db_path, telegram_bot_token=token)
    return main(argv, settings=settings, http=httpx.Client(transport=httpx.MockTransport(telegram)))


def test_actualizar_telegram_vincula_y_desvincula(repo: Repositorio, socio: Socio) -> None:
    assert repo.actualizar_telegram(socio.id, "987654321")
    assert repo.obtener_socio(socio.id).telegram_chat_id == "987654321"
    assert repo.actualizar_telegram(socio.id, None)
    assert repo.obtener_socio(socio.id).telegram_chat_id is None
    assert not repo.actualizar_telegram(9999, "1")


def test_chats_privados_ignora_grupos_y_repetidos() -> None:
    respuesta = {"ok": True, "result": [_update(1, "Ana"), _update(-5, "Grupo", "group"), _update(1, "Ana")]}
    assert [(c.chat_id, c.nombre) for c in chats_privados(respuesta)] == [("1", "Ana")]


def test_vincula_el_unico_chat_y_envia_confirmacion(
    db_path: Path, repo: Repositorio, socio: Socio, capsys: pytest.CaptureFixture[str]
) -> None:
    telegram = TelegramFalso([_update(555, "Ana")])
    assert _ejecutar(["--socio", str(socio.id)], db_path, telegram) == 0
    assert repo.obtener_socio(socio.id).telegram_chat_id == "555"
    assert telegram.enviados[0]["chat_id"] == "555"
    assert TOKEN not in capsys.readouterr().out


def test_con_varios_chats_exige_chat_id(db_path: Path, repo: Repositorio, socio: Socio) -> None:
    telegram = TelegramFalso([_update(1, "Ana"), _update(2, "Luis")])
    assert _ejecutar(["--socio", str(socio.id)], db_path, telegram) == 1
    assert repo.obtener_socio(socio.id).telegram_chat_id is None
    assert _ejecutar(["--socio", str(socio.id), "--chat-id", "2"], db_path, telegram) == 0
    assert repo.obtener_socio(socio.id).telegram_chat_id == "2"


def test_rechaza_chat_id_invalido_sin_modificar(db_path: Path, repo: Repositorio, socio: Socio) -> None:
    telegram = TelegramFalso([])
    assert _ejecutar(["--socio", str(socio.id), "--chat-id", "1; DROP TABLE socios"], db_path, telegram) == 1
    assert repo.obtener_socio(socio.id).telegram_chat_id is None
    assert telegram.enviados == []


def test_sin_token_o_socio_inexistente_falla(db_path: Path, repo: Repositorio) -> None:
    assert _ejecutar(["--socio", "1"], db_path, TelegramFalso([]), token=None) == 2
    assert _ejecutar(["--socio", "999"], db_path, TelegramFalso([_update(1, "Ana")])) == 1


def test_error_de_red_no_filtra_el_token(
    db_path: Path, repo: Repositorio, socio: Socio, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _ejecutar([], db_path, TelegramFalso([], falla=True)) == 1
    salida = capsys.readouterr().out
    assert "No se pudo conectar" in salida and TOKEN not in salida
