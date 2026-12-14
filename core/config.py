"""Configuración de la aplicación, leída de variables de entorno / `.env`."""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent


class ModoLLM(StrEnum):
    """Dónde se ejecuta el modelo de lenguaje."""

    NUBE = "nube"
    LOCAL = "local"


class Settings(BaseSettings):
    """Ajustes del proyecto. Los secretos se declaran como `SecretStr`."""

    model_config = SettingsConfigDict(
        env_file=RAIZ_PROYECTO / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    llm_mode: ModoLLM = ModoLLM.LOCAL
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-haiku-5-5"
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_embed_model: str = "nomic-embed-text"
    rag_embeddings: bool = False
    gymcoach_db_path: Path = Path("data/gymcoach.db")
    api_key: SecretStr | None = None
    telegram_bot_token: SecretStr | None = None
    # Agente revisor: contrasta la respuesta con los datos (una llamada extra al LLM). Sin definir,
    # solo se activa en modo nube: un modelo local de 3B rechaza respuestas correctas.
    agente_revisor: bool | None = None
    # Bot interactivo (long polling dentro del proceso de la API). Requiere el token.
    telegram_bot_activo: bool = False
    # «Continuar con Google»: credenciales OAuth de Google Cloud (tipo aplicación web).
    google_client_id: str = ""
    google_client_secret: SecretStr | None = None
    # Correo para «¿Olvidaste tu contraseña?» (SMTP con STARTTLS). Sin configurar, queda desactivado.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr | None = None
    smtp_from: str = ""

    @property
    def db_path(self) -> Path:
        """Ruta absoluta de la base de datos (relativa a la raíz del proyecto)."""
        ruta = self.gymcoach_db_path
        return ruta if ruta.is_absolute() else RAIZ_PROYECTO / ruta


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve los ajustes (cacheados) del proceso."""
    return Settings()
