"""Thin FastAPI route handlers for health, forecasting, and Gemini sensor insights."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from backend.app.dependencies import get_analytics_service
from backend.app.schemas.analytics import (
    ErrorResponse,
    ForecastRequest,
    ForecastResponse,
    HealthResponse,
    InsightRequest,
    InsightResponse,
    LampPowerRequest,
    LampPowerResponse,
    MonitoringPoint,
)
from backend.app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/api/v1", tags=["analytics"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check service liveness",
)
def health_check() -> HealthResponse:
    """Return service liveness status for health probes.

    Usage: GET /api/v1/health
    """
    return HealthResponse(status="ok")


@router.get(
    "/readings/recent",
    responses={503: {"model": ErrorResponse}},
    summary="Fetch recent sensor readings for temporary monitoring UI",
)
def get_recent_readings(
    point: Annotated[
        MonitoringPoint,
        Query(
            ...,
            description="Monitoring point identifier (titik-1, titik-2, titik-3, inlet, outlet).",
        ),
    ],
    minutes: int = Query(default=60, ge=5, le=1080),
    service: AnalyticsService = Depends(get_analytics_service),  # noqa: B008
) -> dict[str, object]:
    """Return recent pH, TDS, and turbidity readings for the requested monitoring point.

    Usage: GET /api/v1/readings/recent?point=titik-1&minutes=60
    """
    return service.get_recent_readings(point=point, minutes=minutes)


@router.post(
    "/forecast",
    response_model=ForecastResponse,
    responses={
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Forecast pH, TDS, and turbidity using Damped Holt's",
)
def create_forecast(
    payload: ForecastRequest,
    service: AnalyticsService = Depends(get_analytics_service),  # noqa: B008
) -> ForecastResponse:
    """Forecast pH, TDS, and turbidity at reference_time + horizon_minutes for a point.

    Usage: POST /api/v1/forecast with {"horizon_minutes": 60, "point": "titik-1"}
    """
    return service.generate_forecast(
        horizon_minutes=payload.horizon_minutes,
        point=payload.point,
    )


@router.post(
    "/insights",
    response_model=InsightResponse,
    responses={
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Generate historical per-sensor Gemini natural-language insights",
)
def create_insights(
    payload: InsightRequest,
    service: AnalyticsService = Depends(get_analytics_service),  # noqa: B008
) -> InsightResponse:
    """Return 3-paragraph Gemini insights for current_day or hour_range using available data.

    Usage: POST /api/v1/insights with {"mode": "hour_range", "start_hour": 8, "end_hour": 12}
    """
    return service.generate_insights(request=payload)


@router.post(
    "/lamp-power",
    response_model=LampPowerResponse,
    responses={422: {"model": ErrorResponse}},
    summary="Predict lamp_power (W) from illuminance (lux) using branching rules",
)
def predict_lamp_power(payload: LampPowerRequest) -> LampPowerResponse:
    """Predict lamp_power (W) from illuminance (lux) using threshold branching.

    Usage: POST /api/v1/lamp-power with {"illuminance": 250.0}
    """
    lamp_power = 180.0 if 150.0 <= payload.illuminance <= 500.0 else 1.3
    return LampPowerResponse(lamp_power=lamp_power)

