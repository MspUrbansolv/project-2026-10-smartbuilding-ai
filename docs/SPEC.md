# smart-building — Water Quality Forecasting & Insight API Design Plan

> **Source Reference:** `docs/Dokumen Ceklist Kontrak dan Realisasi Smart Building.xlsx` — `Modul Analitik` (No. 24: *Prediksi degradasi kualitas air*) in **SW Clean Water** and **SW Water Sanitation**.

---

## 1. Product Goal & Scope (for `reviewer-ceo` & `business-analyst`)

- **Problem:** Building operators for Clean Water (WTP) and Water Sanitation (WWTP) currently only see real-time sensor readings and cannot anticipate short-term water quality degradation (`pH`, `TDS`, `turbidity`) or get quick natural-language summaries before threshold breaches occur.
- **Target Users:** `smartbuilding-be` / BMS BISMA backend services and facility operators consuming forecast and insight outputs via REST API.
- **v1 Must-Haves (In Scope):**
  - Strict scope: water quality forecasting & insights for **SW Clean Water** and **SW Water Sanitation** via a **single unified API** (no `domain`, `zone_id`, or `reference_time` request parameters).
  - FastAPI forecasting service predicting **`pH`**, **`TDS`** (ppm / mg/L), and **`turbidity`** (NTU) using **Damped Holt's Linear Trend** (`statsmodels.tsa.holtwinters.Holt(..., damped_trend=True)`).
  - User-specified forecast horizon in **minutes**: minimum **5 minutes**, maximum **360 minutes (6 hours)** (`horizon_minutes` is the only request parameter).
  - Server-computed `reference_time`: automatically taken from the UTC time when the API is called, **ceiled to the nearest integer minute** (e.g., `16:20:35Z` → `16:21:00Z`; exact `16:20:00Z` stays `16:20:00Z`).
  - Dynamic lookback window feed: strict **3× the forecast horizon** across all valid horizons (`lookback_minutes = 3 * horizon_minutes`, e.g., 5 min → 15 min, 300 min → 900 min / 15h, 360 min → 1080 min / 18h).
  - Single target-time forecast output: returns the predicted value at `reference_time + horizon_minutes` for all three parameters (`ph`, `tds`, `turbidity`).
  - **Fetch-first, then validate** pipeline: query historical readings from the database first, then validate data sufficiency and sensor continuity (1-minute sampling, `> 90s` gap = disconnected). If any parameter is insufficient or disconnected mid-series, fail fast with HTTP `422` and exact error message `"Not enough data / disconnected"`.
  - **Google AI Studio Gemini API Insight Generation:** Compute a compact deterministic statistical + forecast summary per sensor (`pH`, `TDS`, `turbidity`) in `model/app`, then send only that summary (never raw time-series rows) to the Google AI Studio Gemini API (`google-genai`) to generate natural-language insights — **one paragraph per sensor (`pH`, `TDS`, `turbidity`), separated by a blank line (`\n\n`)**.
  - **Environment Configuration:** All API keys and runtime configuration loaded via `pydantic-settings` from a gitignored `.env` file (with a committed `.env.example` template documenting every key).
  - **Phase 1:** Full forecasting + Gemini insight engine & FastAPI API backed by a typed mock time-series repository reading from a dedicated mock data file (`data/mock_sensor_readings.csv`, configurable via `MOCK_DATA_PATH` in `.env`) and a swappable `InsightGenerator` protocol for deterministic offline tests.
  - **Phase 2:** Swap mock repository for the real dataset / database persistence layer without changing `model/app` or API contracts.
- **Explicit Non-Goals (Out of Scope for v1):**
  - Any UI / frontend dashboard (API-only service).
  - `SW Pencahayaan` and `SW Ventilasi` (neither contains `Modul Analitik` in the contract checklist).
  - Other `Modul Analitik` items for now: automated chemical dosing recommendations, threshold alerting engine, trend reporting, and standalone anomaly detection.
  - IoT edge firmware, MQTT broker management, and device/sensor CRUD.

---

## 2. Tech Stack, Platforms & Commands (for `.harness/manifest.json` & `.harness/infra/`)

