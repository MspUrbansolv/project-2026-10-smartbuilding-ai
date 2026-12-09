"""Exported FastAPI routers for the Smart Building analytics backend."""

from backend.app.routes.analytics import create_forecast, create_insights, health_check, router

__all__ = [
    "create_forecast",
    "create_insights",
    "health_check",
    "router",
]

