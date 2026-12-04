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

CHAT_PROVIDER_NAMES = ("openai", "anthropic", "groq")
EMBEDDING_PROVIDER_NAMES = ("openai", "local")


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"

    DATABASE_URL: str

    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Chat providers are tried in this order; providers without an API key
    # are skipped. If one fails during a question, the rest of that question
    # goes to the next one.
    CHAT_PROVIDERS: str = "openai,anthropic,groq"

    OPENAI_API_KEY: str = ""
    OPENAI_CHAT_MODEL: str = "gpt-4o-mini"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"

    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_CHAT_MODEL: str = "claude-opus-5-5"
    # low | medium | high | xhigh | max. Leave empty for models without effort.
    ANTHROPIC_EFFORT: str = "medium"
    # Re-run a declined answer on another Claude model (server-side fallback).
    ANTHROPIC_REFUSAL_FALLBACK: bool = True

    GROQ_API_KEY: str = ""
    GROQ_CHAT_MODEL: str = "openai/gpt-oss-120b"

    # "openai" (text-embedding-3-small, paid) or "local" (fastembed on CPU,
    # free, no key). Switching provider uses a different Qdrant collection,
    # so documents ingested with the other provider must be uploaded again.
    EMBEDDING_PROVIDER: str = "openai"
    LOCAL_EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"

    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: str = ""
    QDRANT_COLLECTION_NAME: str = "document_chunks"

    FRONTEND_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @property
    def chat_provider_order(self) -> list[str]:
        """Configured chat providers, in order, that have an API key."""
        keys = {
            "openai": self.OPENAI_API_KEY,
            "anthropic": self.ANTHROPIC_API_KEY,
            "groq": self.GROQ_API_KEY,
        }
        order: list[str] = []
        for name in self.CHAT_PROVIDERS.split(","):
            name = name.strip().lower()
            if name and keys.get(name) and name not in order:
                order.append(name)
        return order

    @model_validator(mode="after")
    def _check_providers(self) -> "Settings":
        unknown = [
            name.strip()
            for name in self.CHAT_PROVIDERS.split(",")
            if name.strip() and name.strip().lower() not in CHAT_PROVIDER_NAMES
        ]
        if unknown:
            raise ValueError(
                f"CHAT_PROVIDERS has unknown entries {unknown}; "
                f"use any of {', '.join(CHAT_PROVIDER_NAMES)}."
            )
        if not self.chat_provider_order:
            raise ValueError(
                "No chat provider is usable: set an API key for at least one of "
                f"the providers in CHAT_PROVIDERS ({self.CHAT_PROVIDERS})."
            )

        self.EMBEDDING_PROVIDER = self.EMBEDDING_PROVIDER.strip().lower()
        if self.EMBEDDING_PROVIDER not in EMBEDDING_PROVIDER_NAMES:
            raise ValueError(
                f"EMBEDDING_PROVIDER must be one of {EMBEDDING_PROVIDER_NAMES}."
            )
        if self.EMBEDDING_PROVIDER == "openai" and not self.OPENAI_API_KEY:
            raise ValueError(
                "EMBEDDING_PROVIDER=openai needs OPENAI_API_KEY. "
                "Set it, or use EMBEDDING_PROVIDER=local."
            )
        return self


settings = Settings()

BACKEND_ROOT = _BACKEND_ROOT
