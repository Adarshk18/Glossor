from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app.config import Settings
from app.services import llm_service
from app.services.llm_service import (
    DOCUMENT_MISSING_MESSAGE,
    DOCUMENT_TOO_LONG_MESSAGE,
    MODEL_UNAVAILABLE_MESSAGE,
    REFUSAL_NOTE,
    answer_from,
    build_messages,
    document_block,
    user_message_for,
)

DOC = document_block("file_abc", "invoice.pdf", "File name: invoice.pdf.")


# --- request shape -----------------------------------------------------------


def test_document_block_reads_the_file_with_citations_and_a_cache_breakpoint():
    assert DOC == {
        "type": "document",
        "source": {"type": "file", "file_id": "file_abc"},
        "title": "invoice.pdf",
        "context": "File name: invoice.pdf.",
        "citations": {"enabled": True},
        "cache_control": {"type": "ephemeral"},
    }


def test_pdf_goes_first_in_the_first_question_only():
    messages = build_messages(
        DOC, [("user", "Q1"), ("assistant", "A1"), ("user", "Q2")]
    )
    assert messages == [
        {"role": "user", "content": [DOC, {"type": "text", "text": "Q1"}]},
        {"role": "assistant", "content": "A1"},
        {"role": "user", "content": "Q2"},
    ]


def test_question_without_an_answer_is_joined_with_the_next():
    messages = build_messages(DOC, [("user", "Q1"), ("user", "Q2")])
    assert messages == [
        {"role": "user", "content": [DOC, {"type": "text", "text": "Q1\n\nQ2"}]},
    ]


def test_empty_turns_other_roles_and_a_leading_answer_are_dropped():
    messages = build_messages(
        DOC,
        [
            ("assistant", "stray"),
            ("system", "ignored"),
            ("user", "Q1"),
            ("assistant", ""),
            ("tool", "R"),
            ("user", "Q2"),
        ],
    )
    assert messages == [
        {"role": "user", "content": [DOC, {"type": "text", "text": "Q1\n\nQ2"}]},
    ]


def test_request_caches_and_falls_back(monkeypatch):
    monkeypatch.setattr(llm_service.settings, "ANTHROPIC_EFFORT", "medium")
    monkeypatch.setattr(llm_service.settings, "ANTHROPIC_REFUSAL_FALLBACK", True)
    kwargs = llm_service._request("system", [{"role": "user", "content": "Q"}])
    assert kwargs["cache_control"] == {"type": "ephemeral"}
    assert kwargs["output_config"] == {"effort": "medium"}
    assert kwargs["fallbacks"] == "default"
    assert kwargs["betas"] == [llm_service.FALLBACK_BETA]
    assert kwargs["system"] == "system"
    assert "tools" not in kwargs


def test_request_without_effort_or_fallback(monkeypatch):
    monkeypatch.setattr(llm_service.settings, "ANTHROPIC_EFFORT", "")
    monkeypatch.setattr(llm_service.settings, "ANTHROPIC_REFUSAL_FALLBACK", False)
    kwargs = llm_service._request("system", [])
    assert "output_config" not in kwargs
    assert "fallbacks" not in kwargs and "betas" not in kwargs


# --- answers and sources -----------------------------------------------------


def _page(text, start, end):
    return SimpleNamespace(
        type="page_location",
        cited_text=text,
        start_page_number=start,
        end_page_number=end,
    )


def _text(text, citations=None):
    return SimpleNamespace(type="text", text=text, citations=citations)


def _message(blocks, stop_reason="end_turn"):
    return SimpleNamespace(content=blocks, stop_reason=stop_reason)


