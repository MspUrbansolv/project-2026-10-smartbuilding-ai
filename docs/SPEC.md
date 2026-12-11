# smart-building — Water Quality Forecasting & Insight API Design Plan

> **Source Reference:** `docs/Dokumen Ceklist Kontrak dan Realisasi Smart Building.xlsx` — `Modul Analitik` (No. 24: *Prediksi degradasi kualitas air*) in **SW Clean Water** and **SW Water Sanitation**.

---

## 1. Product Goal & Scope (for `reviewer-ceo` & `business-analyst`)

- **Problem:** Building operators for Clean Water (WTP) and Water Sanitation (WWTP) currently only see real-time sensor readings and cannot anticipate short-term water quality degradation (`pH`, `TDS`, `turbidity`) or get quick natural-language summaries before threshold breaches occur.
- **Target Users:** `smartbuilding-be` / BMS BISMA backend services and facility operators consuming forecast and insight outputs via REST API.
- **v1 Must-Haves (In Scope):**
  - Strict scope: water quality forecasting & insights for **SW Clean Water** and **SW Water Sanitation** via a **single unified API** selecting one of the 5 monitoring points via `point` (`"titik-1" | "titik-2" | "titik-3" | "inlet" | "outlet"`) in Phase 2 (no `domain`, `zone_id`, or `reference_time` request parameters).
  - FastAPI forecasting service predicting **`pH`**, **`TDS`** (ppm / mg/L), and **`turbidity`** (NTU) using **Damped Holt's Linear Trend** (`statsmodels.tsa.holtwinters.Holt(..., damped_trend=True)`).
  - User-specified forecast horizon in **minutes**: minimum **5 minutes**, maximum **360 minutes (6 hours)** (`horizon_minutes`, plus `point` in Phase 2).
  - Server-computed `reference_time`: automatically taken from the UTC time when the API is called, **ceiled to the nearest integer minute** (e.g., `16:20:35Z` → `16:21:00Z`; exact `16:20:00Z` stays `16:20:00Z`).
  - Dynamic lookback window feed: strict **3× the forecast horizon** across all valid horizons (`lookback_minutes = 3 * horizon_minutes`, e.g., 5 min → 15 min, 300 min → 900 min / 15h, 360 min → 1080 min / 18h).
  - Single target-time forecast output: returns the predicted value at `reference_time + horizon_minutes` for all three parameters (`ph`, `tds`, `turbidity`).
  - **Fetch-first, then validate** pipeline: pull historical readings from the repository first (Phase 1: mock CSV; Phase 2: BE REST API), then validate data sufficiency and sensor continuity (1-minute sampling, `> 90s` gap = disconnected). If any parameter is insufficient or disconnected mid-series, fail fast with HTTP `422` and exact error message `"Not enough data / disconnected"`.
  - **Google AI Studio Gemini API Insight Generation:** Compute a compact deterministic statistical + forecast summary per sensor (`pH`, `TDS`, `turbidity`) in `model/app`, then send only that summary (never raw time-series rows) to the Google AI Studio Gemini API (`google-genai`) to generate natural-language insights — **one paragraph per sensor (`pH`, `TDS`, `turbidity`), separated by a blank line (`\n\n`)**.
  - **Environment Configuration:** All API keys and runtime configuration loaded via `pydantic-settings` from a gitignored `.env` file (with a committed `.env.example` template documenting every key).
  - **Phase 1:** Full forecasting + Gemini insight engine & FastAPI API backed by a typed mock time-series repository reading from a dedicated mock data file (`data/mock_sensor_readings.csv`, configurable via `MOCK_DATA_PATH` in `.env`) and a swappable `InsightGenerator` protocol for deterministic offline tests.
  - **Phase 2:** Swap the default production repository to `BeApiSensorRepository`, which pulls 1-minute aggregated historical telemetry on demand from the BE REST API (`GET {BE_API_URL}/api/v1/telemetry/history` with `X-API-Key` auth) for the requested monitoring `point` (`titik-1`, `titik-2`, `titik-3`, `inlet`, `outlet`) without changing `model/app`.
