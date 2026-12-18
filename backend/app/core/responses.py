"""The house reply format: {"data": x, "error": null} or {"data": null, "error": "message"}."""

from __future__ import annotations

from typing import Any

from fastapi import status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class Envelope[T](BaseModel):
    """Documented shape of every reply, for the OpenAPI file."""

    data: T | None
    error: str | None


class ErrorEnvelope(BaseModel):
    """Documented shape of every error reply."""

    data: None = None
    error: str


ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorEnvelope, "description": text}
    for code, text in (
        (400, "The request was not accepted."),
        (401, "Not logged in."),
        (403, "Not allowed."),
        (404, "Not found."),
        (409, "Conflict with the current state."),
        (422, "The request has invalid values."),
        (503, "Not available right now."),
    )
}


def ok(data: Any, status_code: int = status.HTTP_200_OK) -> JSONResponse:
    return JSONResponse({"data": jsonable_encoder(data), "error": None}, status_code=status_code)


def fail(message: str, status_code: int) -> JSONResponse:
    return JSONResponse({"data": None, "error": message}, status_code=status_code)
