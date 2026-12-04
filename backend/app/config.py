"""
Centralized application configuration.

Every secret/config value is defined once here. Pydantic reads values from
backend/.env (regardless of the process working directory), validates types,
and fails fast on startup if something required is missing.
"""

from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"

    DATABASE_URL: str

    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Claude does everything: uploaded PDFs go to Anthropic's Files API and
    # Claude reads the whole PDF to answer each question.
    ANTHROPIC_API_KEY: str
    ANTHROPIC_CHAT_MODEL: str = "claude-opus-5-5"
    # low | medium | high | xhigh | max. Leave empty for models without effort.
    ANTHROPIC_EFFORT: str = "medium"
    # Re-run a declined answer on another Claude model (server-side fallback).
    ANTHROPIC_REFUSAL_FALLBACK: bool = True

    FRONTEND_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @model_validator(mode="after")
    def _check_anthropic_key(self) -> "Settings":
        self.ANTHROPIC_API_KEY = self.ANTHROPIC_API_KEY.strip()
        if not self.ANTHROPIC_API_KEY:
            raise ValueError(
                "ANTHROPIC_API_KEY is empty. Glossor uses Claude for uploads "
                "and chat, so it needs an Anthropic API key."
            )
        return self


settings = Settings()

BACKEND_ROOT = _BACKEND_ROOT
