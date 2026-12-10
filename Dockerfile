# syntax=docker/dockerfile:1
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install runtime dependencies (layer cached unless pyproject changes).
COPY pyproject.toml README.md ./
COPY backend ./backend
COPY model ./model
RUN pip install --no-cache-dir .

# Phase 1 mock dataset (read at runtime via MOCK_DATA_PATH).
COPY data ./data

# Run as non-root.
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
