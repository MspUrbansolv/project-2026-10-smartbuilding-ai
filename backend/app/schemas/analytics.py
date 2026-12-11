"""Pydantic v2 request, response, and error envelope DTOs for the analytics API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from model.app.types import (
    MAX_HORIZON_MINUTES,
    MIN_HORIZON_MINUTES,
    ParameterForecast,
    SensorParameter,
)

MonitoringPoint = Literal["titik-1", "titik-2", "titik-3", "inlet", "outlet"]


class HealthResponse(BaseModel):
    """Health check response payload confirming API liveness.

    Usage: HealthResponse(status="ok")
    """

    model_config = ConfigDict(frozen=True)

    status: Literal["ok"] = "ok"


class ForecastRequest(BaseModel):
    """Strict request payload specifying forecast horizon (5 to 360 min) and monitoring point.

    Usage: ForecastRequest(horizon_minutes=60, point="titik-1")
    """

    model_config = ConfigDict(extra="forbid")

    horizon_minutes: int = Field(
        ...,
        ge=MIN_HORIZON_MINUTES,
        le=MAX_HORIZON_MINUTES,
        description="Forecast horizon in minutes ahead (minimum 5, maximum 360).",
    )
    point: MonitoringPoint = Field(
        ...,
        description="Monitoring point identifier (titik-1, titik-2, titik-3, inlet, outlet).",
    )


class InsightRequest(BaseModel):
    """Strict request payload for historical Gemini insights (current day or hourly range).

    Usage: InsightRequest(point="titik-1", mode="hour_range", start_hour=8, end_hour=12)
    """

    model_config = ConfigDict(extra="forbid")

    point: MonitoringPoint = Field(
        ...,
        description="Monitoring point identifier (titik-1, titik-2, titik-3, inlet, outlet).",
    )
    mode: Literal["current_day", "hour_range"] = Field(
        default="current_day",
        description="Insight window mode: all data collected today or a specific hourly range.",
    )
    start_hour: int | None = Field(
        default=None,
        ge=0,
        le=23,
        description="Start hour (0-23, inclusive) required when mode='hour_range'.",
    )
    end_hour: int | None = Field(
        default=None,
        ge=1,
        le=24,
        description="End hour (1-24, exclusive/inclusive cap) required when mode='hour_range'.",
    )

    @model_validator(mode="after")
    def validate_hour_window(self) -> InsightRequest:
        """Ensure hour_range specifies start_hour < end_hour and current_day omits hours.

        Usage: Called automatically by Pydantic during InsightRequest validation.
        """
        if self.mode == "hour_range":
            if self.start_hour is None or self.end_hour is None:
                raise ValueError("start_hour and end_hour are required when mode is 'hour_range'")
            if self.start_hour >= self.end_hour:
                raise ValueError("start_hour must be strictly less than end_hour")
        elif self.start_hour is not None or self.end_hour is not None:
            raise ValueError("start_hour and end_hour must be omitted when mode is 'current_day'")
        return self


class SensorInsights(BaseModel):
    """Per-sensor natural-language insight paragraphs returned by Gemini API.

    Usage: SensorInsights(ph="...", tds="...", turbidity="...")
    """

    model_config = ConfigDict(extra="forbid")

    ph: str = Field(..., min_length=1, description="Natural-language insight paragraph for pH.")
    tds: str = Field(..., min_length=1, description="Natural-language insight paragraph for TDS.")
    turbidity: str = Field(
        ...,
        min_length=1,
        description="Natural-language insight paragraph for turbidity.",
    )


class ForecastResponse(BaseModel):
    """Forecast response containing single target-time predictions for pH, TDS, and turbidity.

    Usage: ForecastResponse(horizon_minutes=60, reference_time=..., target_timestamp=..., ...)
    """

    model_config = ConfigDict(frozen=True)

    horizon_minutes: int
    reference_time: datetime
    target_timestamp: datetime
    generated_at: datetime
    predictions: dict[SensorParameter, ParameterForecast]


class InsightResponse(BaseModel):
    """Historical Gemini natural-language insight response per sensor using available data.

    Usage: InsightResponse(mode="current_day", window_start=..., window_end=..., ...)
    """

    model_config = ConfigDict(frozen=True)

    mode: Literal["current_day", "hour_range"]
    window_start: datetime
    window_end: datetime
    generated_at: datetime
    sample_counts: dict[SensorParameter, int]
    sensor_insights: SensorInsights
    insight: str = Field(
        ...,
        description="Three natural-language paragraphs (pH, TDS, turbidity) separated by '\\n\\n'.",
    )


class LampPowerRequest(BaseModel):
    """Strict request payload for predicting lamp_power from illuminance (lux).

    Usage: LampPowerRequest(illuminance=250.0)
    """

    model_config = ConfigDict(extra="forbid")

    illuminance: float = Field(
        ...,
        ge=0.0,
        allow_inf_nan=False,
        description="Measured illuminance in lux (must be >= 0.0).",
    )


class LampPowerResponse(BaseModel):
    """Predicted lamp_power in watts (float) from rule-based illuminance branching.

    Usage: LampPowerResponse(lamp_power=180.0)
    """

    model_config = ConfigDict(frozen=True)

    lamp_power: float = Field(
        ...,
        ge=0.0,
        description="Predicted lamp power in watts.",
    )


class ErrorResponse(BaseModel):
    """Unified non-2xx API error envelope matching .harness/infra/contracts.md.

    Usage: ErrorResponse(code="VALIDATION_ERROR", message="Invalid horizon_minutes")
    """

    model_config = ConfigDict(frozen=True)

    code: str
    message: str
    details: dict[str, Any] | None = None