- **Explicit Non-Goals (Out of Scope for v1):**
  - Any UI / frontend dashboard (API-only service).
  - `SW Pencahayaan` and `SW Ventilasi` (neither contains `Modul Analitik` in the contract checklist).
  - Other `Modul Analitik` items for now: automated chemical dosing recommendations, threshold alerting engine, trend reporting, and standalone anomaly detection.
  - **Water quality threshold / MS-TMS categorization (Kemenkes rules):** AI outputs numeric predictions only. Categorization lives exclusively in BE as the single source of truth and must not be duplicated in this repo.
  - Direct database access, IoT edge firmware, MQTT broker subscriptions/management, and device/sensor CRUD.

---

## 2. Tech Stack, Platforms & Commands (for `.harness/manifest.json` & `.harness/infra/`)

- **Platforms:** `api` (no UI)
- **UI Adapters:** None (`[]`)
- **Model / Forecasting Core (`model/app`):** Python 3.11+, `statsmodels` (`Holt` with `damped_trend=True`), `numpy`, `pandas`, `pydantic` v2
- **Backend API (`backend/app`):** Python 3.11+, `fastapi`, `uvicorn`, `pydantic` v2, `pydantic-settings`, `google-genai` (Google AI Studio Gemini Developer API client), `httpx` (Phase 2 BE REST API client)
- **Domains:** `model/app`, `backend/app`, `tests`
- **Data Source:** AI does **not** read the database directly and does **not** subscribe to MQTT.
  - **Phase 1 (kept for tests only in Phase 2):** `CsvMockSensorRepository` reads 1-minute sensor readings from `data/mock_sensor_readings.csv` (covering at least 18 hours / 1,081 rows with columns `offset_minutes,ph,tds,turbidity`, anchored dynamically to the server's ceiled UTC `reference_time`; configurable via `MOCK_DATA_PATH` and `MOCK_SCENARIO`).
  - **Phase 2 (Production):** `BeApiSensorRepository` pulls 1-minute historical telemetry on demand from the BE REST API (`GET {BE_API_URL}/api/v1/telemetry/history?...&interval=1m`) authenticated via `X-API-Key` whenever a forecast, insight, or recent-readings request arrives (AI pulls from BE; BE does not push to AI).
- **Environment & Packaging:** Managed via `pyproject.toml` + local `.venv` (`fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, `google-genai`, `statsmodels`, `numpy`, `pandas`, `pytest`, `httpx`, `ruff`, `mypy`). All secrets and runtime env keys are stored in `.env` (gitignored) and documented in `.env.example`.
- **Operational Commands:**
  - `test`: `pytest`
  - `lint`: `ruff check model backend`
  - `typecheck`: `mypy model/app backend/app`
  - `dev_server`: `uvicorn backend.app.main:app --reload`
  - `dev_url`: `http://localhost:8000`

---

## 3. Forecasting Engine & Insight Design (`model/app`)

*(Replaces UI/UX section — this repository has no UI.)*

### 3.1 Supported Parameters & Physical Bounds
| Parameter | Key | Unit | Physical Valid Range |
| :--- | :--- | :--- | :--- |
| pH | `ph` | pH | `0.0` – `14.0` |
| Total Dissolved Solids | `tds` | `mg/L` (ppm) | `>= 0.0` |
| Turbidity (Kekeruhan) | `turbidity` | `NTU` | `>= 0.0` |

### 3.2 Lookback Window Rule
Given `horizon_minutes` (`5 <= horizon_minutes <= 360`):
- Strict 3× rule across all values: `lookback_minutes = 3 * horizon_minutes` (e.g., 5 min → 15 min, 60 min → 180 min / 3h, 300 min → 900 min / 15h, 360 min → 1080 min / 18h).

### 3.3 Data Sufficiency & Continuity Validation (Fetch-First)
1. **Compute `reference_time`:** Take current server UTC timestamp when the API is called and ceil to the nearest integer minute (e.g., `16:20:35Z` → `16:21:00Z`; exact `16:20:00Z` stays `16:20:00Z`).
2. **Fetch:** `backend/app` queries `repository.fetch_readings(start_time, end_time, point)` for `[reference_time - lookback_minutes, reference_time]` across all three parameters (`ph`, `tds`, `turbidity`) at the requested monitoring `point`, ordered ascending by UTC timestamp.
   - In Phase 2, BE computes clean `avg` values per 1-minute bucket (already excluding `BAD` samples and applying calibration offsets on ingest). `BeApiSensorRepository` skips any bucket where `avg` is `null` without interpolating so `model/app`'s continuity validator fails fast honestly.
3. **Validate in `model/app`:**
   - **Non-empty & Minimum Points:** Series must cover the full `lookback_minutes` window at 1-minute (`60s`) sampling (first point within `90s` of `reference_time - lookback_minutes`, last point within `90s` of `reference_time`, and `len(points) >= 4`).
   - **No Missing / Non-Finite Values:** Any `NaN`, `null`, or out-of-physical-range value inside the window fails validation.
   - **Continuity (No Mid-Sensor Disconnect):** For every consecutive pair `(t_i, t_{i+1})`, `(t_{i+1} - t_i) <= 90` seconds. A sensor outage `> 90s` in the window returning `422` is by design — never work around it with interpolation.
4. **Failure Behavior (Fail-Fast):** If any of the 3 parameters fails step 3, raise `InsufficientOrDisconnectedDataError("Not enough data / disconnected")` with the failing parameter(s) in `details`, which FastAPI translates into HTTP `422 Unprocessable Entity`.

### 3.4 Damped Holt's Forecasting Algorithm
- Align validated 1-minute series (`sampling_interval_seconds = 60`).
- Compute `steps = horizon_minutes` (1 step per minute).
- Fit `statsmodels.tsa.holtwinters.Holt(series, damped_trend=True, initialization_method="estimated").fit(optimized=True)`.
- Forecast `steps` ahead (`model_fit.forecast(steps)`) and extract the final step (`target_timestamp = reference_time + timedelta(minutes=horizon_minutes)`).
- Post-process predicted value to respect physical bounds (`ph` clamped to `[0.0, 14.0]`; `tds` and `turbidity` clamped to `>= 0.0`).
- Return the single target prediction (`target_timestamp`, `predicted_value`) per parameter along with model metadata (`alpha`, `beta`, `phi`, `lookback_minutes`, `input_points`).

### 3.5 Deterministic Summary & Google AI Studio Gemini Insight Pipeline
To avoid LLM numerical hallucinations and excessive token cost, raw sensor rows are **never** sent to Gemini:
1. **Summarize in `model/app` (Pure Python, Zero Network):** For each validated sensor (`ph`, `tds`, `turbidity`), compute a compact `SensorInsightContext` containing: `unit`, `current_value`, `min`, `max`, `mean`, `std`, `trend_direction` (`"rising" | "falling" | "stable"`), `slope_per_hour`, and `predicted_value` (at `target_timestamp`).
2. **Generate Natural-Language Insights in `backend/app` (`google-genai`):**
   - Pass only the compact JSON summary (~250–400 tokens) to the Google AI Studio Gemini API (`genai.Client(api_key=settings.gemini_api_key)`) using structured JSON output (`{ "ph": "<paragraph>", "tds": "<paragraph>", "turbidity": "<paragraph>" }`) so every sensor is guaranteed its own dedicated paragraph grounded strictly in the computed numbers.
   - Assemble the combined `insight` text as three natural-language paragraphs separated by `\n\n` (`pH`, then `TDS`, then `turbidity`), and also return the structured per-sensor map `sensor_insights`.
   - Configurable output language via `GEMINI_LANGUAGE` (`en` or `id`).

---

## 4. Data Model & API Contracts (for `.harness/infra/contracts.md`)

### 4.1 Core Entities
- **`SensorReading`:**
  - `parameter`: `"ph" | "tds" | "turbidity"`
  - `value`: `float`
  - `recorded_at`: `datetime` (timezone-aware UTC)
- **`ForecastRequest`:**
  - `horizon_minutes`: `int` (`ge=5`, `le=360`)
  - `point`: `Literal["titik-1", "titik-2", "titik-3", "inlet", "outlet"]` (added in Phase 2)
- **`InsightRequest`:**
  - `mode`: `Literal["current_day", "hour_range"]` (default: `"current_day"`)
  - `start_hour`: `int | None` (`0..23`, required when `mode="hour_range"`)
  - `end_hour`: `int | None` (`1..24`, required when `mode="hour_range"`)
  - `point`: `Literal["titik-1", "titik-2", "titik-3", "inlet", "outlet"]` (added in Phase 2)
- **`ParameterForecast`:**
  - `parameter`: `"ph" | "tds" | "turbidity"`
  - `unit`: `str`
  - `predicted_value`: `float`
  - `lookback_minutes`: `int`
  - `input_points`: `int`
  - `model_params`: `{ "alpha": float, "beta": float, "phi": float }`
- **`ForecastResponse`:**
  - `horizon_minutes`: `int`
  - `reference_time`: `datetime` (UTC, server call time ceiled to nearest integer minute)
  - `target_timestamp`: `datetime` (UTC, `reference_time + horizon_minutes`)
  - `generated_at`: `datetime` (UTC)
  - `predictions`: `dict["ph" | "tds" | "turbidity", ParameterForecast]`
- **`InsightResponse`:**
  - `horizon_minutes`: `int`
  - `reference_time`: `datetime` (UTC, server call time ceiled to nearest integer minute)
  - `target_timestamp`: `datetime` (UTC)
  - `generated_at`: `datetime` (UTC)
  - `predictions`: `dict["ph" | "tds" | "turbidity", ParameterForecast]`
  - `sensor_insights`: `{ "ph": str, "tds": str, "turbidity": str }` (one natural-language paragraph per sensor)
  - `insight`: `str` (the three paragraphs joined by `"\n\n"`, in order: `pH`, `TDS`, `turbidity`)
- **`ErrorResponse` (Standard Error Envelope):**
  - `code`: `str` (e.g., `"INSUFFICIENT_OR_DISCONNECTED_DATA"`, `"VALIDATION_ERROR"`, `"LLM_INSIGHT_UNAVAILABLE"`)
  - `message`: `str` (exact string `"Not enough data / disconnected"` for data sufficiency/continuity failures)
  - `details`: `dict | None`

### 4.2 Endpoints (`/api/v1/...`)
| Method | Path | Function Name | Auth | Request DTO | Response DTO |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` | `health_check` | Public | — | `{ "status": "ok" }` |
| `GET` | `/api/v1/readings/recent` | `get_recent_readings` | None in Phase 1 (`X-API-Key` in Phase 2) | Query: `point` (Phase 2) | Recent readings payload |
| `POST` | `/api/v1/forecast` | `create_forecast` | None in Phase 1 (`X-API-Key` in Phase 2) | `ForecastRequest` | `200 OK` → `ForecastResponse` / `422` → `ErrorResponse` |
| `POST` | `/api/v1/insights` | `create_insights` | None in Phase 1 (`X-API-Key` in Phase 2) | `InsightRequest` | `200 OK` → `InsightResponse` / `422` or `503` → `ErrorResponse` |

### 4.3 Phase 2 BE REST API Integration Contract (`BeApiSensorRepository`)
- **Architecture:** AI pulls historical telemetry from BE on demand (no direct DB read, no MQTT subscription, no BE push).
- **HTTP Request (1 call per forecast/insight/recent request):**
  ```http
  GET {BE_API_URL}/api/v1/telemetry/history?deviceIds=<3_devices>&metrics=ph,tds_est,turbidity&from=<window_start>&to=<reference_time>&interval=1m
  X-API-Key:
  ```
  - Example (`titik-1`, 60-minute horizon → 180-minute lookback):
    ```http
    GET /api/v1/telemetry/history?deviceIds=PH-01,EC-01,TB-01&metrics=ph,tds_est,turbidity&from=<reference-180m>&to=<reference>&interval=1m
    X-API-Key:
    ```
- **Response → `SensorReading` Mapping:**
  - Use bucket `avg` as `value` and bucket `ts` as `recorded_at`.
  - Map BE metric `tds_est` → internal parameter `tds` (`ph` → `ph`, `turbidity` → `turbidity`).
  - Skip buckets where `avg` is `null` (do not interpolate; let `model/app` return `422` `"Not enough data / disconnected"` if gaps exceed `90s`).
  - BE already excludes `BAD` samples from `avg` and applies calibration offsets during ingest.
- **Monitoring Point → BE Device ID Mapping (Exact):**

| `point` | pH (`ph`) | TDS (`tds_est`) | Turbidity (`turbidity`) |
| :--- | :--- | :--- | :--- |
| `titik-1` | `PH-01` | `EC-01` | `TB-01` |
| `titik-2` | `PH-02` | `EC-02` | `TB-02` |
| `titik-3` | `PH-03` | `EC-03` | `TB-03` |
| `inlet` | `PH-IN` | `EC-IN` | `TB-IN` |
| `outlet` | `PH-OUT` | `EC-OUT` | `TB-OUT` |

### 4.4 Environment Variables (`.env` / `.env.example`)
All runtime keys are stored in `.env` (gitignored) and documented in `.env.example` (leave secret API keys blank in `.env.example`):
- `BE_API_URL` — Base URL of the BE REST API (Phase 2 production data source)
- `BE_API_KEY=` — Inter-service `X-API-Key` issued by BE (left blank in `.env.example`; required in Phase 2 production)
- `BE_TIMEOUT_SECONDS` — HTTP timeout in seconds for BE telemetry calls (default: `15`)
- `GEMINI_API_KEY=` — Google AI Studio Gemini API key (left blank in `.env.example`; required for `/api/v1/insights`)
- `GEMINI_MODEL` — Gemini model name (default: `gemini-3.5-flash-lite`)
- `GEMINI_TIMEOUT_SECONDS` — HTTP timeout for Gemini calls (default: `15`)
- `GEMINI_LANGUAGE` — Output language for natural-language insights (`id` or `en`, default: `id`)
- `MOCK_DATA_PATH` — Phase 1 / test-only mock CSV path (default: `data/mock_sensor_readings.csv`; not used in Phase 2 production path)
- `MOCK_SCENARIO` — Phase 1 / test-only mock dataset mode (`healthy` | `disconnected` | `sparse`, default: `healthy`; not used in Phase 2 production path)
- `APP_ENV` — Runtime environment (`development` | `production`, default: `development`)
- `LOG_LEVEL` — Logging level (default: `INFO`)

---

## 5. Security, Auth & Edge Cases (for `reviewer-qa`)

- **Auth Model:** No authentication in Phase 1. In Phase 2, inter-service authentication uses the `X-API-Key` header issued by BE (not user JWT).
- **Validation & Limits:**
  - `horizon_minutes` strictly validated by Pydantic (`5 <= horizon_minutes <= 360`) and `point` restricted to `Literal["titik-1", "titik-2", "titik-3", "inlet", "outlet"]`; invalid values return `422` standard error envelope.
  - All timestamps normalized to timezone-aware UTC; `reference_time` is ceiled to the nearest integer minute on the server.
  - Duplicate timestamps within the fetched window are deduplicated deterministically (keep last) after raw gap continuity checks.
  - Constant/flatline valid series (e.g., `pH = 7.0` across all points) must not crash `statsmodels` Holt optimization; catch convergence warnings and handle gracefully.
  - Partial multi-parameter failure: if any parameter (`ph`, `tds`, `turbidity`) fails continuity/sufficiency validation, fail fast with `"Not enough data / disconnected"` and report the failing parameter(s) in `details`.
  - **API Key & Secret Safety:** `.env` MUST be listed in `.gitignore` and never committed; leave `BE_API_KEY` and `GEMINI_API_KEY` blank in `.env.example`. Never log or return `BE_API_KEY` or `GEMINI_API_KEY` in responses or error details. If `GEMINI_API_KEY` is missing or the Gemini API times out / errors (429/5xx), return HTTP `503` with `"code": "LLM_INSIGHT_UNAVAILABLE"` and a safe message.
  - **Offline Deterministic Tests:** `backend/app` depends on `SensorReadingRepository` and `InsightGenerator` protocols so `pytest` tests mock both the BE HTTP API (no live calls in `pytest`) and the Gemini client, while existing CSV repository tests continue to pass.

---

## 6. Architecture Boundaries & Hard Rules (for `.harness/infra/*.md`)

- **Strict Domain Separation:** `model/app` MUST NOT import from `backend/app`, FastAPI, `httpx`, or `google-genai`. It accepts typed domain objects/DataFrames and returns typed forecast & summary results. `model/app` requires no changes in Phase 2.
- **Repository & LLM Abstraction:** `backend/app` accesses historical readings strictly through the `SensorReadingRepository` protocol (`fetch_readings(start_time, end_time, point)`) and LLM insights through the `InsightGenerator` protocol so Phase 1 (`CsvMockSensorRepository`, kept for tests) and Phase 2 (`BeApiSensorRepository` pulling from BE REST API) are cleanly swappable.
- **No Direct DB / MQTT Access:** AI pulls historical data strictly via BE REST API on request; never connect directly to the BE database or subscribe to MQTT.
- **No MS-TMS / Kemenkes Categorization in AI Repo:** AI returns numeric forecast values only. Water quality threshold categorization (Kemenkes rules) lives exclusively in BE as the single source of truth.
- **No Hand-Rolled Math/Time:** Use `statsmodels` for Damped Holt's, `pandas`/`numpy` for time-series indexing, and `datetime` (UTC) for time math.
- **Documentation Contract:** Every exported function, class, schema, and endpoint includes a concise Python docstring with a 1-sentence description and `Usage:` example.

---

## 7. Phased Build Milestones (2-Phase MVP Lifecycle)

- [ ] **Phase 1 — Forecasting Engine + Gemini Insights + FastAPI API with Mock Data**
  - Implement `model/app` lookback calculator, UTC minute-ceil helper, sufficiency/continuity validator (`"Not enough data / disconnected"`), Damped Holt's forecaster (`pH`, `TDS`, `turbidity`), and compact statistical summary builder.
  - Implement `backend/app` FastAPI app, `pydantic-settings` `.env` configuration (+ `.env.example` & `.gitignore` entry for `.env`), dedicated mock data file (`data/mock_sensor_readings.csv`), `SensorReadingRepository` interface + file-backed mock repository, `InsightGenerator` protocol + `google-genai` Gemini client (3 natural-language paragraphs separated by `\n\n`), `/api/v1/forecast`, `/api/v1/insights`, `/api/v1/health`, and standard error envelope handlers.
  - Write unit and API integration tests (`pytest` with mocked Gemini client), ensure `ruff` and `mypy` pass, and pass `/review-board full`.
- [ ] **Phase 2 — BE REST API Integration (5 Monitoring Points, Pull-Based, `X-API-Key`)**
  - Update `backend/app/schemas/analytics.py` and routes to require `point: Literal["titik-1", "titik-2", "titik-3", "inlet", "outlet"]` on `ForecastRequest`, `InsightRequest`, and as a query parameter on `GET /api/v1/readings/recent`.
  - Implement `BeApiSensorRepository` in `backend/app/repositories/sensor_repository.py` implementing `SensorReadingRepository` (`fetch_readings(start_time, end_time, point)`) with a single `GET {BE_API_URL}/api/v1/telemetry/history?deviceIds=...&metrics=ph,tds_est,turbidity&from=...&to=...&interval=1m` call authenticated via `X-API-Key`, mapping `avg` → `value` and `ts` → `recorded_at`, skipping `avg: null` buckets (no interpolation), and using the exact 5-point BE device mapping (`PH-*`, `EC-*`, `TB-*`). Keep `CsvMockSensorRepository` for tests only.
  - Update `backend/app/services/analytics_service.py` to pass `point` to `fetch_readings(start_time, end_time, point)` and `backend/app/dependencies.py` so `get_sensor_repository` returns `BeApiSensorRepository` from config instead of CSV.
  - Update `backend/app/config.py` and `.env.example` with `BE_API_URL`, `BE_API_KEY=` (left blank), and `BE_TIMEOUT_SECONDS=15`, removing `MOCK_*` dependencies from the production path.
  - Keep `model/app` unchanged and do **not** add MS-TMS / Kemenkes water quality thresholds or categories (single source of truth stays in BE).
  - Add mocked-HTTP tests for `BeApiSensorRepository` in `tests/` (no live HTTP calls in `pytest`), keep existing CSV tests passing, ensure `ruff` and `mypy` pass, and pass `/review-board full`.
