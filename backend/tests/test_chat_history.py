from app.services.chat_service import _drop_incomplete_tool_exchanges


def _call(call_id):
    return {"id": call_id, "type": "function", "function": {"name": "search_document", "arguments": "{}"}}


def test_complete_tool_exchange_is_kept():
    history = [
        {"role": "user", "content": "Q"},
        {"role": "assistant", "tool_calls": [_call("a"), _call("b")]},
        {"role": "tool", "tool_call_id": "a", "content": "A"},
        {"role": "tool", "tool_call_id": "b", "content": "B"},
        {"role": "assistant", "content": "Answer"},
    ]
    assert _drop_incomplete_tool_exchanges(history) == history


def test_tool_call_missing_a_result_is_dropped_with_its_partial_results():
    history = [
        {"role": "user", "content": "Q1"},
        {"role": "assistant", "tool_calls": [_call("a"), _call("b")]},
        {"role": "tool", "tool_call_id": "a", "content": "A"},
        # stream abandoned before tool "b" ran
        {"role": "user", "content": "Q2"},
    ]
    assert _drop_incomplete_tool_exchanges(history) == [
        {"role": "user", "content": "Q1"},
        {"role": "user", "content": "Q2"},
    ]


def test_orphan_tool_results_are_dropped():
    history = [
        {"role": "user", "content": "Q"},
        {"role": "tool", "tool_call_id": "x", "content": "stray"},
        {"role": "assistant", "content": "A"},
    ]
    assert _drop_incomplete_tool_exchanges(history) == [
        {"role": "user", "content": "Q"},
        {"role": "assistant", "content": "A"},
    ]
