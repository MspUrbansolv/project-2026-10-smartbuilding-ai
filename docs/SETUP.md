# Preparing the Repository Before Running

## 1. Prerequisites
- **Python:** Python 3.11+
- **Google AI Studio API Key:** Required for `POST /api/v1/insights` (generate at [aistudio.google.com](https://aistudio.google.com)).

## 2. Environment Variables
1. Copy `.env.example` to `.env` (`.env` is gitignored — never commit real secrets).
2. Set `GEMINI_API_KEY` in `.env` (and optionally tune `GEMINI_MODEL`, `GEMINI_LANGUAGE`, `MOCK_DATA_PATH`, or `MOCK_SCENARIO`).

```bash
cp .env.example .env
```

## 3. Install Dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## 4. Phase 1 Mock Dataset
- Phase 1 reads 1-minute sensor rows (`offset_minutes,ph,tds,turbidity`) from `data/mock_sensor_readings.csv` (1,081 rows covering the 18-hour maximum lookback).
- Override the path or test mode in `.env` via `MOCK_DATA_PATH` and `MOCK_SCENARIO` (`healthy`, `disconnected`, or `sparse`).
