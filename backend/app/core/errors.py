"""App errors and the handlers that turn them into the house reply format."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.core.responses import fail

logger = logging.getLogger(__name__)

SERVER_ERROR_MESSAGE = "Something went wrong on our side. Please try again."
NOT_FOUND_MESSAGE = "Not found."


class AppError(Exception):
    """An error with a plain message that is safe to show to the user."""

    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT


def validation_message(exc: RequestValidationError) -> str:
    """One plain sentence naming the first bad field."""
    errors = exc.errors()
    if not errors:
        return "The request is not valid."
    first = errors[0]
    where = ".".join(str(p) for p in first["loc"] if p not in ("body", "query", "path"))
    reason = str(first["msg"])
    if first["type"] == "value_error":  # our own plain sentence
        return reason.removeprefix("Value error, ")
    return f"{where}: {reason}" if where else reason


async def _app_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return fail(exc.message, exc.status_code)


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    message = NOT_FOUND_MESSAGE if exc.status_code == status.HTTP_404_NOT_FOUND else str(exc.detail)
    return fail(message, exc.status_code)


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    return fail(validation_message(exc), status.HTTP_422_UNPROCESSABLE_CONTENT)


def server_error_response() -> JSONResponse:
    return fail(SERVER_ERROR_MESSAGE, status.HTTP_500_INTERNAL_SERVER_ERROR)


def register_error_handlers(app: FastAPI) -> None:
    """Unhandled exceptions (500) are caught in the logging middleware, which knows the correlation id."""
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
