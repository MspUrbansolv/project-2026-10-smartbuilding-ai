"""Typed backend domain exceptions mapped by FastAPI centralized error handlers."""

from __future__ import annotations

from typing import Any


class InsightGenerationError(Exception):
    """Raised when the Google AI Studio Gemini API is unconfigured, times out, or fails.

    Usage: raise InsightGenerationError("Gemini insight service unavailable")
    """

    def __init__(
        self,
        message: str = "Unable to generate LLM water quality insights at this time",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class TelemetryUpstreamError(Exception):
    """Raised when the BE telemetry REST API is unconfigured, times out, or returns an error.

    Usage: raise TelemetryUpstreamError("BE telemetry API unavailable")
    """

    def __init__(
        self,
        message: str = "Unable to fetch historical telemetry from BE API",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details

