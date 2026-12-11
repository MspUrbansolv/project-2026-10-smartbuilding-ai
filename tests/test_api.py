"""API integration tests for health, Damped Holt's forecast, and Gemini insight endpoints."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.dependencies import get_analytics_service
from backend.app.main import create_app
from backend.app.repositories.sensor_repository import CsvMockSensorRepository, MockScenario
from backend.app.schemas.analytics import SensorInsights
from backend.app.services.analytics_service import AnalyticsService
from backend.app.services.insight_generator import GeminiInsightGenerator, InsightGenerator
from model.app.types import DATA_ERROR_MESSAGE, SensorInsightContext, SensorParameter

MOCK_CSV_PATH = Path("data/mock_sensor_readings.csv")
FIXED_CALL_TIME = datetime(2026, 12, 8, 9, 20, 35, tzinfo=UTC)
EXPECTED_CEILED_REF = datetime(2026, 12, 8, 9, 21, 0, tzinfo=UTC)


class StubInsightGenerator:
    """Deterministic offline test double for InsightGenerator."""

    def __init__(self) -> None:
        self.call_count = 0
        self.last_contexts: Mapping[SensorParameter, SensorInsightContext] | None = None

    def generate_insights(
        self,
        contexts: Mapping[SensorParameter, SensorInsightContext],
        window_start: datetime,
        window_end: datetime,
    ) -> SensorInsights:
        """Return deterministic 3-paragraph insights without calling the network."""
        self.call_count += 1
        self.last_contexts = contexts
        return SensorInsights(
            ph=(
                f"pH memiliki {contexts['ph'].sample_count} sampel "
                f"({contexts['ph'].data_status}) dari {window_start.isoformat()} "
                f"hingga {window_end.isoformat()}."
            ),
            tds=(
                f"TDS memiliki {contexts['tds'].sample_count} sampel "
                f"({contexts['tds'].data_status})."
            ),
            turbidity=(
                f"Turbidity memiliki {contexts['turbidity'].sample_count} sampel "
                f"({contexts['turbidity'].data_status})."
            ),
        )


def _build_client(
    scenario: MockScenario = "healthy",
    insight_generator: InsightGenerator | None = None,
) -> TestClient:
    """Build a FastAPI TestClient wired with deterministic clock and mock repository."""
    app = create_app()
    repo = CsvMockSensorRepository(csv_path=MOCK_CSV_PATH, scenario=scenario)
    service = AnalyticsService(
        repository=repo,
        insight_generator=insight_generator,
        clock=lambda: FIXED_CALL_TIME,
    )
    app.dependency_overrides[get_analytics_service] = lambda: service
    return TestClient(app)


def test_health_check_returns_ok() -> None:
    """Verify GET /api/v1/health returns HTTP 200 with status ok."""
    client = _build_client()
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_forecast_success_across_min_mid_and_max_horizons() -> None:
    """Verify POST /api/v1/forecast supports 5, 60, and 360 min using the dedicated CSV file."""
    client = _build_client(scenario="healthy")
    for horizon in (5, 60, 360):
        response = client.post(
            "/api/v1/forecast",
            json={"horizon_minutes": horizon, "point": "titik-1"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["horizon_minutes"] == horizon
        assert datetime.fromisoformat(body["reference_time"]) == EXPECTED_CEILED_REF
        assert datetime.fromisoformat(body["target_timestamp"]) == EXPECTED_CEILED_REF + timedelta(
            minutes=horizon
        )
        assert set(body["predictions"].keys()) == {"ph", "tds", "turbidity"}
        for param in ("ph", "tds", "turbidity"):
            pred = body["predictions"][param]
            assert pred["lookback_minutes"] == 3 * horizon
            assert pred["input_points"] >= 3 * horizon


def test_create_forecast_rejects_invalid_horizon_point_and_extra_fields() -> None:
    """Verify invalid horizon, missing/invalid point, and extra fields return 422."""
    client = _build_client()
    for bad_payload in (
        {"horizon_minutes": 4, "point": "titik-1"},
        {"horizon_minutes": 361, "point": "titik-1"},
        {"horizon_minutes": 60},
        {"horizon_minutes": 60, "point": "titik-99"},
        {"horizon_minutes": 60, "point": "titik-1", "domain": "clean_water"},
        {"horizon_minutes": 60, "point": "titik-1", "zone_id": "zone-A"},
    ):
        response = client.post("/api/v1/forecast", json=bad_payload)
        assert response.status_code == 422
        body = response.json()
        assert body["code"] == "VALIDATION_ERROR"


def test_create_forecast_returns_exact_error_when_disconnected_or_sparse() -> None:
    """Verify disconnected and sparse mock scenarios return 422 'Not enough data / disconnected'."""
    for scenario in ("disconnected", "sparse"):
        client = _build_client(scenario=scenario)
        response = client.post(
            "/api/v1/forecast",
            json={"horizon_minutes": 60, "point": "inlet"},
        )
        assert response.status_code == 422
        body = response.json()
        assert body["code"] == "INSUFFICIENT_OR_DISCONNECTED_DATA"
        assert body["message"] == DATA_ERROR_MESSAGE
        assert set(body["details"]["failed_parameters"].keys()) == {"ph", "tds", "turbidity"}


def test_get_recent_readings_requires_valid_point() -> None:
    """Verify GET /api/v1/readings/recent accepts valid point and rejects missing/invalid point."""
    client = _build_client(scenario="healthy")
    ok_res = client.get("/api/v1/readings/recent", params={"point": "outlet", "minutes": 15})
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["point"] == "outlet"
    assert set(body["sensors"].keys()) == {"ph", "tds", "turbidity"}

    missing_res = client.get("/api/v1/readings/recent", params={"minutes": 15})
    assert missing_res.status_code == 422
    assert missing_res.json()["code"] == "VALIDATION_ERROR"

    invalid_res = client.get("/api/v1/readings/recent", params={"point": "unknown"})
    assert invalid_res.status_code == 422
    assert invalid_res.json()["code"] == "VALIDATION_ERROR"


def test_create_insights_current_day_and_hour_range() -> None:
    """Verify POST /api/v1/insights supports current_day and hour_range with 3 paragraphs."""
    stub = StubInsightGenerator()
    client = _build_client(scenario="healthy", insight_generator=stub)

    res_day = client.post(
        "/api/v1/insights",
        json={"point": "titik-2", "mode": "current_day"},
    )
    assert res_day.status_code == 200
    body_day = res_day.json()
    assert body_day["mode"] == "current_day"
    assert len(body_day["insight"].split("\n\n")) == 3

    res_range = client.post(
        "/api/v1/insights",
        json={"point": "titik-2", "mode": "hour_range", "start_hour": 2, "end_hour": 6},
    )
    assert res_range.status_code == 200
    body_range = res_range.json()
    assert body_range["mode"] == "hour_range"
    assert stub.call_count == 2


def test_create_insights_uses_available_data_when_sparse_or_disconnected() -> None:
    """Verify POST /api/v1/insights still succeeds using available data when sparse/disconnected."""
    for scenario in ("sparse", "disconnected"):
        stub = StubInsightGenerator()
        client = _build_client(scenario=scenario, insight_generator=stub)
        response = client.post(
            "/api/v1/insights",
            json={"point": "titik-3", "mode": "current_day"},
        )
        assert response.status_code == 200
        assert stub.call_count == 1
        assert len(response.json()["insight"].split("\n\n")) == 3


def test_create_insights_rejects_invalid_hour_range() -> None:
    """Verify invalid hour_range combinations return 422 VALIDATION_ERROR."""
    stub = StubInsightGenerator()
    client = _build_client(scenario="healthy", insight_generator=stub)
    for bad in (
        {"point": "titik-1", "mode": "hour_range", "start_hour": 12, "end_hour": 8},
        {"point": "titik-1", "mode": "hour_range", "start_hour": 5},
        {"point": "titik-1", "mode": "current_day", "start_hour": 1, "end_hour": 2},
        {"mode": "current_day"},
    ):
        response = client.post("/api/v1/insights", json=bad)
        assert response.status_code == 422
        assert response.json()["code"] == "VALIDATION_ERROR"


def test_create_insights_returns_503_when_gemini_api_key_missing() -> None:
    """Verify missing GEMINI_API_KEY yields HTTP 503 LLM_INSIGHT_UNAVAILABLE safely."""
    real_gen_no_key = GeminiInsightGenerator(api_key="")
    client = _build_client(scenario="healthy", insight_generator=real_gen_no_key)

    response = client.post(
        "/api/v1/insights",
        json={"point": "titik-1", "mode": "current_day"},
    )
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "LLM_INSIGHT_UNAVAILABLE"
    assert "GEMINI_API_KEY" in body["message"]


def test_predict_lamp_power_branching_boundaries() -> None:
    """Verify POST /api/v1/lamp-power returns 180.0 W for 150.0..500.0 lux and 1.3 W otherwise."""
    client = _build_client()
    cases = [
        (0.0, 1.3),
        (149.9, 1.3),
        (150.0, 180.0),
        (250.5, 180.0),
        (500.0, 180.0),
        (500.1, 1.3),
        (2500.0, 1.3),
    ]
    for illuminance, expected in cases:
        response = client.post("/api/v1/lamp-power", json={"illuminance": illuminance})
        assert response.status_code == 200
        body = response.json()
        assert isinstance(body["lamp_power"], float)
        assert body["lamp_power"] == expected


def test_predict_lamp_power_rejects_invalid_inputs() -> None:
    """Verify negative, missing, non-numeric, or extra fields return 422 VALIDATION_ERROR."""
    client = _build_client()
    for bad_payload in (
        {"illuminance": -0.1},
        {},
        {"illuminance": "bright"},
        {"illuminance": 250.0, "extra": 1},
    ):
        response = client.post("/api/v1/lamp-power", json=bad_payload)
        assert response.status_code == 422
        assert response.json()["code"] == "VALIDATION_ERROR"
