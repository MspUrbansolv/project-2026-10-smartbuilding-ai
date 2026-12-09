# How to Run This Repository

*(Commands are also tracked in `.harness/manifest.json` under `commands`.)*

## 1. Development Server
```bash
source .venv/bin/activate
uvicorn backend.app.main:app --reload
```

Interactive OpenAPI docs are available at `http://localhost:8000/docs`.

### Example API Calls
```bash
# Health check
curl http://localhost:8000/api/v1/health

# Damped Holt's forecast (60 minutes ahead using 180-minute lookback)
curl -X POST http://localhost:8000/api/v1/forecast \
  -H "Content-Type: application/json" \
  -d '{"horizon_minutes": 60}'

# Forecast + 3-paragraph Google AI Studio Gemini insights (requires GEMINI_API_KEY in .env)
curl -X POST http://localhost:8000/api/v1/insights \
  -H "Content-Type: application/json" \
  -d '{"horizon_minutes": 60}'
```

## 2. Tests, Linting & Typechecking
```bash
# Run test suite
.venv/bin/pytest -v

# Run linter
.venv/bin/ruff check model backend tests

# Run strict typechecker
.venv/bin/mypy model/app backend/app
```

## 3. Refresh Knowledge Graph & Maps (Optional)
```text
/sync-graph
```