- **Platforms:** `api` (no UI)
- **UI Adapters:** None (`[]`)
- **Model / Forecasting Core (`model/app`):** Python 3.11+, `statsmodels` (`Holt` with `damped_trend=True`), `numpy`, `pandas`, `pydantic` v2
- **Backend API (`backend/app`):** Python 3.11+, `fastapi`, `uvicorn`, `pydantic` v2, `pydantic-settings`, `google-genai` (Google AI Studio Gemini Developer API client), `sqlalchemy` (Phase 2 real DB adapter)
- **Domains:** `model/app`, `backend/app`, `tests`
- **Data Source:** All sensor readings are fetched directly from the database (no MQTT in this service). In Phase 1, a mock repository reads 1-minute sensor readings from a dedicated file (`data/mock_sensor_readings.csv`, covering at least 18 hours / 1,081 rows with columns `offset_minutes,ph,tds,turbidity`, anchored dynamically to the server's ceiled UTC `reference_time` so live calls always have fresh timestamps; configurable via `MOCK_DATA_PATH` and `MOCK_SCENARIO`).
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
2. **Fetch:** `backend/app` queries the repository for `[reference_time - lookback_minutes, reference_time]` across all three parameters (`ph`, `tds`, `turbidity`), ordered ascending by UTC timestamp.
3. **Validate in `model/app`:**
   - **Non-empty & Minimum Points:** Series must cover the full `lookback_minutes` window at 1-minute (`60s`) sampling (first point within `90s` of `reference_time - lookback_minutes`, last point within `90s` of `reference_time`, and `len(points) >= 4`).
   - **No Missing / Non-Finite Values:** Any `NaN`, `null`, or out-of-physical-range value inside the window fails validation.
   - **Continuity (No Mid-Sensor Disconnect):** For every consecutive pair `(t_i, t_{i+1})`, `(t_{i+1} - t_i) <= 90` seconds.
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
| `POST` | `/api/v1/forecast` | `create_forecast` | None in Phase 1 (API Key / Bearer in Phase 2) | `ForecastRequest` | `200 OK` → `ForecastResponse` / `422` → `ErrorResponse` |
| `POST` | `/api/v1/insights` | `create_insights` | None in Phase 1 (API Key / Bearer in Phase 2) | `ForecastRequest` | `200 OK` → `InsightResponse` / `422` or `503` → `ErrorResponse` |

### 4.3 Environment Variables (`.env` / `.env.example`)
All runtime keys are stored in `.env` (gitignored) and documented in `.env.example`:
- `GEMINI_API_KEY` — Google AI Studio Gemini API key (required for `/api/v1/insights`)
- `GEMINI_MODEL` — Gemini model name (default: `gemini-3.5-flash-lite`)
- `GEMINI_TIMEOUT_SECONDS` — HTTP timeout for Gemini calls (default: `15`)
- `GEMINI_LANGUAGE` — Output language for natural-language insights (`id` or `en`, default: `id`)
- `MOCK_DATA_PATH` — Path to the Phase 1 dedicated mock data file (default: `data/mock_sensor_readings.csv`)
- `MOCK_SCENARIO` — Phase 1 mock dataset mode (`healthy` | `disconnected` | `sparse`, default: `healthy`)
- `APP_ENV` — Runtime environment (`development` | `production`, default: `development`)
- `LOG_LEVEL` — Logging level (default: `INFO`)

---

## 5. Security, Auth & Edge Cases (for `reviewer-qa`)

- **Auth Model:** No authentication in Phase 1 (deferred completely to Phase 2, where service-to-service `X-API-Key` / Bearer JWT will be enforced for `smartbuilding-be` / BMS BISMA).
- **Validation & Limits:**
  - `horizon_minutes` strictly validated by Pydantic (`5 <= horizon_minutes <= 360`); out-of-range values return `422` standard error envelope.
  - All timestamps normalized to timezone-aware UTC; `reference_time` is ceiled to the nearest integer minute on the server.
  - Duplicate timestamps within the fetched window are deduplicated deterministically (keep last) after raw gap continuity checks.
  - Constant/flatline valid series (e.g., `pH = 7.0` across all points) must not crash `statsmodels` Holt optimization; catch convergence warnings and handle gracefully.
  - Partial multi-parameter failure: if any parameter (`ph`, `tds`, `turbidity`) fails continuity/sufficiency validation, fail fast with `"Not enough data / disconnected"` and report the failing parameter(s) in `details`.
  - **Gemini API & Secret Safety:** `.env` MUST be listed in `.gitignore` and never committed. Never log or return `GEMINI_API_KEY` in responses or error details. If `GEMINI_API_KEY` is missing or the Gemini API times out / errors (429/5xx), return HTTP `503` with `"code": "LLM_INSIGHT_UNAVAILABLE"` and a safe message.
  - **Offline Deterministic Tests:** `backend/app` depends on an `InsightGenerator` protocol so `pytest` tests mock the Gemini client without making live network calls.

---

## 6. Architecture Boundaries & Hard Rules (for `.harness/infra/*.md`)

- **Strict Domain Separation:** `model/app` MUST NOT import from `backend/app`, FastAPI, SQLAlchemy, or `google-genai`. It accepts typed domain objects/DataFrames and returns typed forecast & summary results.
- **Repository & LLM Abstraction:** `backend/app` accesses historical readings strictly through a `SensorReadingRepository` protocol and LLM insights through an `InsightGenerator` protocol so Phase 1 (mock DB + real/mock Gemini) and Phase 2 (real DB + real Gemini) are cleanly swappable.
- **No Hand-Rolled Math/Time:** Use `statsmodels` for Damped Holt's, `pandas`/`numpy` for time-series indexing, and `datetime` (UTC) for time math.
- **Documentation Contract:** Every exported function, class, schema, and endpoint includes a concise Python docstring with a 1-sentence description and `Usage:` example.

---

## 7. Phased Build Milestones (2-Phase MVP Lifecycle)

- [ ] **Phase 1 — Forecasting Engine + Gemini Insights + FastAPI API with Mock Data**
  - Implement `model/app` lookback calculator, UTC minute-ceil helper, sufficiency/continuity validator (`"Not enough data / disconnected"`), Damped Holt's forecaster (`pH`, `TDS`, `turbidity`), and compact statistical summary builder.
  - Implement `backend/app` FastAPI app, `pydantic-settings` `.env` configuration (+ `.env.example` & `.gitignore` entry for `.env`), dedicated mock data file (`data/mock_sensor_readings.csv`), `SensorReadingRepository` interface + file-backed mock repository, `InsightGenerator` protocol + `google-genai` Gemini client (3 natural-language paragraphs separated by `\n\n`), `/api/v1/forecast`, `/api/v1/insights`, `/api/v1/health`, and standard error envelope handlers.
  - Write unit and API integration tests (`pytest` with mocked Gemini client), ensure `ruff` and `mypy` pass, and pass `/review-board full`.
- [ ] **Phase 2 — Real Dataset / Database Integration**
  - Implement the production `SensorReadingRepository` adapter backed by the team's real dataset / database (SQLAlchemy / PostgreSQL / TimescaleDB).
  - Run accuracy & continuity verification against the real dataset, add integration tests, and pass `/review-board full`.
