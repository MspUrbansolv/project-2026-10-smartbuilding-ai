"""Deterministic historical summary builders for LLM water-quality insight generation."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime

import numpy as np

from model.app.types import (
    ALL_PARAMETERS,
    PARAMETER_BOUNDS,
    PARAMETER_UNITS,
    DataCompletenessStatus,
    SensorInsightContext,
    SensorParameter,
    SensorReading,
    TrendDirection,
)

# Minimum absolute hourly slope required to classify a sensor as rising/falling instead of stable.
STABILITY_SLOPE_THRESHOLDS_PER_HOUR: dict[SensorParameter, float] = {
    "ph": 0.02,
    "tds": 1.0,
    "turbidity": 0.05,
}


def _is_valid_value(parameter: SensorParameter, value: float) -> bool:
    """Return True when value is finite and within physical sensor bounds."""
    if not math.isfinite(value):
        return False
    low, high = PARAMETER_BOUNDS[parameter]
    if value < low:
        return False
    return not (high is not None and value > high)


def build_historical_insight_context(
    parameter: SensorParameter,
    readings: Sequence[SensorReading],
    window_start: datetime,
    window_end: datetime,
) -> SensorInsightContext:
    """Compute a compact historical summary for one sensor using whatever valid data is available.

    Usage: ctx = build_historical_insight_context("ph", readings, start_dt, end_dt)
    """
    window_minutes = max(1, int((window_end - window_start).total_seconds() // 60))
    expected_points = window_minutes + 1

    valid = sorted(
        (r for r in readings if r.parameter == parameter and _is_valid_value(parameter, r.value)),
        key=lambda r: r.recorded_at,
    )
    sample_count = len(valid)

    if sample_count == 0:
        return SensorInsightContext(
            parameter=parameter,
            unit=PARAMETER_UNITS[parameter],
            sample_count=0,
            expected_points=expected_points,
            data_status="no_data",
        )

    values = np.array([r.value for r in valid], dtype="float64")
    t0 = valid[0].recorded_at
    x_hours = np.array(
        [(r.recorded_at - t0).total_seconds() / 3600.0 for r in valid],
        dtype="float64",
    )

    if sample_count >= 2 and (x_hours[-1] - x_hours[0]) > 0 and not np.allclose(
        values, values[0], rtol=0.0, atol=1e-9
    ):
        slope_per_hour = float(np.polyfit(x_hours, values, 1)[0])
    else:
        slope_per_hour = 0.0

    threshold = STABILITY_SLOPE_THRESHOLDS_PER_HOUR[parameter]
    trend_direction: TrendDirection
    if slope_per_hour > threshold:
        trend_direction = "rising"
    elif slope_per_hour < -threshold:
        trend_direction = "falling"
    else:
        trend_direction = "stable"

    data_status: DataCompletenessStatus = (
        "complete" if sample_count >= max(1, int(expected_points * 0.9)) else "partial"
    )

    return SensorInsightContext(
        parameter=parameter,
        unit=PARAMETER_UNITS[parameter],
        sample_count=sample_count,
        expected_points=expected_points,
        data_status=data_status,
        current_value=round(float(values[-1]), 4),
        min_value=round(float(np.min(values)), 4),
        max_value=round(float(np.max(values)), 4),
        mean_value=round(float(np.mean(values)), 4),
        std_value=round(float(np.std(values)), 4),
        trend_direction=trend_direction,
        slope_per_hour=round(slope_per_hour, 4),
    )


def build_all_historical_insight_contexts(
    readings_by_param: Mapping[SensorParameter, Sequence[SensorReading]],
    window_start: datetime,
    window_end: datetime,
) -> dict[SensorParameter, SensorInsightContext]:
    """Build compact historical summaries across pH, TDS, and turbidity using available data.

    Usage: contexts = build_all_historical_insight_contexts(raw_readings, start_dt, end_dt)
    """
    return {
        param: build_historical_insight_context(
            parameter=param,
            readings=readings_by_param.get(param, ()),
            window_start=window_start,
            window_end=window_end,
        )
        for param in ALL_PARAMETERS
    }
