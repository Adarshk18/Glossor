"""Everything Glossor sends to Claude.

Uploaded PDFs go to Anthropic's Files API once. To answer a question, Claude
gets the whole PDF (by its file id) as a document block with citations on,
followed by the conversation so far. Claude reads each page's text and image,
so scanned pages, charts and tables are read too, and its citations name the
pages an answer came from.

Prompt caching keeps follow-up questions cheap: the document block carries a
cache breakpoint (shared by every conversation about that PDF), and the
top-level cache_control caches the conversation up to the newest message.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Iterator

import anthropic

from app.config import settings

logger = logging.getLogger(__name__)

MAX_TOKENS = 16000
FALLBACK_BETA = "server-side-fallback-2026-07-01"

REFUSAL_NOTE = "I can't help with that request."
MODEL_UNAVAILABLE_MESSAGE = (
    "I couldn't reach Claude. Please try again in a moment."
)
DOCUMENT_MISSING_MESSAGE = (
    "Claude can't find its copy of this PDF any more. Please upload it again."
)
DOCUMENT_TOO_LONG_MESSAGE = (
    "This PDF is too long for Claude to read in one go. Try a shorter PDF, "
    "or split it into parts."
)
CLAUDE_BUSY_MESSAGE = (
    "Claude is very busy right now. Please try again in a minute."
)
CLAUDE_TIMEOUT_MESSAGE = (
    "Claude took too long to answer. Please try again."
)


@dataclass
class Answer:
    text: str = ""
    sources: list[str] = field(default_factory=list)


@lru_cache(maxsize=1)
def client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=180.0)


# ---------------------------------------------------------------------------
# Files API
# ---------------------------------------------------------------------------


def upload_pdf(filename: str, data: bytes) -> str:
    """Upload a PDF and return its Anthropic file id."""
    metadata = client().files.upload(file=(filename, data, "application/pdf"))
    return metadata.id


def delete_file(file_id: str) -> None:
    """Delete an uploaded file. A file that is already gone counts as deleted."""
    try:
        client().files.delete(file_id)
    except anthropic.NotFoundError:
        logger.info("Anthropic file %s was already deleted", file_id)


# ---------------------------------------------------------------------------
# Request building
# ---------------------------------------------------------------------------


def document_block(file_id: str, title: str, context: str) -> dict:
    return {
        "type": "document",
        "source": {"type": "file", "file_id": file_id},
        "title": title,
        "context": context,
        "citations": {"enabled": True},
        # Cached once per PDF, so a new conversation about it reads the PDF
        # from the cache too.
        "cache_control": {"type": "ephemeral"},
    }


def build_messages(document: dict, turns: list[tuple[str, str]]) -> list[dict]:
    """Messages for Claude: the PDF, then the conversation, oldest first.

    turns holds (role, text) pairs ending with the new question. Empty turns
    are dropped and back-to-back turns from one role are joined (a question
    whose answer failed leaves two user turns in a row). The PDF goes in the
    first user message, ahead of its text, so the prefix every request
    shares stays the same and can be cached.
    """
    merged: list[tuple[str, str]] = []
    for role, text in turns:
        if role not in ("user", "assistant") or not text:
            continue
        if merged and merged[-1][0] == role:
            merged[-1] = (role, f"{merged[-1][1]}\n\n{text}")
        else:
            merged.append((role, text))

    while merged and merged[0][0] != "user":
        merged.pop(0)

    messages: list[dict] = []
    for index, (role, text) in enumerate(merged):
        if index == 0:
            content: Any = [document, {"type": "text", "text": text}]
        else:
            content = text
        messages.append({"role": role, "content": content})
    return messages


def _request(system: str, messages: list[dict]) -> dict:
    kwargs: dict[str, Any] = {
        "model": settings.ANTHROPIC_CHAT_MODEL,
        "max_tokens": MAX_TOKENS,
        "system": system,
        "messages": messages,
        "cache_control": {"type": "ephemeral"},
    }
    if settings.ANTHROPIC_EFFORT:
        kwargs["output_config"] = {"effort": settings.ANTHROPIC_EFFORT}
    if settings.ANTHROPIC_REFUSAL_FALLBACK:
        kwargs["betas"] = [FALLBACK_BETA]
        kwargs["fallbacks"] = "default"
    return kwargs


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------


def _source_label(citation: Any) -> str:
    if getattr(citation, "type", None) == "page_location":
        start = citation.start_page_number
        last = citation.end_page_number - 1  # end_page_number is exclusive
        return f"Page {start}" if last <= start else f"Pages {start}-{last}"
    return "Document"


def _normalized(text: str) -> str:
    return " ".join(text.split()).casefold()


def _is_pasted_quote(previous: str, text: str, citations: list[Any]) -> bool:
    """A cited block that copies the page word for word, standing on its own.

    Claude sometimes follows a sentence with the page excerpt that backs it
    up, as a cited block of its own. Run into the answer it reads like
    repeated text. Cited phrases inside Claude's own sentences don't count.
    """
    quote = _normalized(text)
    if len(quote) < 12:
        return False
    # Only right after a finished sentence: a cited value after "Total: " or
    # "- " belongs to Claude's own line.
    before = previous.rstrip()
    if not before or before[-1] not in ".!?":
        return False
    return any(
        quote in _normalized(getattr(c, "cited_text", "") or "") for c in citations
    )


def render_block(previous: str, text: str, citations: list[Any]) -> str:
    """A text block as shown to the user, given the answer so far.

    With citations on, one answer arrives as several text blocks; joined in
    order they are the full answer. A pasted page excerpt is set off as a
    quote with its page, so it reads as evidence rather than repetition.
    """
    if not citations or not _is_pasted_quote(previous, text, citations):
        return text
    lead = "" if not previous or previous.endswith("\n") else "\n"
    return f"{lead}“{text.strip()}” ({_source_label(citations[0]).lower()})"


def answer_from(message: Any) -> Answer:
    """The answer's text, and each cited passage once, in order."""
    text = ""
    sources: list[str] = []
    for block in message.content:
        if block.type != "text":
            continue
        citations = list(getattr(block, "citations", None) or [])
        text += render_block(text, block.text, citations)
        for citation in citations:
            cited = getattr(citation, "cited_text", "") or ""
            cited = "\n".join(cited.splitlines()).strip()
            label = _source_label(citation)
            source = f"{label}: {cited}" if cited else label
            if source not in sources:
                sources.append(source)

    if message.stop_reason == "refusal":
        text += refusal_suffix(text)
    return Answer(text=text, sources=sources)


