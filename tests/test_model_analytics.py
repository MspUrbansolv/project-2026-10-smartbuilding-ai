"""Unit tests for model/app lookback rules, continuity checks, Holt's forecasting, and summary."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from model.app import (
    DATA_ERROR_MESSAGE,
    InsufficientOrDisconnectedDataError,
    SensorParameter,
    SensorReading,
    build_all_historical_insight_contexts,
    ceil_to_minute,
    clamp_value,
    compute_lookback_minutes,
    forecast_all_parameters,
    validate_all_parameters,
    validate_and_align_series,
)


def _make_series(
    parameter: SensorParameter,
    reference_time: datetime,
    lookback_minutes: int,
    start_val: float,
    step_delta: float,
    skip_offsets: set[int] | None = None,
) -> list[SensorReading]:
    """Generate synthetic 1-minute readings covering [reference_time - lookback, reference_time]."""
    skipped = skip_offsets or set()
    readings: list[SensorReading] = []
    for idx, offset in enumerate(range(lookback_minutes, -1, -1)):
        if offset in skipped:
            continue
        readings.append(
            SensorReading(
                parameter=parameter,
                value=start_val + idx * step_delta,
                recorded_at=reference_time - timedelta(minutes=offset),
            )
        )
    return readings


def test_ceil_to_minute_rounds_up_partial_seconds() -> None:
    """Verify non-zero seconds/microseconds ceil to the next UTC minute."""
    dt = datetime(2026, 12, 8, 16, 20, 35, 123456, tzinfo=UTC)
    assert ceil_to_minute(dt) == datetime(2026, 12, 8, 16, 21, 0, tzinfo=UTC)


def test_ceil_to_minute_keeps_exact_minute_and_converts_tz() -> None:
    """Verify exact minute boundaries stay unchanged and non-UTC offsets normalize to UTC."""
    wib = timezone(timedelta(hours=7))
    dt = datetime(2026, 12, 8, 16, 20, 0, 0, tzinfo=wib)
    assert ceil_to_minute(dt) == datetime(2026, 12, 8, 9, 20, 0, tzinfo=UTC)


def test_ceil_to_minute_rejects_naive_datetime() -> None:
    """Verify timezone-naive timestamps raise ValueError."""
    with pytest.raises(ValueError, match="timezone-aware"):
        ceil_to_minute(datetime(2026, 12, 8, 16, 20, 35))


@pytest.mark.parametrize(
    ("horizon", "expected_lookback"),
    [(5, 15), (60, 180), (300, 900), (360, 1080)],
)
def test_compute_lookback_minutes_strict_3x(horizon: int, expected_lookback: int) -> None:
    """Verify strict 3x lookback window across valid horizon range."""
    assert compute_lookback_minutes(horizon) == expected_lookback


@pytest.mark.parametrize("invalid_horizon", [0, 4, 361, 600])
def test_compute_lookback_minutes_rejects_out_of_bounds(invalid_horizon: int) -> None:
    """Verify horizons below 5 or above 360 raise ValueError."""
    with pytest.raises(ValueError, match="horizon_minutes"):
        compute_lookback_minutes(invalid_horizon)


def test_validate_rejects_mid_series_disconnect() -> None:
    """Verify a >90s mid-series gap triggers exact 'Not enough data / disconnected' error."""
    ref = datetime(2026, 12, 8, 10, 0, 0, tzinfo=UTC)
    readings = _make_series("ph", ref, 30, 7.0, 0.001, skip_offsets={14, 15})
    with pytest.raises(InsufficientOrDisconnectedDataError) as exc_info:
        validate_and_align_series("ph", readings, ref, lookback_minutes=30)
    assert exc_info.value.message == DATA_ERROR_MESSAGE
    assert "ph" in exc_info.value.details["failed_parameters"]


def test_validate_rejects_stale_tail_and_out_of_bounds() -> None:
    """Verify stale sensor tails and physically impossible values fail continuity checks."""
    ref = datetime(2026, 12, 8, 10, 0, 0, tzinfo=UTC)
    stale = _make_series("tds", ref, 30, 250.0, 0.1, skip_offsets={0, 1, 2})
    with pytest.raises(InsufficientOrDisconnectedDataError, match=DATA_ERROR_MESSAGE):
        validate_and_align_series("tds", stale, ref, lookback_minutes=30)

    bad_ph = _make_series("ph", ref, 15, 7.0, 0.0)
    bad_ph[5] = SensorReading(parameter="ph", value=14.9, recorded_at=bad_ph[5].recorded_at)
    with pytest.raises(InsufficientOrDisconnectedDataError, match=DATA_ERROR_MESSAGE):
        validate_and_align_series("ph", bad_ph, ref, lookback_minutes=15)


def test_validate_all_parameters_fails_fast_when_one_sensor_disconnected() -> None:
    """Verify single-parameter disconnect fails the whole multi-parameter validation."""
    ref = datetime(2026, 12, 8, 10, 0, 0, tzinfo=UTC)
    readings: dict[SensorParameter, list[SensorReading]] = {
        "ph": _make_series("ph", ref, 30, 7.1, -0.001),
        "tds": _make_series("tds", ref, 30, 240.0, 0.2),
        "turbidity": _make_series("turbidity", ref, 30, 1.5, 0.01, skip_offsets={10, 11}),
    }
    with pytest.raises(InsufficientOrDisconnectedDataError) as exc_info:
        validate_all_parameters(readings, ref, lookback_minutes=30)
    assert exc_info.value.message == DATA_ERROR_MESSAGE
    assert list(exc_info.value.details["failed_parameters"].keys()) == ["turbidity"]


def test_damped_holt_forecast_and_summary_trends() -> None:
    """Verify Damped Holt's predicts trends, handles flatlines, and builds compact summaries."""
    ref = datetime(2026, 12, 8, 10, 0, 0, tzinfo=UTC)
    readings: dict[SensorParameter, list[SensorReading]] = {
        "ph": _make_series("ph", ref, 90, 7.2, 0.0),  # constant/flatline edge case
        "tds": _make_series("tds", ref, 90, 240.0, 0.3),  # rising
        "turbidity": _make_series("turbidity", ref, 90, 3.0, -0.01),  # falling
    }
    aligned = validate_all_parameters(readings, ref, lookback_minutes=90)
    forecasts = forecast_all_parameters(aligned, horizon_minutes=30, lookback_minutes=90)

    assert forecasts["ph"].predicted_value == pytest.approx(7.2, abs=1e-4)
    assert forecasts["tds"].predicted_value > aligned["tds"].iloc[-1]
    assert forecasts["turbidity"].predicted_value < aligned["turbidity"].iloc[-1]

    contexts = build_all_historical_insight_contexts(
        readings,
        window_start=ref - timedelta(minutes=90),
        window_end=ref,
    )
    assert contexts["ph"].trend_direction == "stable"
    assert contexts["tds"].trend_direction == "rising"
    assert contexts["turbidity"].trend_direction == "falling"
    assert contexts["ph"].data_status == "complete"


