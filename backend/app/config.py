"""Environment-driven application configuration loaded from .env via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings loaded from environment variables and .env file.

    Usage: settings = get_settings()
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    gemini_api_key: SecretStr = Field(
        default=SecretStr(""),
        description="Google AI Studio Gemini Developer API key.",
    )
    gemini_model: str = Field(
        default="gemini-3.5-flash-lite",
        description="Gemini model identifier used for insight generation.",
    )
    gemini_timeout_seconds: float = Field(
        default=15.0,
        gt=0.0,
        description="HTTP timeout in seconds for Gemini API requests.",
    )
    gemini_language: Literal["en", "id"] = Field(
        default="id",
        description="Natural-language output locale for generated sensor insights.",
    )
    mock_data_path: str = Field(
        default="data/mock_sensor_readings.csv",
        description="Path to the Phase 1 dedicated mock sensor CSV file.",
    )
    mock_scenario: Literal["healthy", "disconnected", "sparse"] = Field(
        default="healthy",
        description="Mock sensor data scenario mode for Phase 1 testing.",
    )
    app_env: Literal["development", "production"] = Field(
        default="development",
        description="Runtime deployment environment.",
    )
    log_level: str = Field(
        default="INFO",
        description="Structured application log level.",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached Settings singleton loaded from environment and .env.

    Usage: settings = get_settings()
    """
    return Settings()