def refusal_suffix(text: str) -> str:
    return f"\n\n{REFUSAL_NOTE}" if text else REFUSAL_NOTE


def _log_usage(message: Any) -> None:
    usage = getattr(message, "usage", None)
    if usage is None:
        return
    logger.info(
        "Claude %s: input=%s cache_write=%s cache_read=%s output=%s stop=%s",
        getattr(message, "model", "?"),
        usage.input_tokens,
        usage.cache_creation_input_tokens,
        usage.cache_read_input_tokens,
        usage.output_tokens,
        message.stop_reason,
    )


def user_message_for(exc: Exception) -> str:
    """What to tell the user when a request to Claude failed."""
    if isinstance(exc, anthropic.NotFoundError):
        return DOCUMENT_MISSING_MESSAGE
    if isinstance(exc, (anthropic.RateLimitError, anthropic.OverloadedError)):
        return CLAUDE_BUSY_MESSAGE
    if isinstance(exc, anthropic.APITimeoutError):
        return CLAUDE_TIMEOUT_MESSAGE
    if isinstance(exc, anthropic.BadRequestError):
        detail = str(exc).lower()
        if "context window" in detail or "prompt is too long" in detail:
            return DOCUMENT_TOO_LONG_MESSAGE
    return MODEL_UNAVAILABLE_MESSAGE


# ---------------------------------------------------------------------------
# Asking
# ---------------------------------------------------------------------------


def complete_answer(system: str, messages: list[dict]) -> Answer:
    message = client().beta.messages.create(**_request(system, messages))
    _log_usage(message)
    return answer_from(message)


@dataclass
class _BlockState:
    citations: list[Any] = field(default_factory=list)
    held: str = ""
    streaming: bool = False


def stream_answer(system: str, messages: list[dict]) -> Iterator[tuple[str, Any]]:
    """Yield ("token", text) as Claude writes, then ("answer", Answer).

    Uncited text streams as it arrives. A cited block's citation arrives
    before its text, so a cited block (short: a phrase or an excerpt) is held
    until it ends and then shown through render_block, like the final answer.
    """
    shown = ""
    blocks: dict[int, _BlockState] = {}
    with client().beta.messages.stream(**_request(system, messages)) as stream:
        for event in stream:
            if event.type == "content_block_start":
                if event.content_block.type == "text":
                    blocks[event.index] = _BlockState()
            elif event.type == "content_block_delta" and event.index in blocks:
                state = blocks[event.index]
                if event.delta.type == "citations_delta":
                    state.citations.append(event.delta.citation)
                elif event.delta.type == "text_delta" and event.delta.text:
                    if state.citations and not state.streaming:
                        state.held += event.delta.text
                    else:
                        state.streaming = True
                        shown += event.delta.text
                        yield ("token", event.delta.text)
            elif event.type == "content_block_stop" and event.index in blocks:
                state = blocks.pop(event.index)
                if state.held:
                    piece = render_block(shown, state.held, state.citations)
                    shown += piece
                    yield ("token", piece)
        message = stream.get_final_message()

    _log_usage(message)
    answer = answer_from(message)
    # Keep exactly what the user saw, so the saved history matches the chat.
    answer.text = shown
    if message.stop_reason == "refusal":
        suffix = refusal_suffix(shown)
        answer.text += suffix
        yield ("token", suffix)
    yield ("answer", answer)
