"""Insight generator protocol and Google AI Studio Gemini API client implementation."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from datetime import datetime
from typing import Literal, Protocol

from google import genai
from google.genai import types

from backend.app.exceptions import InsightGenerationError
from backend.app.schemas.analytics import SensorInsights
from model.app.types import SensorInsightContext, SensorParameter

logger = logging.getLogger(__name__)


class InsightGenerator(Protocol):
    """Protocol for generating per-sensor natural-language insights from computed summaries.

    Usage: insights = generator.generate_insights(contexts, ref_time, target_time)
    """

    def generate_insights(
        self,
        contexts: Mapping[SensorParameter, SensorInsightContext],
        window_start: datetime,
        window_end: datetime,
    ) -> SensorInsights:
        """Produce one natural-language insight paragraph each for pH, TDS, and turbidity.

        Usage: sensor_insights = generator.generate_insights(contexts, start_dt, end_dt)
        """
        ...


def format_insight_paragraphs(sensor_insights: SensorInsights) -> str:
    """Join pH, TDS, and turbidity natural-language paragraphs with a blank line separator.

    Usage: text = format_insight_paragraphs(sensor_insights)
    """
    return "\n\n".join(
        [
            sensor_insights.ph.strip(),
            sensor_insights.tds.strip(),
            sensor_insights.turbidity.strip(),
        ]
    )


class GeminiInsightGenerator:
    """Google AI Studio Gemini API insight generator grounded strictly in computed stats.

    Usage: gen = GeminiInsightGenerator(api_key=settings.gemini_api_key.get_secret_value())
    """

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        timeout_seconds: float = 15.0,
        language: Literal["en", "id"] = "id",
    ) -> None:
        self._api_key = api_key.strip()
        self._model = model
        self._timeout_ms = int(timeout_seconds * 1000)
        self._language: Literal["en", "id"] = language

    def _build_prompt(
        self,
        contexts: Mapping[SensorParameter, SensorInsightContext],
        window_start: datetime,
        window_end: datetime,
    ) -> str:
        """Build a compact grounded prompt containing only deterministic historical summaries."""
        lang_instruction = (
            "Write each paragraph in natural, clear Bahasa Indonesia."
            if self._language == "id"
            else "Write each paragraph in natural, clear English."
        )
        payload = {
            "window_start_utc": window_start.isoformat(),
            "window_end_utc": window_end.isoformat(),
            "sensors": {
                param: contexts[param].model_dump(mode="json")
                for param in ("ph", "tds", "turbidity")
            },
        }
        return (
            "You are a smart building water quality analytics assistant.\n"
            f"{lang_instruction}\n"
            "Using ONLY the computed historical statistics in the JSON below, write one concise "
            "natural-language paragraph (2-4 sentences) for each sensor: ph, tds, and turbidity.\n"
            "Rules:\n"
            "- Do not invent measurements or timestamps outside the JSON.\n"
            "- Mention latest reading, min/max/mean, and observed trend during the period.\n"
            "- If data_status is 'partial', mention that insight is based on available data.\n"
            "- If data_status is 'no_data', state clearly that no readings were available.\n"
            "- Return plain prose per sensor with no bullet lists or markdown headings.\n\n"
            f"DATA:\n{json.dumps(payload, separators=(',', ':'))}"
        )

    def generate_insights(
        self,
        contexts: Mapping[SensorParameter, SensorInsightContext],
        window_start: datetime,
        window_end: datetime,
    ) -> SensorInsights:
        """Call Google AI Studio Gemini API with structured JSON output for all 3 sensors.

        Usage: sensor_insights = generator.generate_insights(contexts, start_dt, end_dt)
        """
        if not self._api_key:
            raise InsightGenerationError(
                "Gemini API key is not configured. Set GEMINI_API_KEY in .env.",
                details={"reason": "missing_api_key"},
            )

        prompt = self._build_prompt(contexts, window_start, window_end)
        response_schema = types.Schema(
            type=types.Type.OBJECT,
            properties={
                "ph": types.Schema(type=types.Type.STRING),
                "tds": types.Schema(type=types.Type.STRING),
                "turbidity": types.Schema(type=types.Type.STRING),
            },
            required=["ph", "tds", "turbidity"],
        )
        try:
            client = genai.Client(
                api_key=self._api_key,
                http_options=types.HttpOptions(
                    api_version="v1beta",
                    timeout=self._timeout_ms,
                ),
            )
            response = client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=response_schema,
                    temperature=0.3,
                ),
            )
            raw_text = response.text
            if not raw_text:
                raise InsightGenerationError(
                    "Gemini API returned an empty insight response.",
                    details={"reason": "empty_response"},
                )
            return SensorInsights.model_validate_json(raw_text)
        except InsightGenerationError:
            raise
        except Exception as exc:
            safe_detail = getattr(exc, "message", None) or type(exc).__name__
            logger.warning(
                "Gemini insight generation failed (%s): %s",
                type(exc).__name__,
                safe_detail,
            )
            raise InsightGenerationError(
                "Unable to generate LLM water quality insights from Gemini API.",
                details={"reason": type(exc).__name__},
            ) from exc

