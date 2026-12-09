"""Damped Holt's linear trend forecasting for pH, TDS, and turbidity time series."""

from __future__ import annotations

import math
import warnings
from collections.abc import Mapping

import numpy as np
import pandas as pd
from statsmodels.tools.sm_exceptions import ConvergenceWarning
from statsmodels.tsa.holtwinters import Holt

from model.app.types import (
    ALL_PARAMETERS,
    PARAMETER_BOUNDS,
    PARAMETER_UNITS,
    HoltModelParams,
    ParameterForecast,
    SensorParameter,
)


def clamp_value(parameter: SensorParameter, value: float) -> float:
    """Clamp a predicted sensor value to its valid physical bounds.

    Usage: safe_ph = clamp_value("ph", 14.3)  # returns 14.0
    """
    low, high = PARAMETER_BOUNDS[parameter]
    clamped = max(low, value)
    if high is not None:
        clamped = min(high, clamped)
    return clamped


def _safe_float(val: object, default: float) -> float:
    """Convert a statsmodels parameter scalar to a finite Python float."""
    try:
        parsed = float(val)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return parsed if math.isfinite(parsed) else default


def forecast_parameter(
    parameter: SensorParameter,
    series: pd.Series,
    horizon_minutes: int,
    lookback_minutes: int,
) -> ParameterForecast:
    """Fit Damped Holt's linear trend on a 1-minute series and predict at +horizon_minutes.

    Usage: pred = forecast_parameter("ph", aligned_ph, horizon_minutes=60, lookback_minutes=180)
    """
    values = series.to_numpy(dtype="float64")
    input_points = int(len(values))

    # Handle constant/flatline series gracefully without numerical optimizer instability.
    if np.allclose(values, values[0], rtol=0.0, atol=1e-9):
        const_val = clamp_value(parameter, float(values[-1]))
        return ParameterForecast(
            parameter=parameter,
            unit=PARAMETER_UNITS[parameter],
            predicted_value=round(const_val, 4),
            lookback_minutes=lookback_minutes,
            input_points=input_points,
            model_params=HoltModelParams(alpha=0.5, beta=0.0, phi=0.98),
        )

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=ConvergenceWarning)
        warnings.simplefilter("ignore", category=RuntimeWarning)
        model = Holt(values, damped_trend=True, initialization_method="estimated")
        fitted = model.fit(optimized=True)
        forecast_steps = fitted.forecast(horizon_minutes)

    raw_prediction = float(forecast_steps[-1])
    if not math.isfinite(raw_prediction):
        raw_prediction = float(values[-1])

    clamped_prediction = clamp_value(parameter, raw_prediction)

    params = fitted.params
    model_params = HoltModelParams(
        alpha=round(_safe_float(params.get("smoothing_level"), 0.5), 6),
        beta=round(_safe_float(params.get("smoothing_trend"), 0.1), 6),
        phi=round(_safe_float(params.get("damping_trend"), 0.98), 6),
    )

    return ParameterForecast(
        parameter=parameter,
        unit=PARAMETER_UNITS[parameter],
        predicted_value=round(clamped_prediction, 4),
        lookback_minutes=lookback_minutes,
        input_points=input_points,
        model_params=model_params,
    )


def forecast_all_parameters(
    aligned_series: Mapping[SensorParameter, pd.Series],
    horizon_minutes: int,
    lookback_minutes: int,
) -> dict[SensorParameter, ParameterForecast]:
    """Run Damped Holt's forecasting across pH, TDS, and turbidity for the target horizon.

    Usage: preds = forecast_all_parameters(aligned, horizon_minutes=60, lookback_minutes=180)
    """
    return {
        param: forecast_parameter(
            parameter=param,
            series=aligned_series[param],
            horizon_minutes=horizon_minutes,
            lookback_minutes=lookback_minutes,
        )
        for param in ALL_PARAMETERS
    }