def test_historical_summary_tolerates_partial_and_empty_data() -> None:
    """Verify historical insight summary uses available data and marks partial/no_data."""
    ref = datetime(2026, 12, 8, 10, 0, 0, tzinfo=UTC)
    readings: dict[SensorParameter, list[SensorReading]] = {
        "ph": _make_series("ph", ref, 5, 7.1, 0.01),
        "tds": [],
        "turbidity": _make_series("turbidity", ref, 60, 1.5, 0.005, skip_offsets={20, 21, 22}),
    }
    contexts = build_all_historical_insight_contexts(
        readings,
        window_start=ref - timedelta(minutes=60),
        window_end=ref,
    )
    assert contexts["ph"].data_status == "partial"
    assert contexts["ph"].sample_count == 6
    assert contexts["tds"].data_status == "no_data"
    assert contexts["tds"].sample_count == 0
    assert contexts["turbidity"].sample_count == 58


def test_clamp_value_respects_physical_bounds() -> None:
    """Verify clamping enforces pH in [0, 14] and non-negative TDS/turbidity."""
    assert clamp_value("ph", -1.2) == 0.0
    assert clamp_value("ph", 15.8) == 14.0
    assert clamp_value("tds", -10.0) == 0.0
    assert clamp_value("turbidity", -0.5) == 0.0
