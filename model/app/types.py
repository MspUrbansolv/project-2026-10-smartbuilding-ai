"""Core domain models, constants, and exceptions for water quality analytics."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SensorParameter = Literal["ph", "tds", "turbidity"]
TrendDirection = Literal["rising", "falling", "stable"]
DataCompletenessStatus = Literal["complete", "partial", "no_data"]

ALL_PARAMETERS: tuple[SensorParameter, ...] = ("ph", "tds", "turbidity")

PARAMETER_UNITS: dict[SensorParameter, str] = {
    "ph": "pH",
    "tds": "mg/L",
    "turbidity": "NTU",
}

PARAMETER_BOUNDS: dict[SensorParameter, tuple[float, float | None]] = {
    "ph": (0.0, 14.0),
    "tds": (0.0, None),
    "turbidity": (0.0, None),
}

MIN_HORIZON_MINUTES = 5
MAX_HORIZON_MINUTES = 360
LOOKBACK_MULTIPLIER = 3
DEFAULT_SAMPLING_INTERVAL_SECONDS = 60
DEFAULT_MAX_GAP_SECONDS = 90
MIN_REQUIRED_POINTS = 4

DATA_ERROR_MESSAGE = "Not enough data / disconnected"


class InsufficientOrDisconnectedDataError(Exception):
    """Domain error raised when sensor history is sparse, invalid, or disconnected mid-window.

    Usage: raise InsufficientOrDisconnectedDataError(details={"failed_parameters": {"ph": "gap"}})
    """

    def __init__(
        self,
        message: str = DATA_ERROR_MESSAGE,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class SensorReading(BaseModel):
    """Single timestamped water quality sensor observation normalized to UTC.

    Usage: SensorReading(parameter="ph", value=7.1, recorded_at=datetime.now(UTC))
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    parameter: SensorParameter
    value: float
    recorded_at: datetime

    @field_validator("recorded_at")
    @classmethod
    def ensure_utc_timezone(cls, dt: datetime) -> datetime:
        """Validate that timestamps are timezone-aware and normalize them to UTC.

        Usage: Called automatically by Pydantic when instantiating SensorReading.
        """
        if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
            raise ValueError("recorded_at must be timezone-aware")
        return dt.astimezone(UTC)

    @field_validator("value")
    @classmethod
    def ensure_finite_value(cls, val: float) -> float:
        """Reject NaN or infinite sensor readings at domain ingestion.

        Usage: Called automatically by Pydantic when instantiating SensorReading.
        """
        if not math.isfinite(val):
            raise ValueError("value must be a finite number")
        return val


class HoltModelParams(BaseModel):
    """Fitted smoothing parameters from Damped Holt's linear trend model.

    Usage: HoltModelParams(alpha=0.4, beta=0.1, phi=0.9)
    """

    model_config = ConfigDict(frozen=True)

    alpha: float = Field(..., description="Level smoothing coefficient (smoothing_level).")
    beta: float = Field(..., description="Trend smoothing coefficient (smoothing_trend).")
    phi: float = Field(..., description="Trend damping coefficient (damping_trend).")


class ParameterForecast(BaseModel):
    """Single target-time forecast output for one water quality parameter.

    Usage: ParameterForecast(parameter="ph", unit="pH", predicted_value=7.02, ...)
    """

    model_config = ConfigDict(frozen=True)

    parameter: SensorParameter
    unit: str
    predicted_value: float
    lookback_minutes: int
    input_points: int
    model_params: HoltModelParams


class SensorInsightContext(BaseModel):
    """Compact deterministic historical summary per sensor sent to the LLM insight generator.

    Usage: SensorInsightContext(parameter="ph", unit="pH", sample_count=60, ...)
    """

    model_config = ConfigDict(frozen=True)

    parameter: SensorParameter
    unit: str
    sample_count: int
    expected_points: int
    data_status: DataCompletenessStatus
    current_value: float | None = None
    min_value: float | None = None
    max_value: float | None = None
    mean_value: float | None = None
    std_value: float | None = None
    trend_direction: TrendDirection | None = None
    slope_per_hour: float | None = None

