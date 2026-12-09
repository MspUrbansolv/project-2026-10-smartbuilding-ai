"""Repository protocol and Phase 1 CSV-backed mock sensor data repository."""

from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, Protocol

from model.app.types import ALL_PARAMETERS, SensorParameter, SensorReading

MockScenario = Literal["healthy", "disconnected", "sparse"]


class SensorReadingRepository(Protocol):
    """Protocol abstracting historical sensor queries for swappable Phase 1/Phase 2 backends.

    Usage: readings = repo.fetch_readings(start_time=start_dt, end_time=end_dt)
    """

    def fetch_readings(
        self,
        start_time: datetime,
        end_time: datetime,
    ) -> dict[SensorParameter, list[SensorReading]]:
        """Fetch historical pH, TDS, and turbidity readings within [start_time, end_time].

        Usage: readings = repo.fetch_readings(start_dt, end_dt)
        """
        ...


class CsvMockSensorRepository:
    """Phase 1 mock repository loading 1-minute sensor rows from a dedicated CSV file.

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
    ) -> dict[SensorParameter, list[SensorReading]]:
        """Return mock sensor readings anchored to end_time within [start_time, end_time].

        Usage: data = repo.fetch_readings(ref_time - timedelta(minutes=180), ref_time)
        """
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

