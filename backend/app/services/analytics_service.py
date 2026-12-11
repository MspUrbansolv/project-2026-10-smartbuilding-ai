"""Orchestration service for fetch-first validation, forecasting, and Gemini insights."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pandas as pd

from backend.app.exceptions import InsightGenerationError
from backend.app.repositories.sensor_repository import SensorReadingRepository
from backend.app.schemas.analytics import (
    ForecastResponse,
    InsightRequest,
    InsightResponse,
    MonitoringPoint,
)
from backend.app.services.insight_generator import (
    InsightGenerator,
    format_insight_paragraphs,
)
from model.app.forecaster import forecast_all_parameters
from model.app.summarizer import build_all_historical_insight_contexts
from model.app.types import ParameterForecast, SensorParameter
from model.app.validation import (
    ceil_to_minute,
    compute_lookback_minutes,
    validate_all_parameters,
)


def _default_utc_now() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class AnalyticsService:
    """Coordinates repository fetches, model validation/forecasting, and Gemini insights.

    Usage: service = AnalyticsService(repository=repo, insight_generator=gemini_gen)
    """

    def __init__(
        self,
        repository: SensorReadingRepository,
        insight_generator: InsightGenerator | None = None,
        clock: Callable[[], datetime] = _default_utc_now,
    ) -> None:
        self._repository = repository
        self._insight_generator = insight_generator
        self._clock = clock

    def _fetch_validate_and_forecast(
        self,
        horizon_minutes: int,
        point: MonitoringPoint,
    ) -> tuple[
        datetime,
        datetime,
        datetime,
        dict[SensorParameter, pd.Series],
        dict[SensorParameter, ParameterForecast],
    ]:
        """Run fetch-first lookup, continuity validation, and Damped Holt's forecasting."""
        now_utc = self._clock().astimezone(UTC)
        reference_time = ceil_to_minute(now_utc)
        target_timestamp = reference_time + timedelta(minutes=horizon_minutes)
        lookback_minutes = compute_lookback_minutes(horizon_minutes)
        window_start = reference_time - timedelta(minutes=lookback_minutes)

        # Fetch from BE/repository FIRST, then validate sufficiency & continuity.
        raw_readings = self._repository.fetch_readings(
            start_time=window_start,
            end_time=reference_time,
            point=point,
        )
        aligned_series = validate_all_parameters(
            readings_by_param=raw_readings,
            reference_time=reference_time,
            lookback_minutes=lookback_minutes,
        )
        predictions = forecast_all_parameters(
            aligned_series=aligned_series,
            horizon_minutes=horizon_minutes,
            lookback_minutes=lookback_minutes,
        )
        return now_utc, reference_time, target_timestamp, aligned_series, predictions

    def get_recent_readings(
        self,
        point: MonitoringPoint,
        minutes: int = 60,
    ) -> dict[str, object]:
        """Fetch recent raw readings for a monitoring point.

        Usage: recent = service.get_recent_readings(point="titik-1", minutes=60)
        """
        now_utc = self._clock().astimezone(UTC)
        reference_time = ceil_to_minute(now_utc)
        window_start = reference_time - timedelta(minutes=minutes)
        raw_readings = self._repository.fetch_readings(
            start_time=window_start,
            end_time=reference_time,
            point=point,
        )
        return {
            "point": point,
            "reference_time": reference_time.isoformat(),
            "minutes": minutes,
            "sensors": {
                param: [
                    {"recorded_at": r.recorded_at.isoformat(), "value": r.value}
                    for r in readings
                ]
                for param, readings in raw_readings.items()
            },
        }

    def generate_forecast(
        self,
        horizon_minutes: int,
        point: MonitoringPoint,
    ) -> ForecastResponse:
        """Fetch sensor history, validate continuity, and return target-time forecasts.

        Usage: response = service.generate_forecast(horizon_minutes=60, point="titik-1")
        """
        generated_at, reference_time, target_timestamp, _, predictions = (
            self._fetch_validate_and_forecast(horizon_minutes=horizon_minutes, point=point)
        )
        return ForecastResponse(
            horizon_minutes=horizon_minutes,
            reference_time=reference_time,
            target_timestamp=target_timestamp,
            generated_at=generated_at,
            predictions=predictions,
        )

    def generate_insights(self, request: InsightRequest) -> InsightResponse:
        """Fetch historical data for current_day or hour_range and gather Gemini insights.

        Uses whatever valid data is available in the window without failing on gaps.

        Usage: response = service.generate_insights(InsightRequest(mode="current_day"))
        """
        if self._insight_generator is None:
            raise InsightGenerationError(
                "Insight generator is not configured.",
                details={"reason": "unconfigured_generator"},
            )

        now_utc = self._clock().astimezone(UTC)
        day_start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)

        if request.mode == "current_day":
            window_start = day_start
            window_end = now_utc
        else:
            assert request.start_hour is not None and request.end_hour is not None
            window_start = day_start + timedelta(hours=request.start_hour)
            requested_end = day_start + timedelta(hours=request.end_hour)
            window_end = min(requested_end, now_utc) if requested_end > now_utc else requested_end

        raw_readings = self._repository.fetch_readings(
            start_time=window_start,
            end_time=window_end,
            point=request.point,
        )
        contexts = build_all_historical_insight_contexts(
            readings_by_param=raw_readings,
            window_start=window_start,
            window_end=window_end,
        )
        sensor_insights = self._insight_generator.generate_insights(
            contexts=contexts,
            window_start=window_start,
            window_end=window_end,
        )
        insight_text = format_insight_paragraphs(sensor_insights)

        return InsightResponse(
            mode=request.mode,
            window_start=window_start,
            window_end=window_end,
            generated_at=now_utc,
            sample_counts={
                param: contexts[param].sample_count for param in ("ph", "tds", "turbidity")
            },
            sensor_insights=sensor_insights,
            insight=insight_text,
        )

