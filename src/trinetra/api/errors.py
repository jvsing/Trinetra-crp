"""Typed API errors that serialise as ``ErrorResponse`` (spec §41)."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

from trinetra.api.schemas._common import ErrorResponse


class ApiError(Exception):
    """Raised by routers; converted to an ``ErrorResponse`` JSON body."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        detail: dict | list | None = None,
    ) -> None:
        self.status_code = status_code
        self.body = ErrorResponse(code=code, message=message, detail=detail)
        super().__init__(message)


async def api_error_handler(_request: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=exc.body.model_dump(),
    )


def not_found(entity: str, identifier: object) -> ApiError:
    return ApiError(
        status_code=404,
        code="not_found",
        message=f"{entity} '{identifier}' was not found.",
    )
