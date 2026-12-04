"""Every error the API returns carries a message written for the person using
the app, never a stack trace, a validation dump or an exception's text.

- Request validation errors (422) name what to fix, in plain words.
- HTTP errors raised without a message of their own get one per status code.
- Anything unexpected is logged here and answered with a plain 500.
"""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any, Iterable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

SERVER_ERROR_MESSAGE = "Something went wrong on our side. Please try again in a moment."
INVALID_REQUEST_MESSAGE = (
    "Some of the details sent weren't valid. Please check them and try again."
)

STATUS_MESSAGES = {
    400: "That couldn't be done. Please try again.",
    401: "Please log in to continue.",
    403: "You don't have access to that.",
    404: "We couldn't find that. It may have been deleted.",
    405: "That action isn't available.",
    413: "That file is too large. Please upload a PDF of 20 MB or less.",
    429: "Too many requests at once. Please wait a moment and try again.",
}


def message_for_status(status_code: int) -> str:
    if status_code >= 500:
        return SERVER_ERROR_MESSAGE
    return STATUS_MESSAGES.get(status_code, INVALID_REQUEST_MESSAGE)


def validation_message(errors: Iterable[dict[str, Any]]) -> str:
    """One plain sentence for the first problem in a request."""
    for error in errors:
        loc = tuple(error.get("loc") or ())
        field = str(loc[-1]) if loc else ""
        kind = str(error.get("type") or "")

        if field == "email":
            return "Please enter a valid email address."
        if field == "password":
            if kind == "string_too_short":
                return "Your password needs at least 8 characters."
            return "Please enter your password."
        if field == "question":
            if kind == "string_too_long":
                return "That question is too long. Please keep it under 8,000 characters."
            return "Please type a question first."
        if field == "file":
            return "Please choose a PDF file to upload."
        if field in ("conversation_id", "edit_message_id", "reply_to_message_id"):
            return "That chat couldn't be found. Please start a new chat and try again."
        if loc and loc[0] == "path":
            return STATUS_MESSAGES[404]
    return INVALID_REQUEST_MESSAGE


async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": validation_message(exc.errors())})


async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = exc.detail
    # Raised without a message of its own, an HTTP error's detail is the bare
    # status phrase ("Not Found", "Method Not Allowed"...).
    if not isinstance(detail, str) or not detail or detail == HTTPStatus(exc.status_code).phrase:
        detail = message_for_status(exc.status_code)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": detail},
        headers=getattr(exc, "headers", None),
    )


class CatchUnexpectedErrors:
    """Answer any unexpected exception with a plain 500 message.

    Added inside the CORS middleware, so the browser can read the reply
    (Starlette's own last-resort handler sits outside CORS, so its 500s
    reach the page as a bare network failure).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def send_and_note(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, send_and_note)
        except Exception:
            logger.exception("Unhandled error on %s %s", scope.get("method"), scope.get("path"))
            if started:
                # Part of the reply is already out; nothing clean can follow.
                raise
            response = JSONResponse(status_code=500, content={"detail": SERVER_ERROR_MESSAGE})
            await response(scope, receive, send)


def install_error_handlers(app: FastAPI) -> None:
    """Call before adding CORSMiddleware, so CORS wraps the catch-all."""
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_middleware(CatchUnexpectedErrors)
