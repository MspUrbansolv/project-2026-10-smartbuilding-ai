"""Repository protocol, Phase 2 BE REST API adapter, and Phase 1 CSV mock repository."""

from __future__ import annotations

import csv
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Protocol

import httpx

from backend.app.exceptions import TelemetryUpstreamError
from backend.app.schemas.analytics import MonitoringPoint
from model.app.types import ALL_PARAMETERS, SensorParameter, SensorReading

MockScenario = Literal["healthy", "disconnected", "sparse"]

BE_METRICS_QUERY = "ph,tds_est,turbidity"

BE_METRIC_TO_PARAMETER: dict[str, SensorParameter] = {
    "ph": "ph",
    "tds_est": "tds",
    "turbidity": "turbidity",
}

POINT_DEVICE_MAP: dict[MonitoringPoint, dict[SensorParameter, str]] = {
    "titik-1": {"ph": "PH-01", "tds": "EC-01", "turbidity": "TB-01"},
    "titik-2": {"ph": "PH-02", "tds": "EC-02", "turbidity": "TB-02"},
    "titik-3": {"ph": "PH-03", "tds": "EC-03", "turbidity": "TB-03"},
    "inlet": {"ph": "PH-IN", "tds": "EC-IN", "turbidity": "TB-IN"},
    "outlet": {"ph": "PH-OUT", "tds": "EC-OUT", "turbidity": "TB-OUT"},
}


