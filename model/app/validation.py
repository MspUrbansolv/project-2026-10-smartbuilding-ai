"""Time-window calculations and continuity validation for water quality sensor series."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from model.app.types import (
    ALL_PARAMETERS,
    DATA_ERROR_MESSAGE,
    DEFAULT_MAX_GAP_SECONDS,
    DEFAULT_SAMPLING_INTERVAL_SECONDS,
    LOOKBACK_MULTIPLIER,
    MAX_HORIZON_MINUTES,
    MIN_HORIZON_MINUTES,
    MIN_REQUIRED_POINTS,
    PARAMETER_BOUNDS,
    InsufficientOrDisconnectedDataError,
    SensorParameter,
    SensorReading,
)


def ceil_to_minute(dt: datetime) -> datetime:
    """Ceil a timezone-aware datetime to the nearest integer minute in UTC.

    Usage: ref = ceil_to_minute(datetime.now(UTC))
    """
    if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
        raise ValueError("dt must be timezone-aware")
    utc_dt = dt.astimezone(UTC)
    truncated = utc_dt.replace(second=0, microsecond=0)
    if utc_dt > truncated:
        return truncated + timedelta(minutes=1)
    return truncated


def compute_lookback_minutes(horizon_minutes: int) -> int:
    """Compute the strict 3x lookback window in minutes for a validated forecast horizon.

    Usage: lookback = compute_lookback_minutes(60)  # returns 180
    """
    if not (MIN_HORIZON_MINUTES <= horizon_minutes <= MAX_HORIZON_MINUTES):
        raise ValueError(
            f"horizon_minutes must be between {MIN_HORIZON_MINUTES} and {MAX_HORIZON_MINUTES}"
        )
    return LOOKBACK_MULTIPLIER * horizon_minutes


def _check_physical_bounds(parameter: SensorParameter, value: float) -> bool:
    """Return True when value is finite and within physical sensor bounds."""
    if not math.isfinite(value):
        return False
    low, high = PARAMETER_BOUNDS[parameter]
    if value < low:
        return False
    return not (high is not None and value > high)


def validate_and_align_series(
    parameter: SensorParameter,
    readings: Sequence[SensorReading],
    reference_time: datetime,
    lookback_minutes: int,
    sampling_interval_seconds: int = DEFAULT_SAMPLING_INTERVAL_SECONDS,
    max_gap_seconds: int = DEFAULT_MAX_GAP_SECONDS,
) -> pd.Series:
    """Validate sufficiency, physical bounds, and continuity, then align to a 1-minute series.

    Usage: series = validate_and_align_series("ph", readings, ref_time, 180)
    """
    ref_utc = reference_time.astimezone(UTC)
    window_start = ref_utc - timedelta(minutes=lookback_minutes)

    if len(readings) < MIN_REQUIRED_POINTS:
        raise InsufficientOrDisconnectedDataError(
            DATA_ERROR_MESSAGE,
            details={
                "failed_parameters": {
                    parameter: f"insufficient points ({len(readings)} < {MIN_REQUIRED_POINTS})"
                }
            },
        )

    sorted_readings = sorted(readings, key=lambda r: r.recorded_at)

    for reading in sorted_readings:
        if reading.parameter != parameter:
            raise InsufficientOrDisconnectedDataError(
                DATA_ERROR_MESSAGE,
                details={
                    "failed_parameters": {
                        parameter: f"mismatched parameter '{reading.parameter}'"
                    }
                },
            )
        if not _check_physical_bounds(parameter, reading.value):
            raise InsufficientOrDisconnectedDataError(
                DATA_ERROR_MESSAGE,
                details={
                    "failed_parameters": {
                        parameter: f"out-of-range value {reading.value}"
                    }
                },
            )

    first_ts = sorted_readings[0].recorded_at
    last_ts = sorted_readings[-1].recorded_at

    start_gap = (first_ts - window_start).total_seconds()
    if start_gap > max_gap_seconds:
        raise InsufficientOrDisconnectedDataError(
            DATA_ERROR_MESSAGE,
            details={
                "failed_parameters": {
                    parameter: f"history starts {start_gap:.1f}s after lookback start"
                }
            },
        )

    end_gap = (ref_utc - last_ts).total_seconds()
    if end_gap > max_gap_seconds:
        raise InsufficientOrDisconnectedDataError(
            DATA_ERROR_MESSAGE,
            details={
                "failed_parameters": {
                    parameter: f"sensor stale by {end_gap:.1f}s before reference_time"
                }
            },
        )

    for prev, curr in zip(sorted_readings, sorted_readings[1:], strict=False):
        gap = (curr.recorded_at - prev.recorded_at).total_seconds()
        if gap > max_gap_seconds:
            raise InsufficientOrDisconnectedDataError(
                DATA_ERROR_MESSAGE,
                details={
                    "failed_parameters": {
                        parameter: f"mid-series gap of {gap:.1f}s exceeds {max_gap_seconds}s"
                    }
                },
            )

    # Deduplicate identical timestamps deterministically (keep last) and build uniform grid.
    deduped: dict[datetime, float] = {}
    for reading in sorted_readings:
        deduped[reading.recorded_at] = reading.value

    if len(deduped) < MIN_REQUIRED_POINTS:
        raise InsufficientOrDisconnectedDataError(
            DATA_ERROR_MESSAGE,
            details={
                "failed_parameters": {
                    parameter: (
                        f"insufficient unique timestamps ({len(deduped)} < {MIN_REQUIRED_POINTS})"
                    )
                }
            },
        )

    idx = pd.DatetimeIndex(list(deduped.keys()), tz=UTC)
    raw_series = pd.Series(list(deduped.values()), index=idx, dtype="float64")

    freq = f"{sampling_interval_seconds}s"
    resampled = raw_series.resample(freq).mean()
    if resampled.isna().any():
        # Safe linear fill only for sub-interval clock jitter; > max_gap_seconds already rejected.
        resampled = resampled.interpolate(method="time").bfill().ffill()

    if len(resampled) < MIN_REQUIRED_POINTS or not np.all(np.isfinite(resampled.to_numpy())):
        raise InsufficientOrDisconnectedDataError(
            DATA_ERROR_MESSAGE,
            details={"failed_parameters": {parameter: "aligned series invalid or too short"}},
        )

    return resampled


def validate_all_parameters(
    readings_by_param: Mapping[SensorParameter, Sequence[SensorReading]],
    reference_time: datetime,
    lookback_minutes: int,
    sampling_interval_seconds: int = DEFAULT_SAMPLING_INTERVAL_SECONDS,
    max_gap_seconds: int = DEFAULT_MAX_GAP_SECONDS,
) -> dict[SensorParameter, pd.Series]:
    """Validate all three water quality parameters and fail fast if any is invalid or disconnected.

    Usage: aligned = validate_all_parameters(readings_map, ref_time, 180)
    """
    aligned: dict[SensorParameter, pd.Series] = {}
    failed: dict[str, str] = {}

    for param in ALL_PARAMETERS:
        param_readings = readings_by_param.get(param, ())
        try:
            aligned[param] = validate_and_align_series(
                parameter=param,
                readings=param_readings,
                reference_time=reference_time,
                lookback_minutes=lookback_minutes,
                sampling_interval_seconds=sampling_interval_seconds,
                max_gap_seconds=max_gap_seconds,
            )
        except InsufficientOrDisconnectedDataError as exc:
            param_failures = exc.details.get("failed_parameters", {})
            failed[param] = str(param_failures.get(param, "validation failed"))

    if failed:
        raise InsufficientOrDisconnectedDataError(
            DATA_ERROR_MESSAGE,
            details={"failed_parameters": failed},
        )

    return aligned

