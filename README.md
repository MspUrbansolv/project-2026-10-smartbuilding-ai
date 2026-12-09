# smart-building — Water Quality Forecasting & Insight API

FastAPI analytics service for Smart Building Clean Water (WTP) and Water Sanitation (WWTP) monitoring. Forecasts **pH**, **TDS**, and **turbidity** 5–360 minutes ahead using **Damped Holt's Linear Trend** (`statsmodels`) with a strict 3× lookback window, fetch-first continuity validation (`"Not enough data / disconnected"`), and **Google AI Studio Gemini API** natural-language insights per sensor.

## Metrics

- **Forecast Accuracy (MAE / RMSE — pH, TDS, Turbidity)**
  ![Forecast Accuracy](./docs/metrics/forecast-accuracy.png)
- **API Latency (p50 / p95 — `/api/v1/forecast` & `/api/v1/insights`)**
  ![API Latency](./docs/metrics/api-latency.png)
- **Data Continuity & Validation Reject Rate**
  ![Continuity Validation Rate](./docs/metrics/continuity-validation-rate.png)

## Documentation & Navigation

- Setup & environment preparation: [docs/SETUP.md](./docs/SETUP.md)
- Running servers, tests & checks: [docs/RUNNING.md](./docs/RUNNING.md)
- Design specification: [docs/SPEC.md](./docs/SPEC.md)
- Project structure map: [PROJECT_MAP.md](./PROJECT_MAP.md)

### Domain Maps

<!-- HARNESS:DOMAIN_MAPS:START -->
- **model** (`model/app`): [.harness/maps/model.md](./.harness/maps/model.md)
- **backend/repositories** (`backend/app/repositories`): [.harness/maps/backend-repositories.md](./.harness/maps/backend-repositories.md)
- **backend/root** (`backend/app`): [.harness/maps/backend-root.md](./.harness/maps/backend-root.md)
- **backend/routes** (`backend/app/routes`): [.harness/maps/backend-routes.md](./.harness/maps/backend-routes.md)
- **backend/schemas** (`backend/app/schemas`): [.harness/maps/backend-schemas.md](./.harness/maps/backend-schemas.md)
- **backend/services** (`backend/app/services`): [.harness/maps/backend-services.md](./.harness/maps/backend-services.md)
- **tests** (`tests`): [.harness/maps/tests.md](./.harness/maps/tests.md)
<!-- HARNESS:DOMAIN_MAPS:END -->
