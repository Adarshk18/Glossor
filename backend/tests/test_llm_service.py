import pytest

from app.config import Settings
from app.services import llm_service
from app.services.llm_service import (
    AssistantTurn,
    ChatBackend,
    NoProviderAvailable,
    to_anthropic_messages,
    to_anthropic_tools,
)
from app.services.tools_service import TOOLS


def _tool_call(call_id, name="search_document", arguments='{"query": "total"}'):
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}


def test_system_prompt_moves_to_system_field():
    system, messages = to_anthropic_messages(
        [
            {"role": "system", "content": "Be brief."},
            {"role": "user", "content": "Hi"},
        ]
    )
    assert system == "Be brief."
    assert messages == [{"role": "user", "content": "Hi"}]


def test_tool_calls_and_results_convert_to_claude_blocks():
    _, messages = to_anthropic_messages(
        [
            {"role": "user", "content": "What is the total?"},
            {
                "role": "assistant",
                "content": "Searching.",
                "tool_calls": [_tool_call("call.1"), _tool_call("call_2", "get_document_info", "{}")],
            },
            {"role": "tool", "tool_call_id": "call.1", "content": "Total: $5"},
            {"role": "tool", "tool_call_id": "call_2", "content": ""},
            {"role": "assistant", "content": "It is $5."},
        ]
    )

    assistant = messages[1]
    assert assistant["role"] == "assistant"
    assert assistant["content"][0] == {"type": "text", "text": "Searching."}
    assert assistant["content"][1] == {
        "type": "tool_use",
        "id": "call_1",  # "." is not allowed in Claude tool ids
        "name": "search_document",
        "input": {"query": "total"},
    }

    # Both results share one user message, ids match the sanitized tool_use ids.
    results = messages[2]
    assert results["role"] == "user"
    assert [b["tool_use_id"] for b in results["content"]] == ["call_1", "call_2"]
    assert results["content"][1]["content"] == "(no output)"

    assert messages[3] == {"role": "assistant", "content": "It is $5."}


def test_raw_claude_turn_is_replayed_unchanged():
    raw_blocks = [object(), object()]  # stands in for thinking + tool_use blocks
    _, messages = to_anthropic_messages(
        [
            {"role": "user", "content": "Q"},
            {"role": "assistant", "content": None, "tool_calls": [_tool_call("toolu_1")]},
            {"role": "tool", "tool_call_id": "toolu_1", "content": "R"},
        ],
        raw_turns={"toolu_1": raw_blocks},
    )
    assert messages[1] == {"role": "assistant", "content": raw_blocks}


def test_empty_assistant_messages_are_skipped():
    _, messages = to_anthropic_messages(
        [
            {"role": "user", "content": "Q1"},
            {"role": "assistant", "content": ""},
            {"role": "user", "content": "Q2"},
        ]
    )
    assert [m["content"] for m in messages] == ["Q1", "Q2"]


def test_bad_tool_arguments_become_empty_input():
    _, messages = to_anthropic_messages(
        [
            {"role": "user", "content": "Q"},
            {"role": "assistant", "tool_calls": [_tool_call("a", arguments="not json")]},
            {"role": "tool", "tool_call_id": "a", "content": "R"},
        ]
    )
    assert messages[1]["content"][0]["input"] == {}


def test_tools_convert_to_input_schema():
    converted = to_anthropic_tools(TOOLS)
    assert [t["name"] for t in converted] == ["search_document", "get_document_info"]
    assert converted[0]["input_schema"]["required"] == ["query"]


# --- provider fallback -----------------------------------------------------


@pytest.fixture
def two_providers(monkeypatch):
    monkeypatch.setattr(
        type(llm_service.settings),
        "chat_provider_order",
        property(lambda self: ["first", "second"]),
    )


def test_complete_falls_back_and_stays_on_the_working_provider(two_providers):
    calls = []

    def fake_complete(self, provider, messages, tools):
        calls.append(provider)
        if provider == "first":
            raise RuntimeError("no credits")
        return AssistantTurn(content="ok")

    backend = ChatBackend()
    backend._complete_with = fake_complete.__get__(backend)

    assert backend.complete(messages=[], tools=[]).content == "ok"
    assert backend.provider == "second"
    backend.complete(messages=[], tools=[])
    assert calls == ["first", "second", "second"]


def test_complete_raises_when_every_provider_fails(two_providers):
    backend = ChatBackend()

    def always_fail(provider, messages, tools):
        raise RuntimeError("down")

    backend._complete_with = always_fail
    with pytest.raises(NoProviderAvailable):
        backend.complete(messages=[], tools=[])


def test_stream_falls_back_before_any_output(two_providers):
    def fake_stream(provider, messages, tools):
        if provider == "first":
            raise RuntimeError("429")
        yield ("token", "Hel")
        yield ("token", "lo")
        yield ("turn", AssistantTurn(content="Hello"))

    backend = ChatBackend()
    backend._stream_with = fake_stream
    events = list(backend.stream(messages=[], tools=[]))
    assert events[0] == ("provider", "second")
    assert [v for k, v in events if k == "token"] == ["Hel", "lo"]
    assert events[-1][0] == "turn"


def test_stream_does_not_retry_after_tokens_were_shown(two_providers):
    def fake_stream(provider, messages, tools):
        yield ("token", "partial")
        raise RuntimeError("connection dropped")

    backend = ChatBackend()
    backend._stream_with = fake_stream
    with pytest.raises(RuntimeError, match="connection dropped"):
        list(backend.stream(messages=[], tools=[]))


# --- settings ----------------------------------------------------------------


def _settings(**overrides):
    base = {
        "DATABASE_URL": "postgresql://x",
        "SECRET_KEY": "s",
        "OPENAI_API_KEY": "",
        "ANTHROPIC_API_KEY": "",
        "GROQ_API_KEY": "",
        "EMBEDDING_PROVIDER": "local",
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)


def test_provider_order_skips_providers_without_keys():
    s = _settings(CHAT_PROVIDERS="openai, anthropic ,groq", ANTHROPIC_API_KEY="k", GROQ_API_KEY="g")
    assert s.chat_provider_order == ["anthropic", "groq"]


def test_settings_reject_no_usable_provider():
    with pytest.raises(ValueError, match="No chat provider"):
        _settings()


def test_settings_reject_unknown_provider():
    with pytest.raises(ValueError, match="unknown"):
        _settings(CHAT_PROVIDERS="anthropic,gemini", ANTHROPIC_API_KEY="k")


def test_openai_embeddings_need_an_openai_key():
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        _settings(ANTHROPIC_API_KEY="k", EMBEDDING_PROVIDER="openai")
