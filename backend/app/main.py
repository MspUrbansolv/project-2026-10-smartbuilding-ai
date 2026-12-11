"""FastAPI application factory and centralized error envelope handlers."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.app.config import get_settings
from backend.app.exceptions import InsightGenerationError, TelemetryUpstreamError
from backend.app.routes.analytics import router as analytics_router
from backend.app.schemas.analytics import ErrorResponse
from model.app.types import InsufficientOrDisconnectedDataError

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application with routes and error handlers.

    Usage: app = create_app()
    """
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    application = FastAPI(
        title="Smart Building Water Quality Forecasting & Insight API",
        version="0.1.0",
        description=(
            "Damped Holt's water quality forecasting (pH, TDS, turbidity) and "
            "Google AI Studio Gemini natural-language sensor insights."
        ),
    )

    @application.exception_handler(InsufficientOrDisconnectedDataError)
    async def handle_insufficient_data(
        _request: Request,
        exc: InsufficientOrDisconnectedDataError,
    ) -> JSONResponse:
        """Translate data sufficiency or sensor disconnect errors into HTTP 422."""
        envelope = ErrorResponse(
            code="INSUFFICIENT_OR_DISCONNECTED_DATA",
            message=exc.message,
            details=exc.details or None,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=envelope.model_dump(mode="json"),
        )

    @application.exception_handler(RequestValidationError)
    async def handle_request_validation(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        """Translate FastAPI/Pydantic request validation errors into standard envelope."""
        envelope = ErrorResponse(
            code="VALIDATION_ERROR",
            message="Request validation failed",
            details={"errors": jsonable_encoder(exc.errors())},
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=envelope.model_dump(mode="json"),
        )

    @application.exception_handler(InsightGenerationError)
    async def handle_insight_error(
        _request: Request,
        exc: InsightGenerationError,
    ) -> JSONResponse:
        """Translate Gemini API failures or missing configuration into HTTP 503."""
        envelope = ErrorResponse(
            code="LLM_INSIGHT_UNAVAILABLE",
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=envelope.model_dump(mode="json"),
        )

    @application.exception_handler(TelemetryUpstreamError)
    async def handle_telemetry_upstream_error(
        _request: Request,
        exc: TelemetryUpstreamError,
    ) -> JSONResponse:
        """Translate BE telemetry API failures or missing configuration into HTTP 503."""
        envelope = ErrorResponse(
            code="BE_TELEMETRY_UNAVAILABLE",
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=envelope.model_dump(mode="json"),
        )

    @application.exception_handler(Exception)
    async def handle_unexpected_error(
        _request: Request,
        exc: Exception,
    ) -> JSONResponse:
        """Catch unhandled exceptions without leaking internal traces or secrets."""
        logger.exception("Unhandled server exception: %s", type(exc).__name__)
        envelope = ErrorResponse(
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal error occurred",
            details=None,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=envelope.model_dump(mode="json"),
        )

    application.include_router(analytics_router)

    return application


app = create_app()
