"""Chat completions across OpenAI, Anthropic (Claude) and Groq.

Callers pass OpenAI-shaped messages (the shape chat_service stores in
Postgres) and get back a provider-neutral AssistantTurn. Requests to Claude
are converted to the Messages API shape here.

Providers are tried in settings.CHAT_PROVIDERS order, skipping any without an
API key. If one fails during a question, later turns of that question go
straight to the next provider, so a dead provider costs one failed call per
question, not one per tool-loop iteration.

Embeddings are not here: see embedding_service.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Iterator

from app.config import settings

logger = logging.getLogger(__name__)

REFUSAL_NOTE = "I can't help with that request."

ANTHROPIC_MAX_TOKENS = 16000
ANTHROPIC_FALLBACK_BETA = "server-side-fallback-2026-07-01"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON object as a string, as OpenAI returns it


@dataclass
class AssistantTurn:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)

    def openai_tool_calls(self) -> list[dict]:
        return [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.name, "arguments": tc.arguments},
            }
            for tc in self.tool_calls
        ]


class NoProviderAvailable(RuntimeError):
    """Every configured chat provider failed for this question."""


# ---------------------------------------------------------------------------
# Clients
# ---------------------------------------------------------------------------


@lru_cache(maxsize=None)
def _openai_compatible_client(provider: str):
    from openai import OpenAI

    if provider == "groq":
        return OpenAI(
            api_key=settings.GROQ_API_KEY,
            base_url=GROQ_BASE_URL,
            timeout=60.0,
            max_retries=1,
        )
    return OpenAI(api_key=settings.OPENAI_API_KEY, timeout=60.0, max_retries=1)


@lru_cache(maxsize=1)
def _anthropic_client():
    import anthropic

    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=180.0)


def _openai_compatible_model(provider: str) -> str:
    return settings.GROQ_CHAT_MODEL if provider == "groq" else settings.OPENAI_CHAT_MODEL


# ---------------------------------------------------------------------------
# OpenAI shape -> Claude Messages API shape
# ---------------------------------------------------------------------------

_UNSAFE_TOOL_ID = re.compile(r"[^a-zA-Z0-9_-]")


def anthropic_tool_id(tool_call_id: str | None) -> str:
    """Claude only accepts [a-zA-Z0-9_-] in tool_use ids."""
    return _UNSAFE_TOOL_ID.sub("_", tool_call_id or "") or "tool_call"


def _parse_arguments(raw: str | None) -> dict:
    try:
        value = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def to_anthropic_tools(tools: list[dict]) -> list[dict]:
    return [
        {
            "name": tool["function"]["name"],
            "description": tool["function"].get("description", ""),
            "input_schema": tool["function"].get("parameters")
            or {"type": "object", "properties": {}},
        }
        for tool in tools
    ]


def to_anthropic_messages(
    messages: list[dict], raw_turns: dict[str, Any] | None = None
) -> tuple[str, list[dict]]:
    """Convert OpenAI-shaped history to (system, messages) for Claude.

    raw_turns maps the first tool-call id of a Claude turn to that turn's
    original content blocks. Those are sent back unchanged: within one
    question's tool loop Claude needs its own thinking blocks returned as-is.
    Older turns (loaded from the database) carry no thinking blocks, which
    the API accepts.
    """
    raw_turns = raw_turns or {}
    system_parts: list[str] = []
    converted: list[dict] = []

    for message in messages:
        role = message.get("role")
        content = message.get("content")

        if role == "system":
            if content:
                system_parts.append(content)
            continue

        if role == "user":
            if content:
                converted.append({"role": "user", "content": content})
            continue

        if role == "assistant":
            tool_calls = message.get("tool_calls") or []
            if not tool_calls:
                if content:
                    converted.append({"role": "assistant", "content": content})
                continue

            raw = raw_turns.get(tool_calls[0].get("id"))
            if raw is not None:
                converted.append({"role": "assistant", "content": raw})
                continue

            blocks: list[dict] = []
            if content:
                blocks.append({"type": "text", "text": content})
            for tool_call in tool_calls:
                function = tool_call.get("function") or {}
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": anthropic_tool_id(tool_call.get("id")),
                        "name": function.get("name", ""),
                        "input": _parse_arguments(function.get("arguments")),
                    }
                )
            converted.append({"role": "assistant", "content": blocks})
            continue

        if role == "tool":
            block = {
                "type": "tool_result",
                "tool_use_id": anthropic_tool_id(message.get("tool_call_id")),
                "content": content or "(no output)",
            }
            previous = converted[-1] if converted else None
            # All results for one assistant turn go in a single user message.
            if (
                previous is not None
                and previous["role"] == "user"
                and isinstance(previous["content"], list)
                and all(b.get("type") == "tool_result" for b in previous["content"])
            ):
                previous["content"].append(block)
            else:
                converted.append({"role": "user", "content": [block]})

    return "\n\n".join(system_parts), converted


def _refusal_suffix(text: str) -> str:
    return f"\n\n{REFUSAL_NOTE}" if text else REFUSAL_NOTE


# ---------------------------------------------------------------------------
# Backend
# ---------------------------------------------------------------------------


class ChatBackend:
    """One instance per user question. Falls through providers, sticky."""

    def __init__(self) -> None:
        self._providers = settings.chat_provider_order
        self._index = 0
        self.provider: str = self._providers[0] if self._providers else "none"
        # First tool-call id of a Claude turn -> its original content blocks.
        self._raw_turns: dict[str, Any] = {}

    def _fail(self, provider: str, exc: Exception) -> None:
        logger.warning("%s chat failed (%s); trying the next provider", provider, exc)
        self._index += 1

    def complete(self, *, messages: list[dict], tools: list[dict]) -> AssistantTurn:
        last_exc: Exception | None = None
        while self._index < len(self._providers):
            provider = self._providers[self._index]
            try:
                turn = self._complete_with(provider, messages, tools)
            except Exception as exc:
                last_exc = exc
                self._fail(provider, exc)
                continue
            self.provider = provider
            return turn
        raise NoProviderAvailable("Every chat provider failed.") from last_exc

    def stream(
        self, *, messages: list[dict], tools: list[dict]
    ) -> Iterator[tuple[str, Any]]:
        """Yield ("provider", name), then ("token", text)..., then ("turn", AssistantTurn).

        A provider that fails before producing output is skipped. One that
        fails after tokens were shown raises: retrying elsewhere would repeat
        the partial answer.
        """
        last_exc: Exception | None = None
        while self._index < len(self._providers):
            provider = self._providers[self._index]
            started = False
            try:
                for kind, value in self._stream_with(provider, messages, tools):
                    if not started:
                        started = True
                        self.provider = provider
                        yield ("provider", provider)
                    yield (kind, value)
                return
            except Exception as exc:
                if started:
                    raise
                last_exc = exc
                self._fail(provider, exc)
        raise NoProviderAvailable("Every chat provider failed.") from last_exc

    # -- per provider -------------------------------------------------------

    def _complete_with(
        self, provider: str, messages: list[dict], tools: list[dict]
    ) -> AssistantTurn:
        if provider == "anthropic":
            message = _anthropic_client().beta.messages.create(
                **self._anthropic_kwargs(messages, tools)
            )
            turn = self._anthropic_turn(message)
            if message.stop_reason == "refusal":
                turn.content += _refusal_suffix(turn.content)
            return turn

        response = _openai_compatible_client(provider).chat.completions.create(
            model=_openai_compatible_model(provider),
            messages=messages,
            tools=tools,
        )
        message = response.choices[0].message
        return AssistantTurn(
            content=message.content or "",
            tool_calls=[
                ToolCall(tc.id, tc.function.name, tc.function.arguments or "{}")
                for tc in message.tool_calls or []
            ],
        )

    def _stream_with(
        self, provider: str, messages: list[dict], tools: list[dict]
    ) -> Iterator[tuple[str, Any]]:
        if provider == "anthropic":
            yield from self._stream_anthropic(messages, tools)
            return

        stream = _openai_compatible_client(provider).chat.completions.create(
            model=_openai_compatible_model(provider),
            messages=messages,
            tools=tools,
            stream=True,
        )
        content = ""
        pending: dict[int, dict] = {}
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta is None:
                continue
            if delta.content:
                content += delta.content
                yield ("token", delta.content)
            for tc_delta in delta.tool_calls or []:
                index = tc_delta.index if tc_delta.index is not None else 0
                slot = pending.setdefault(index, {"id": "", "name": "", "arguments": ""})
                if tc_delta.id:
                    slot["id"] = tc_delta.id
                if tc_delta.function:
                    if tc_delta.function.name:
                        slot["name"] += tc_delta.function.name
                    if tc_delta.function.arguments:
                        slot["arguments"] += tc_delta.function.arguments

        tool_calls = [
            ToolCall(slot["id"], slot["name"], slot["arguments"] or "{}")
            for _, slot in sorted(pending.items())
        ]
        yield ("turn", AssistantTurn(content=content, tool_calls=tool_calls))

    def _stream_anthropic(
        self, messages: list[dict], tools: list[dict]
    ) -> Iterator[tuple[str, Any]]:
        with _anthropic_client().beta.messages.stream(
            **self._anthropic_kwargs(messages, tools)
        ) as stream:
            for event in stream:
                if event.type == "text" and event.text:
                    yield ("token", event.text)
            message = stream.get_final_message()

        turn = self._anthropic_turn(message)
        if message.stop_reason == "refusal":
            suffix = _refusal_suffix(turn.content)
            turn.content += suffix
            yield ("token", suffix)
        yield ("turn", turn)

    # -- Claude helpers -----------------------------------------------------

    def _anthropic_kwargs(self, messages: list[dict], tools: list[dict]) -> dict:
        system, converted = to_anthropic_messages(messages, self._raw_turns)
        kwargs: dict[str, Any] = {
            "model": settings.ANTHROPIC_CHAT_MODEL,
            "max_tokens": ANTHROPIC_MAX_TOKENS,
            "messages": converted,
            "tools": to_anthropic_tools(tools),
            # System prompt and tools never change, and each tool-loop turn
            # re-sends the previous one, so caching the prefix pays off.
            "cache_control": {"type": "ephemeral"},
        }
        if system:
            kwargs["system"] = system
        if settings.ANTHROPIC_EFFORT:
            kwargs["output_config"] = {"effort": settings.ANTHROPIC_EFFORT}
        if settings.ANTHROPIC_REFUSAL_FALLBACK:
            kwargs["betas"] = [ANTHROPIC_FALLBACK_BETA]
            kwargs["fallbacks"] = "default"
        return kwargs

    def _anthropic_turn(self, message) -> AssistantTurn:
        text = "".join(block.text for block in message.content if block.type == "text")

        tool_calls: list[ToolCall] = []
        # A turn cut off by max_tokens may hold a truncated tool call; a
        # refused turn must not run tools.
        if message.stop_reason not in ("max_tokens", "refusal"):
            tool_calls = [
                ToolCall(block.id, block.name, json.dumps(block.input))
                for block in message.content
                if block.type == "tool_use"
            ]
        if tool_calls:
            self._raw_turns[tool_calls[0].id] = message.content
        return AssistantTurn(content=text, tool_calls=tool_calls)
