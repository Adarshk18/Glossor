from datetime import datetime, timezone
from types import SimpleNamespace

from app.services.chat_service import _document_context, _turns_from_rows


def _row(role, content, tool_calls=None):
    return SimpleNamespace(role=role, content=content, tool_calls=tool_calls)


def test_questions_and_answers_are_kept_in_order():
    rows = [_row("user", "Q1"), _row("assistant", "A1"), _row("user", "Q2")]
    assert _turns_from_rows(rows) == [
        ("user", "Q1"),
        ("assistant", "A1"),
        ("user", "Q2"),
    ]


def test_tool_era_rows_are_dropped():
    # Conversations stored before Claude read the whole PDF.
    rows = [
        _row("system", "old prompt"),
        _row("user", "Q"),
        _row("assistant", "Searching.", tool_calls=[{"id": "a"}]),
        _row("assistant", None, tool_calls=[{"id": "b"}]),
        _row("tool", "chunk text"),
        _row("assistant", "Answer"),
    ]
    assert _turns_from_rows(rows) == [("user", "Q"), ("assistant", "Answer")]


def test_empty_messages_are_dropped():
    assert _turns_from_rows([_row("user", ""), _row("assistant", None)]) == []


def test_document_context_names_file_date_and_pages():
    document = SimpleNamespace(
        filename="invoice.pdf",
        created_at=datetime(2026, 3, 14, 9, 30, tzinfo=timezone.utc),
        page_count=3,
    )
    assert _document_context(document) == (
        "File name: invoice.pdf. Uploaded on 14 March 2026. 3 pages."
    )