def _format_utc_iso(dt: datetime) -> str:
    """Format a datetime as ISO-8601 UTC with millisecond precision ending with 'Z'.

    BE rejects timestamps with more than 3 fractional digits, so microseconds
    are truncated (not rounded) to milliseconds.
    """
    truncated = dt.astimezone(UTC).replace(microsecond=(dt.microsecond // 1000) * 1000)
    return truncated.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _parse_utc_timestamp(raw_ts: object) -> datetime | None:
    """Parse an ISO-8601 timestamp string into a timezone-aware UTC datetime."""
    if not isinstance(raw_ts, str) or not raw_ts:
        return None
    normalized = raw_ts.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _resolve_parameter(
    metric: object,
    device_id: object,
    device_to_param: Mapping[str, SensorParameter],
) -> SensorParameter | None:
    """Resolve internal SensorParameter from BE metric name or device ID."""
    if isinstance(metric, str) and metric in BE_METRIC_TO_PARAMETER:
        return BE_METRIC_TO_PARAMETER[metric]
    if isinstance(device_id, str) and device_id in device_to_param:
        return device_to_param[device_id]
    return None


def _append_bucket(
    result: dict[SensorParameter, list[SensorReading]],
    param: SensorParameter,
    bucket: Mapping[str, Any],
) -> None:
    """Append a single BE telemetry bucket to result, skipping avg: null buckets."""
    raw_avg = bucket.get("avg")
    if raw_avg is None or isinstance(raw_avg, bool) or not isinstance(raw_avg, int | float):
        return
    recorded_at = _parse_utc_timestamp(bucket.get("ts"))
    if recorded_at is None:
        return
    result[param].append(
        SensorReading(
            parameter=param,
            value=float(raw_avg),
            recorded_at=recorded_at,
        )
    )


class SensorReadingRepository(Protocol):
    """Protocol abstracting historical sensor queries for swappable Phase 1/Phase 2 backends.

    Usage: readings = repo.fetch_readings(start_time=start_dt, end_time=end_dt, point="titik-1")
    """

    def fetch_readings(
        self,
        start_time: datetime,
        end_time: datetime,
        point: MonitoringPoint,
    ) -> dict[SensorParameter, list[SensorReading]]:
        """Fetch historical pH, TDS, and turbidity readings within [start_time, end_time].

        Usage: readings = repo.fetch_readings(start_dt, end_dt, point="titik-1")
        """
        ...


class BeApiSensorRepository:
    """Phase 2 production repository pulling 1-minute telemetry history from BE REST API.

    Usage: repo = BeApiSensorRepository(base_url="https://be.example.com", api_key="...")
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout_seconds: float = 15.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.strip().rstrip("/")
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds
        self._client = client

    def _parse_payload(
        self,
        payload: object,
        device_to_param: Mapping[str, SensorParameter],
    ) -> dict[SensorParameter, list[SensorReading]]:
        """Map BE batch history envelope into sorted SensorReading lists per parameter.

        BE contract: {"statusCode": 200, "data": {"series": [{"deviceId", "metric",
        "points": [{"ts", "avg", ...}]}]}}. Only `avg` per bucket is used; `avg: null`
        buckets are skipped so downstream validation fails honestly on gaps.
        Series outside the requested point's devices are ignored.
        """
        result: dict[SensorParameter, list[SensorReading]] = {
            param: [] for param in ALL_PARAMETERS
        }

        if not isinstance(payload, dict):
            return result
        data = payload.get("data")
        if not isinstance(data, dict):
            return result
        raw_series = data.get("series")
        if not isinstance(raw_series, list):
            return result

        for entry in raw_series:
            if not isinstance(entry, dict):
                continue
            device_id = entry.get("deviceId")
            if not isinstance(device_id, str) or device_id not in device_to_param:
                continue
            param = _resolve_parameter(entry.get("metric"), device_id, device_to_param)
            if param is None:
                continue
            raw_points = entry.get("points")
            if not isinstance(raw_points, list):
                continue
            for bucket in raw_points:
                if isinstance(bucket, dict):
                    _append_bucket(result, param, bucket)

        for param in ALL_PARAMETERS:
            result[param].sort(key=lambda reading: reading.recorded_at)

        return result

    def fetch_readings(
        self,
        start_time: datetime,
        end_time: datetime,
        point: MonitoringPoint,
    ) -> dict[SensorParameter, list[SensorReading]]:
        """Pull 1-minute historical telemetry for the requested monitoring point from BE API.

        Usage: data = repo.fetch_readings(start_dt, end_dt, point="titik-1")
        """
        if not self._base_url:
            raise TelemetryUpstreamError(
                "BE_API_URL is not configured.",
                details={"reason": "missing_be_api_url"},
            )

        devices = POINT_DEVICE_MAP[point]
        device_to_param: dict[str, SensorParameter] = {
            device_id: param for param, device_id in devices.items()
        }
        url = f"{self._base_url}/api/v1/telemetry/history"
        params = {
            "deviceIds": f"{devices['ph']},{devices['tds']},{devices['turbidity']}",
            "metrics": BE_METRICS_QUERY,
            "from": _format_utc_iso(start_time),
            "to": _format_utc_iso(end_time),
            "interval": "1m",
        }
        headers = {"X-API-Key": self._api_key}

        try:
            if self._client is not None:
                response = self._client.get(url, params=params, headers=headers)
            else:
                with httpx.Client(timeout=self._timeout_seconds) as client:
                    response = client.get(url, params=params, headers=headers)
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise TelemetryUpstreamError(
                "BE telemetry API request timed out.",
                details={"reason": "timeout"},
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise TelemetryUpstreamError(
                f"BE telemetry API returned HTTP {exc.response.status_code}.",
                details={"status_code": exc.response.status_code},
            ) from exc
        except httpx.HTTPError as exc:
            raise TelemetryUpstreamError(
                "Unable to connect to BE telemetry API.",
                details={"reason": "network_error"},
            ) from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise TelemetryUpstreamError(
                "BE telemetry API returned malformed JSON.",
                details={"reason": "invalid_json"},
            ) from exc

        return self._parse_payload(payload, device_to_param)


class CsvMockSensorRepository:
    """Phase 1 / test-only mock repository loading 1-minute sensor rows from a CSV file.

    Usage: repo = CsvMockSensorRepository(Path("data/mock_sensor_readings.csv"), scenario="healthy")
    """

    def __init__(
        self,
        csv_path: str | Path,
        scenario: MockScenario = "healthy",
    ) -> None:
        self._csv_path = Path(csv_path)
        self._scenario: MockScenario = scenario
        self._rows: list[tuple[int, dict[SensorParameter, float]]] | None = None

    def _load_rows(self) -> list[tuple[int, dict[SensorParameter, float]]]:
        """Lazily load and cache (offset_minutes, values) rows from the configured CSV file."""
        if self._rows is not None:
            return self._rows

        if not self._csv_path.exists():
            return []

        loaded: list[tuple[int, dict[SensorParameter, float]]] = []
        with self._csv_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                offset = int(row["offset_minutes"])
                values: dict[SensorParameter, float] = {
                    "ph": float(row["ph"]),
                    "tds": float(row["tds"]),
                    "turbidity": float(row["turbidity"]),
                }
                loaded.append((offset, values))

        # Keep rows sorted from oldest (largest offset) to newest (offset 0).
        loaded.sort(key=lambda item: item[0], reverse=True)
        self._rows = loaded
        return self._rows

    def fetch_readings(
        self,
        start_time: datetime,
        end_time: datetime,
        point: MonitoringPoint = "titik-1",
    ) -> dict[SensorParameter, list[SensorReading]]:
        """Return mock sensor readings anchored to end_time within [start_time, end_time].

        Usage: data = repo.fetch_readings(ref_time - timedelta(minutes=180), ref_time, "titik-1")
        """
        _ = point
        start_utc = start_time.astimezone(UTC)
        end_utc = end_time.astimezone(UTC)
        lookback_minutes = max(0, int((end_utc - start_utc).total_seconds() // 60))

        rows = self._load_rows()
        result: dict[SensorParameter, list[SensorReading]] = {
            param: [] for param in ALL_PARAMETERS
        }

        if not rows:
            return result

        # Determine midpoint dropout window when simulating a mid-series sensor disconnect.
        mid_offset = lookback_minutes // 2
        drop_start = max(1, mid_offset - 2)
        drop_end = mid_offset + 2

        for offset, values in rows:
            recorded_at = end_utc - timedelta(minutes=offset)
            if recorded_at < start_utc or recorded_at > end_utc:
                continue

            if self._scenario == "sparse" and offset > 2:
                continue

            if self._scenario == "disconnected" and drop_start <= offset <= drop_end:
                continue

            for param in ALL_PARAMETERS:
                result[param].append(
                    SensorReading(
                        parameter=param,
                        value=values[param],
                        recorded_at=recorded_at,
                    )
                )

        return result
