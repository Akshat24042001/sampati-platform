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


def ok(data: Any, status_code: int = status.HTTP_200_OK) -> JSONResponse:
    return JSONResponse({"data": jsonable_encoder(data), "error": None}, status_code=status_code)


def fail(message: str, status_code: int) -> JSONResponse:
    return JSONResponse({"data": None, "error": message}, status_code=status_code)
