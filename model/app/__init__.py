"""Barrel exports for the pure water-quality forecasting and summary domain engine."""

from model.app.forecaster import clamp_value, forecast_all_parameters, forecast_parameter
from model.app.summarizer import (
    build_all_historical_insight_contexts,
    build_historical_insight_context,
)
from model.app.types import (
    ALL_PARAMETERS,
    DATA_ERROR_MESSAGE,
    DEFAULT_MAX_GAP_SECONDS,
    DEFAULT_SAMPLING_INTERVAL_SECONDS,
    MAX_HORIZON_MINUTES,
    MIN_HORIZON_MINUTES,
    PARAMETER_BOUNDS,
    PARAMETER_UNITS,
    DataCompletenessStatus,
    HoltModelParams,
    InsufficientOrDisconnectedDataError,
    ParameterForecast,
    SensorInsightContext,
    SensorParameter,
    SensorReading,
    TrendDirection,
)
from model.app.validation import (
    ceil_to_minute,
    compute_lookback_minutes,
    validate_all_parameters,
    validate_and_align_series,
)

__all__ = [
    "ALL_PARAMETERS",
    "DATA_ERROR_MESSAGE",
    "DEFAULT_MAX_GAP_SECONDS",
    "DEFAULT_SAMPLING_INTERVAL_SECONDS",
    "DataCompletenessStatus",
    "HoltModelParams",
    "InsufficientOrDisconnectedDataError",
    "MAX_HORIZON_MINUTES",
    "MIN_HORIZON_MINUTES",
    "PARAMETER_BOUNDS",
    "PARAMETER_UNITS",
    "ParameterForecast",
    "SensorInsightContext",
    "SensorParameter",
    "SensorReading",
    "TrendDirection",
    "build_all_historical_insight_contexts",
    "build_historical_insight_context",
    "ceil_to_minute",
    "clamp_value",
    "compute_lookback_minutes",
    "forecast_all_parameters",
    "forecast_parameter",
    "validate_all_parameters",
    "validate_and_align_series",
]

