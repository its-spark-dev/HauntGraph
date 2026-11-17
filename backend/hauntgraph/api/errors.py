"""Uniform error bodies (Task 12.1).

Every error is ``{"error": {"code": str, "message": str, ...}}``. Request
validation failures are mapped to HTTP 400 (the design says 400, not 422) and
list only ``loc``/``msg``/``type``; the offending input is never echoed back.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

#: Fixed client-facing text for an unexpected failure (never derived from the exception).
INTERNAL_ERROR_MESSAGE = "an internal error occurred"


class ApiError(Exception):
    """An error with an explicit HTTP status and machine-readable code."""

    def __init__(
        self, status_code: int, code: str, message: str, extra: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.extra = extra or {}


def error_body(code: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, **extra}}


def not_found(what: str, identifier: str) -> ApiError:
    return ApiError(404, "not_found", f"{what} {identifier!r} not found")


async def _api_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return JSONResponse(
        status_code=exc.status_code, content=error_body(exc.code, exc.message, **exc.extra)
    )


async def _validation_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    details = [
        {
            "loc": [str(part) for part in err.get("loc", ())],
            "msg": str(err.get("msg", "")),
            "type": str(err.get("type", "")),
        }
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=400,
        content=error_body("validation_error", "request validation failed", details=details),
    )


async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all: log the real exception server-side, answer a fixed generic JSON 500."""
    logger.error(
        "unhandled error on %s %s",
        request.method,
        request.url.path,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(
        status_code=500, content=error_body("internal_error", INTERNAL_ERROR_MESSAGE)
    )


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(Exception, _unhandled_handler)
