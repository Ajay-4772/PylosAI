"""Unified OpenAI-compatible error types and FastAPI exception handlers."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from pylosai.core.middleware import get_request_id


class ErrorDetail(BaseModel):
    """OpenAI-compatible error payload."""

    message: str
    type: str
    param: str | None = None
    code: str | None = None


class ErrorResponse(BaseModel):
    """Top-level OpenAI-compatible error envelope."""

    error: ErrorDetail


class GatewayError(Exception):
    """Base exception for all structured gateway errors."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 500,
        error_type: str = "gateway_error",
        code: str | None = None,
        param: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_type = error_type
        self.code = code
        self.param = param


class ProviderError(GatewayError):
    """Raised when an upstream LLM provider returns an error or times out."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 502,
        code: str | None = "upstream_error",
    ) -> None:
        super().__init__(
            message,
            status_code=status_code,
            error_type="upstream_error",
            code=code,
        )


class ModelNotFoundError(GatewayError):
    """Raised when a requested model cannot be routed to any configured provider."""

    def __init__(self, model: str) -> None:
        super().__init__(
            f"Model '{model}' is not available or no provider is configured for it.",
            status_code=404,
            error_type="invalid_request_error",
            code="model_not_found",
            param="model",
        )


def _error_json_response(
    status_code: int,
    detail: ErrorDetail,
) -> JSONResponse:
    """Build a JSONResponse with X-Request-ID attached."""
    payload = ErrorResponse(error=detail).model_dump()
    headers: dict[str, str] = {}
    request_id = get_request_id()
    if request_id:
        headers["X-Request-ID"] = request_id
    return JSONResponse(status_code=status_code, content=payload, headers=headers)


def register_exception_handlers(app: FastAPI) -> None:
    """Attach unified OpenAI-compatible exception handlers to the FastAPI app."""

    @app.exception_handler(GatewayError)
    async def _handle_gateway_error(_request: Request, exc: GatewayError) -> JSONResponse:
        return _error_json_response(
            exc.status_code,
            ErrorDetail(
                message=exc.message,
                type=exc.error_type,
                param=exc.param,
                code=exc.code,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        loc = first.get("loc", ())
        param = str(loc[-1]) if loc else None
        msg = str(first.get("msg", "Invalid request payload"))
        return _error_json_response(
            400,
            ErrorDetail(
                message=msg,
                type="invalid_request_error",
                param=param,
                code="validation_error",
            ),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
        return _error_json_response(
            500,
            ErrorDetail(
                message="An unexpected internal error occurred.",
                type="internal_server_error",
                code="internal_error",
            ),
        )
