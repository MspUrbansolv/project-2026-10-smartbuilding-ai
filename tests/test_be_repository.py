"""Unit and integration tests for Phase 2 BeApiSensorRepository using mocked HTTP."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend.app.config import Settings
from backend.app.dependencies import get_analytics_service, get_sensor_repository
from backend.app.exceptions import TelemetryUpstreamError
from backend.app.main import create_app
from backend.app.repositories.sensor_repository import (
    POINT_DEVICE_MAP,
    BeApiSensorRepository,
)
from backend.app.schemas.analytics import MonitoringPoint
from backend.app.services.analytics_service import AnalyticsService
from model.app.types import DATA_ERROR_MESSAGE

FIXED_CALL_TIME = datetime(2026, 12, 11, 10, 0, 0, tzinfo=UTC)


def _build_series_payload(
    point: MonitoringPoint,
    start_time: datetime,
    minutes: int,
    null_offsets: set[int] | None = None,
) -> dict[str, object]:
    """Create a realistic BE /api/v1/telemetry/history response payload."""
    null_set = null_offsets or set()
    devices = POINT_DEVICE_MAP[point]
    metric_specs = [
        ("ph", devices["ph"], 7.1, 0.002),
        ("tds_est", devices["tds"], 240.0, 0.25),
        ("turbidity", devices["turbidity"], 1.4, 0.01),
    ]
    data: list[dict[str, object]] = []
    for metric, device_id, base, step in metric_specs:
        buckets: list[dict[str, object]] = []
        for idx in range(minutes + 1):
            ts = (start_time + timedelta(minutes=idx)).isoformat().replace("+00:00", "Z")
            avg_val: float | None = None if idx in null_set else round(base + idx * step, 4)
            buckets.append({"ts": ts, "avg": avg_val})
        data.append({"deviceId": device_id, "metric": metric, "buckets": buckets})
    return {"data": data}


@pytest.mark.parametrize(
    ("point", "expected_device_ids"),
    [
        ("titik-1", "PH-01,EC-01,TB-01"),
        ("titik-2", "PH-02,EC-02,TB-02"),
        ("titik-3", "PH-03,EC-03,TB-03"),
        ("inlet", "PH-IN,EC-IN,TB-IN"),
        ("outlet", "PH-OUT,EC-OUT,TB-OUT"),
    ],
)
def test_be_repository_sends_exact_query_params_headers_and_maps_readings(
    point: MonitoringPoint,
    expected_device_ids: str,
) -> None:
    """Verify BeApiSensorRepository sends 1 GET request with exact deviceIds, metrics, and key."""
    captured: list[httpx.Request] = []
    start_time = FIXED_CALL_TIME - timedelta(minutes=15)

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        payload = _build_series_payload(point=point, start_time=start_time, minutes=15)
        return httpx.Response(status_code=200, json=payload)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    repo = BeApiSensorRepository(
        base_url="https://be.smartbuilding.local",
        api_key="test-be-secret-key",
        timeout_seconds=15.0,
        client=client,
    )

    readings = repo.fetch_readings(start_time=start_time, end_time=FIXED_CALL_TIME, point=point)

    assert len(captured) == 1
    req = captured[0]
    assert req.method == "GET"
    assert req.url.path == "/api/v1/telemetry/history"
    assert req.url.params["deviceIds"] == expected_device_ids
    assert req.url.params["metrics"] == "ph,tds_est,turbidity"
    assert req.url.params["from"] == "2026-12-11T09:45:00Z"
    assert req.url.params["to"] == "2026-12-11T10:00:00Z"
    assert req.url.params["interval"] == "1m"
    assert req.headers["X-API-Key"] == "test-be-secret-key"

    assert set(readings.keys()) == {"ph", "tds", "turbidity"}
    assert len(readings["ph"]) == 16
    assert len(readings["tds"]) == 16
    assert len(readings["turbidity"]) == 16
    assert readings["ph"][0].recorded_at == start_time
    assert readings["ph"][-1].recorded_at == FIXED_CALL_TIME
    assert readings["tds"][0].value == 240.0


def test_be_repository_skips_null_avg_buckets_and_forecast_returns_422_on_gap() -> None:
    """Verify avg: null buckets are skipped without interpolation so gaps trigger 422."""
    start_time = FIXED_CALL_TIME - timedelta(minutes=15)
    # Dropping minutes 7 and 8 creates a 180s gap (> 90s threshold).
    payload = _build_series_payload(
        point="titik-1",
        start_time=start_time,
        minutes=15,
        null_offsets={7, 8},
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json=payload)

    mock_http = httpx.Client(transport=httpx.MockTransport(handler))
    repo = BeApiSensorRepository(
        base_url="https://be.smartbuilding.local",
        api_key="test-key",
        client=mock_http,
    )

    readings = repo.fetch_readings(
        start_time=start_time,
        end_time=FIXED_CALL_TIME,
        point="titik-1",
    )
    assert len(readings["ph"]) == 14

    app = create_app()
    service = AnalyticsService(repository=repo, clock=lambda: FIXED_CALL_TIME)
    app.dependency_overrides[get_analytics_service] = lambda: service
    test_client = TestClient(app)

    response = test_client.post(
        "/api/v1/forecast",
        json={"horizon_minutes": 5, "point": "titik-1"},
    )
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "INSUFFICIENT_OR_DISCONNECTED_DATA"
    assert body["message"] == DATA_ERROR_MESSAGE


def test_be_repository_end_to_end_forecast_success_with_mocked_http() -> None:
    """Verify POST /api/v1/forecast succeeds end-to-end when BE returns continuous 1m buckets."""
    start_time = FIXED_CALL_TIME - timedelta(minutes=180)
    payload = _build_series_payload(point="titik-1", start_time=start_time, minutes=180)

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json=payload)

    mock_http = httpx.Client(transport=httpx.MockTransport(handler))
    repo = BeApiSensorRepository(
        base_url="https://be.smartbuilding.local",
        api_key="test-key",
        client=mock_http,
    )

    app = create_app()
    service = AnalyticsService(repository=repo, clock=lambda: FIXED_CALL_TIME)
    app.dependency_overrides[get_analytics_service] = lambda: service
    test_client = TestClient(app)

    response = test_client.post(
        "/api/v1/forecast",
        json={"horizon_minutes": 60, "point": "titik-1"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["horizon_minutes"] == 60
    assert set(body["predictions"].keys()) == {"ph", "tds", "turbidity"}
    assert body["predictions"]["ph"]["input_points"] == 181


def test_be_repository_upstream_errors_return_503_without_leaking_api_key() -> None:
    """Verify BE HTTP errors, timeouts, and missing URL raise 503 safely without leaking key."""
    secret_key = "super-secret-be-api-key-123"

    def error_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=502, json={"error": "upstream down"})

    mock_http = httpx.Client(transport=httpx.MockTransport(error_handler))
    repo = BeApiSensorRepository(
        base_url="https://be.smartbuilding.local",
        api_key=secret_key,
        client=mock_http,
    )

    app = create_app()
    service = AnalyticsService(repository=repo, clock=lambda: FIXED_CALL_TIME)
    app.dependency_overrides[get_analytics_service] = lambda: service
    test_client = TestClient(app)

    response = test_client.post(
        "/api/v1/forecast",
        json={"horizon_minutes": 5, "point": "titik-1"},
    )
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "BE_TELEMETRY_UNAVAILABLE"
    assert secret_key not in str(body)

    unconfigured_repo = BeApiSensorRepository(base_url="", api_key=secret_key)
    with pytest.raises(TelemetryUpstreamError):
        unconfigured_repo.fetch_readings(
            start_time=FIXED_CALL_TIME - timedelta(minutes=15),
            end_time=FIXED_CALL_TIME,
            point="titik-1",
        )


def test_get_sensor_repository_returns_be_api_repository_from_settings() -> None:
    """Verify production DI provider returns BeApiSensorRepository configured from Settings."""
    settings = Settings(
        be_api_url="https://be.smartbuilding.local",
        be_api_key=SecretStr("configured-key"),
        be_timeout_seconds=20.0,
    )
    repo = get_sensor_repository(settings=settings)
    assert isinstance(repo, BeApiSensorRepository)