def test_answer_joins_text_blocks_and_lists_cited_pages_once():
    message = _message(
        [
            SimpleNamespace(type="thinking", thinking="..."),
            _text("The total is "),
            _text("535.00 USD", [_page("Total due: 535.00 USD ", 1, 2)]),
            _text(", billed to "),
            _text("Harbor Lane Bakery", [_page("Billed to: Harbor Lane Bakery", 2, 4)]),
            _text(".", [_page("Total due: 535.00 USD", 1, 2)]),
        ]
    )
    answer = answer_from(message)
    assert answer.text == "The total is 535.00 USD, billed to Harbor Lane Bakery."
    assert answer.sources == [
        "Page 1: Total due: 535.00 USD",
        "Pages 2-3: Billed to: Harbor Lane Bakery",
    ]


def test_answer_without_citations_has_no_sources():
    assert answer_from(_message([_text("Not in the document.")])).sources == []


def test_refusal_gets_a_note():
    assert answer_from(_message([_text("Partial")], "refusal")).text == (
        f"Partial\n\n{REFUSAL_NOTE}"
    )
    assert answer_from(_message([], "refusal")).text == REFUSAL_NOTE


PAGE_TEXT = "Billed to: Harbor Lane Bakery\r\nTotal due: 535.00 USD\r\nPayment terms: net 30 days"


def test_pasted_page_excerpt_is_set_off_as_a_quote():
    excerpt = _page(PAGE_TEXT, 1, 2)
    message = _message(
        [
            _text("The total due is 535.00 USD. "),
            _text("Billed to: Harbor Lane Bakery\nTotal due: 535.00 USD", [excerpt]),
            _text("\n\nIt is due in 30 days."),
        ]
    )
    assert answer_from(message).text == (
        "The total due is 535.00 USD. \n"
        "“Billed to: Harbor Lane Bakery\nTotal due: 535.00 USD” (page 1)"
        "\n\nIt is due in 30 days."
    )


def test_cited_phrases_inside_a_sentence_are_left_alone():
    excerpt = _page(PAGE_TEXT, 1, 2)
    message = _message(
        [
            _text("Charges:\n- "),
            _text("Total due: 535.00 USD", [excerpt]),  # verbatim, but mid-list
            _text(", payable "),
            _text("within thirty days", [excerpt]),  # Claude's own words
            _text("."),
        ]
    )
    assert answer_from(message).text == (
        "Charges:\n- Total due: 535.00 USD, payable within thirty days."
    )


def test_cited_values_after_a_label_stay_on_their_line():
    excerpt = _page(PAGE_TEXT, 1, 2)
    message = _message(
        [
            _text("Amounts:\n- Total: "),
            _text("Total due: 535.00 USD", [excerpt]),
            _text("\n- Terms:\n"),
            _text("Payment terms: net 30 days", [excerpt]),
        ]
    )
    assert answer_from(message).text == (
        "Amounts:\n- Total: Total due: 535.00 USD\n- Terms:\nPayment terms: net 30 days"
    )


def test_an_answer_that_is_only_an_excerpt_is_shown_as_is():
    message = _message([_text("Payment terms: net 30 days", [_page(PAGE_TEXT, 1, 2)])])
    assert answer_from(message).text == "Payment terms: net 30 days"


class _FakeStream:
    def __init__(self, events, final):
        self._events = events
        self._final = final

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        return iter(self._events)

    def get_final_message(self):
        return self._final


def _ev(kind, index, **delta):
    if kind == "start":
        return SimpleNamespace(
            type="content_block_start", index=index, content_block=SimpleNamespace(**delta)
        )
    if kind == "stop":
        return SimpleNamespace(type="content_block_stop", index=index)
    return SimpleNamespace(
        type="content_block_delta", index=index, delta=SimpleNamespace(**delta)
    )


def _stream_with(monkeypatch, events, final):
    fake_client = SimpleNamespace(
        beta=SimpleNamespace(
            messages=SimpleNamespace(stream=lambda **kw: _FakeStream(events, final))
        )
    )
    monkeypatch.setattr(llm_service, "client", lambda: fake_client)
    return list(llm_service.stream_answer("system", []))


