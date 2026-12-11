"""FastAPI dependency injection providers wiring repositories, Gemini client, and services."""

from __future__ import annotations

from fastapi import Depends

from backend.app.config import Settings, get_settings
from backend.app.repositories.sensor_repository import (
    BeApiSensorRepository,
    SensorReadingRepository,
)
from backend.app.services.analytics_service import AnalyticsService
from backend.app.services.insight_generator import (
    GeminiInsightGenerator,
    InsightGenerator,
)


def get_sensor_repository(
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> SensorReadingRepository:
    """Provide the configured Phase 2 BE REST API sensor reading repository.

    Usage: Used internally via FastAPI Depends(get_sensor_repository).
    """
    return BeApiSensorRepository(
        base_url=settings.be_api_url,
        api_key=settings.be_api_key.get_secret_value(),
        timeout_seconds=settings.be_timeout_seconds,
    )


def get_insight_generator(
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> InsightGenerator:
    """Provide the Google AI Studio Gemini insight generator configured from .env settings.

    Usage: Used internally via FastAPI Depends(get_insight_generator).
    """
    return GeminiInsightGenerator(
        api_key=settings.gemini_api_key.get_secret_value(),
        model=settings.gemini_model,
        timeout_seconds=settings.gemini_timeout_seconds,
        language=settings.gemini_language,
    )


def get_analytics_service(
    repository: SensorReadingRepository = Depends(get_sensor_repository),  # noqa: B008
    insight_generator: InsightGenerator = Depends(get_insight_generator),  # noqa: B008
) -> AnalyticsService:
    """Provide an AnalyticsService wired with repository and Gemini insight dependencies.

    Usage: Used in route handlers via Depends(get_analytics_service).
    """
    return AnalyticsService(
        repository=repository,
        insight_generator=insight_generator,
    )

