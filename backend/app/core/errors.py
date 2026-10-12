"""Small, centralized error-handling helpers for the API."""

import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return a stable validation response without exposing internals."""
    errors = []
    for error in exc.errors():
        safe_error = dict(error)
        safe_error["loc"] = list(error.get("loc", ()))
        if "ctx" in safe_error:
            safe_error["ctx"] = {
                str(key): str(value) for key, value in safe_error["ctx"].items()
            }
        errors.append(safe_error)
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Request validation failed.",
            "errors": errors,
        },
    )


async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """Log unexpected exceptions and return a generic response to clients."""
    logger.exception("Unhandled API exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred."},
    )
