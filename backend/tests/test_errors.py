import anthropic
import httpx2
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient
from pydantic import BaseModel, EmailStr, Field

from app.core.errors import (
    INVALID_REQUEST_MESSAGE,
    SERVER_ERROR_MESSAGE,
    install_error_handlers,
    validation_message,
)
from app.services.llm_service import (
    CLAUDE_BUSY_MESSAGE,
    CLAUDE_TIMEOUT_MESSAGE,
    user_message_for,
)

ORIGIN = "http://localhost:3000"


class SignupBody(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class QuestionBody(BaseModel):
    question: str = Field(min_length=1, max_length=8000)


def _app() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[ORIGIN],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.post("/signup")
    def signup(body: SignupBody):
        return {"ok": True}

    @app.post("/ask")
    def ask(body: QuestionBody):
        return {"ok": True}

    @app.get("/plain-404")
    def plain_404():
        raise HTTPException(status_code=404)

    @app.get("/own-message")
    def own_message():
        raise HTTPException(status_code=400, detail="That file is empty.")

    @app.get("/boom")
    def boom():
        raise RuntimeError("psycopg2.OperationalError: connection refused")

    return app


client = TestClient(_app(), raise_server_exceptions=False)


def _detail(response) -> str:
    return response.json()["detail"]


def test_bad_email_and_short_password_are_explained():
    r = client.post("/signup", json={"email": "not-an-email", "password": "longenough"})
    assert r.status_code == 422
    assert _detail(r) == "Please enter a valid email address."

    r = client.post("/signup", json={"email": "a@example.com", "password": "short"})
    assert _detail(r) == "Your password needs at least 8 characters."


def test_question_problems_are_explained():
    assert _detail(client.post("/ask", json={"question": ""})) == "Please type a question first."
    assert "too long" in _detail(client.post("/ask", json={"question": "x" * 8001}))
    assert _detail(client.post("/ask", json={})) == "Please type a question first."


def test_broken_json_gets_a_plain_message():
    r = client.post("/ask", content=b"{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert _detail(r) == INVALID_REQUEST_MESSAGE


def test_bare_http_errors_get_a_sentence_and_own_messages_are_kept():
    assert _detail(client.get("/plain-404")) == "We couldn't find that. It may have been deleted."
    assert _detail(client.get("/no-such-route")) == "We couldn't find that. It may have been deleted."
    assert _detail(client.get("/own-message")) == "That file is empty."


def test_unexpected_errors_are_plain_and_readable_by_the_browser():
    r = client.get("/boom", headers={"Origin": ORIGIN})
    assert r.status_code == 500
    assert _detail(r) == SERVER_ERROR_MESSAGE
    assert "psycopg2" not in r.text
    # Without CORS headers the page would only see a network failure.
    assert r.headers.get("access-control-allow-origin") == ORIGIN


def test_validation_message_falls_back_to_a_plain_sentence():
    assert validation_message([]) == INVALID_REQUEST_MESSAGE
    assert validation_message([{"loc": ("body", "mystery"), "type": "x"}]) == INVALID_REQUEST_MESSAGE
    assert (
        validation_message([{"loc": ("path", "document_id"), "type": "uuid_parsing"}])
        == "We couldn't find that. It may have been deleted."
    )


def _status_error(cls, code):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("raw API text", response=httpx2.Response(code, request=request), body=None)


def test_busy_and_slow_claude_get_their_own_messages():
    assert user_message_for(_status_error(anthropic.RateLimitError, 429)) == CLAUDE_BUSY_MESSAGE
    assert user_message_for(_status_error(anthropic.OverloadedError, 529)) == CLAUDE_BUSY_MESSAGE
    timeout = anthropic.APITimeoutError(
        request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    )
    assert user_message_for(timeout) == CLAUDE_TIMEOUT_MESSAGE
