import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from app.services.chat_service import (
    TAG_QUOTE_LIMIT,
    _document_context,
    _turns_from_rows,
    tagged_question,
)


def _row(role, content, tool_calls=None, reply_to_id=None):
    return SimpleNamespace(
        id=uuid.uuid4(),
        role=role,
        content=content,
        tool_calls=tool_calls,
        reply_to_id=reply_to_id,
    )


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


def test_tagged_question_quotes_the_tagged_answer_first():
    answer = _row("assistant", "The total is 535.00 USD.")
    assert tagged_question(answer, "Is tax included?") == (
        '<tagged_message from="assistant">\nThe total is 535.00 USD.\n</tagged_message>'
        "\n\nIs tax included?"
    )
    question = _row("user", "Who is it billed to?")
    assert tagged_question(question, "Rephrase that").startswith(
        '<tagged_message from="user">\nWho is it billed to?\n'
    )


def test_untagged_or_missing_target_leaves_the_question_alone():
    assert tagged_question(None, "Q") == "Q"
    assert tagged_question(_row("assistant", ""), "Q") == "Q"


def test_long_tagged_messages_are_cut():
    quoted = tagged_question(_row("assistant", "x" * (TAG_QUOTE_LIMIT + 50)), "Q")
    assert "x" * TAG_QUOTE_LIMIT + " …" in quoted
    assert "x" * (TAG_QUOTE_LIMIT + 1) not in quoted


def test_stored_tagged_questions_are_rebuilt_the_same_way():
    # Every later request must repeat earlier turns word for word, or the
    # prompt cache stops matching.
    q1 = _row("user", "Q1")
    a1 = _row("assistant", "A1")
    q2 = _row("user", "Why?", reply_to_id=a1.id)
    turns = _turns_from_rows([q1, a1, q2])
    assert turns[2] == ("user", tagged_question(a1, "Why?"))
    assert _turns_from_rows([q1, a1, q2]) == turns


def test_tag_whose_message_was_deleted_is_ignored():
    q = _row("user", "Why?", reply_to_id=uuid.uuid4())
    assert _turns_from_rows([q]) == [("user", "Why?")]


def test_document_context_names_file_date_and_pages():
    document = SimpleNamespace(
        filename="invoice.pdf",
        created_at=datetime(2026, 3, 14, 9, 30, tzinfo=timezone.utc),
        page_count=3,
    )
    assert _document_context(document) == (
        "File name: invoice.pdf. Uploaded on 14 March 2026. 3 pages."
    )
