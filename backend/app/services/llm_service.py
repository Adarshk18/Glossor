"""Chat completions with OpenAI as primary and Groq as fallback.

Embeddings stay on OpenAI (Groq does not offer the embedding model we use).
If OpenAI fails once in a request, later turns in that request skip straight
to Groq so we do not pay the OpenAI timeout on every tool-loop iteration.
"""

from __future__ import annotations

import logging

from openai import OpenAI

from app.config import settings

logger = logging.getLogger(__name__)

_openai = OpenAI(api_key=settings.OPENAI_API_KEY)

_groq: OpenAI | None = None
if settings.GROQ_API_KEY:
    _groq = OpenAI(
        api_key=settings.GROQ_API_KEY,
        base_url="https://api.groq.com/openai/v1",
    )


class ChatBackend:
    """One instance per user question. Sticky-falls-back to Groq."""

    def __init__(self) -> None:
        self.provider: str = "openai"
        self._force_groq = False

    def create(self, *, messages: list[dict], tools: list, stream: bool = False):
        if not self._force_groq:
            try:
                response = _openai.chat.completions.create(
                    model=settings.OPENAI_CHAT_MODEL,
                    messages=messages,
                    tools=tools,
                    stream=stream,
                )
                self.provider = "openai"
                return response
            except Exception as exc:
                logger.warning(
                    "OpenAI chat failed (%s); falling back to Groq", exc
                )
                self._force_groq = True
                if _groq is None:
                    raise

        if _groq is None:
            raise RuntimeError("Groq fallback is not configured.")

        response = _groq.chat.completions.create(
            model=settings.GROQ_CHAT_MODEL,
            messages=messages,
            tools=tools,
            stream=stream,
        )
        self.provider = "groq"
        return response