def test_stream_shows_uncited_text_at_once_and_cited_blocks_whole(monkeypatch):
    excerpt = _page(PAGE_TEXT, 1, 2)
    blocks = [
        _text("The total is 535.00 USD. "),
        _text("Total due: 535.00 USD", [excerpt]),
        _text("\n\nDue in 30 days."),
    ]
    events = [
        _ev("start", 0, type="thinking"),
        _ev("delta", 0, type="thinking_delta", thinking="..."),
        _ev("stop", 0),
        _ev("start", 1, type="text", text=""),
        _ev("delta", 1, type="text_delta", text="The total is "),
        _ev("delta", 1, type="text_delta", text="535.00 USD. "),
        _ev("stop", 1),
        _ev("start", 2, type="text", text=""),
        _ev("delta", 2, type="citations_delta", citation=excerpt),
        _ev("delta", 2, type="text_delta", text="Total due: "),
        _ev("delta", 2, type="text_delta", text="535.00 USD"),
        _ev("stop", 2),
        _ev("start", 3, type="text", text=""),
        _ev("delta", 3, type="text_delta", text="\n\nDue in 30 days."),
        _ev("stop", 3),
    ]
    result = _stream_with(monkeypatch, events, _message(blocks))

    tokens = [v for k, v in result if k == "token"]
    assert tokens == [
        "The total is ",
        "535.00 USD. ",
        "\n“Total due: 535.00 USD” (page 1)",
        "\n\nDue in 30 days.",
    ]
    kind, answer = result[-1]
    assert kind == "answer"
    # What was streamed is what gets saved, and matches the non-streamed form.
    assert answer.text == "".join(tokens) == answer_from(_message(blocks)).text
    assert answer.sources == [
        "Page 1: Billed to: Harbor Lane Bakery\nTotal due: 535.00 USD\nPayment terms: net 30 days"
    ]


def test_stream_refusal_adds_the_note(monkeypatch):
    events = [
        _ev("start", 0, type="text", text=""),
        _ev("delta", 0, type="text_delta", text="Partial"),
        _ev("stop", 0),
    ]
    result = _stream_with(monkeypatch, events, _message([_text("Partial")], "refusal"))
    assert [v for k, v in result if k == "token"] == ["Partial", f"\n\n{REFUSAL_NOTE}"]
    assert result[-1][1].text == f"Partial\n\n{REFUSAL_NOTE}"


# --- errors ------------------------------------------------------------------


def _status_error(cls, code, message):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls(message, response=httpx2.Response(code, request=request), body=None)


def test_errors_become_plain_messages():
    assert (
        user_message_for(_status_error(anthropic.NotFoundError, 404, "file not found"))
        == DOCUMENT_MISSING_MESSAGE
    )
    assert (
        user_message_for(
            _status_error(anthropic.BadRequestError, 400, "Exceeds context window size")
        )
        == DOCUMENT_TOO_LONG_MESSAGE
    )
    assert (
        user_message_for(_status_error(anthropic.BadRequestError, 400, "bad field"))
        == MODEL_UNAVAILABLE_MESSAGE
    )
    assert user_message_for(RuntimeError("boom")) == MODEL_UNAVAILABLE_MESSAGE


def test_deleting_a_missing_file_is_not_an_error(monkeypatch):
    def gone(file_id):
        raise _status_error(anthropic.NotFoundError, 404, "not found")

    monkeypatch.setattr(
        llm_service, "client", lambda: SimpleNamespace(files=SimpleNamespace(delete=gone))
    )
    llm_service.delete_file("file_abc")


# --- settings ----------------------------------------------------------------


def _settings(**overrides):
    base = {"DATABASE_URL": "postgresql://x", "SECRET_KEY": "s", "ANTHROPIC_API_KEY": "k"}
    base.update(overrides)
    return Settings(_env_file=None, **base)


def test_settings_need_an_anthropic_key():
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        _settings(ANTHROPIC_API_KEY="  ")


def test_settings_ignore_old_provider_variables():
    s = _settings(OPENAI_API_KEY="old", EMBEDDING_PROVIDER="local", QDRANT_URL="x")
    assert s.ANTHROPIC_CHAT_MODEL == "claude-opus-5-5"
