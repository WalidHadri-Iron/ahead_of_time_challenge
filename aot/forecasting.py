"""Timestral forecasts with quantiles, a seasonal baseline and forecast metrics."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from aot import TIMEZONE

DEFAULT_MODEL = "mistralai/Timestral-209M"
CONTEXT_HOURS = 28 * 24


@dataclass
class ForecastResult:
    """Quantile forecast on an hourly UTC index. `quantiles` columns are probability levels."""

    quantiles: pd.DataFrame
    model: str
    issued_at: pd.Timestamp  # decision time: only data strictly before it was used
    context_hours: int = 0
    covariates: list[str] = field(default_factory=list)
    series: str = ""  # e.g. "price:FR" or "co2:FR"
    known_steps: int = 0  # leading steps that are published values, not forecasts

    @property
    def index(self) -> pd.DatetimeIndex:
        return self.quantiles.index

    @property
    def levels(self) -> list[float]:
        return [float(c) for c in self.quantiles.columns]

    def q(self, level: float) -> pd.Series:
        matches = [c for c in self.quantiles.columns if abs(float(c) - level) < 1e-9]
        if not matches:
            raise ValueError(f"Quantile {level} not in {self.levels}")
        return self.quantiles[matches[0]]

    @property
    def median(self) -> pd.Series:
        return self.q(0.5)

    def summary(self, levels: tuple[float, ...] = (0.1, 0.5, 0.9)) -> list[dict]:
        """Compact hourly rows in Paris time, for agent prompts and UI tables."""
        rows = []
        for ts in self.index:
            row = {"hour": ts.tz_convert(TIMEZONE).strftime("%a %d %b %H:00")}
            row.update({f"p{round(lv * 100)}": round(float(self.q(lv)[ts]), 1) for lv in levels})
            rows.append(row)
        return rows


def future_index(after: pd.Timestamp, horizon: int) -> pd.DatetimeIndex:
    return pd.date_range(after + pd.Timedelta(hours=1), periods=horizon, freq="1h")


def calendar_codes(index: pd.DatetimeIndex) -> np.ndarray:
    """(2, T) categorical codes: local hour of day and local day of week."""
    local = index.tz_convert(TIMEZONE)
    return np.stack([local.hour.to_numpy(), local.day_of_week.to_numpy()]).astype(np.float32)


class TimestralModel:
    """Lazy-loading Timestral wrapper. Loads cached weights unless downloads are allowed."""

    def __init__(
        self, model_id: str | None = None, local_files_only: bool = True, threads: int = 4
    ):
        self.model_id = model_id or os.getenv("FLEXWINDOW_MODEL", DEFAULT_MODEL)
        self.local_files_only = local_files_only
        self.threads = threads
        self.device = os.getenv("TIMESTRAL_DEVICE", "")  # "", "cuda" or "cpu"; "" = auto
        self._model = None

    def _load(self):
        if self._model is None:
            import torch
            from timestral import TimestralForecaster

            if not self.device:
                self.device = "cuda" if torch.cuda.is_available() else "cpu"
            torch.set_num_threads(min(self.threads, os.cpu_count() or 1))
            self._model = TimestralForecaster.from_pretrained(
                self.model_id, device=self.device, local_files_only=self.local_files_only
            )
        return self._model

    def forecast(
        self,
        history: pd.Series,
        horizon: int,
        context_hours: int = CONTEXT_HOURS,
        use_calendar: bool = True,
    ) -> ForecastResult:
        """Forecast `horizon` hours after the last index of `history` (hourly UTC, NaN allowed)."""
        if horizon < 1:
            raise ValueError("horizon must be positive")
        history = history.asfreq("1h").iloc[-context_hours:]
        if history.notna().sum() < 48:
            raise ValueError("Need at least 48 observed hours of history")
        values = history.to_numpy(np.float32).copy()
        index = future_index(history.index[-1], horizon)
        kwargs = {}
        covariates = []
        if use_calendar:
            codes = calendar_codes(history.index.append(index))
            kwargs["categorical_known_covariates"] = codes[None]
            values = values[None]
            covariates = ["local_hour", "local_day_of_week"]
        result = self._load().forecast(values, prediction_length=horizon, **kwargs)
        quantiles = result.quantiles
        if hasattr(quantiles, "detach"):  # torch tensor, possibly on the GPU
            quantiles = quantiles.detach().cpu().numpy()
        cube = np.asarray(quantiles)[0, 0]  # (H, Q)
        frame = pd.DataFrame(cube, index=index, columns=list(result.quantile_levels))
        return ForecastResult(
            quantiles=frame,
            model=self.model_id,
            issued_at=index[0],
            context_hours=len(history),
            covariates=covariates,
        )


def seasonal_naive(history: pd.Series, horizon: int, season: int = 24) -> ForecastResult:
    """Repeat the last observed season. A point forecast stored as the 0.5 quantile."""
    history = history.asfreq("1h")
    last = history.iloc[-season:].to_numpy(np.float32)
    if np.isnan(last).any():
        last = pd.Series(last).ffill().bfill().to_numpy(np.float32)
    values = np.tile(last, int(np.ceil(horizon / season)))[:horizon]
    index = future_index(history.index[-1], horizon)
    return ForecastResult(
        quantiles=pd.DataFrame({0.5: values}, index=index),
        model=f"seasonal_naive_{season}h",
        issued_at=index[0],
        context_hours=season,
    )


def mae(actual: np.ndarray, predicted: np.ndarray) -> float:
    return float(np.mean(np.abs(np.asarray(actual) - np.asarray(predicted))))


def weighted_quantile_loss(actual: np.ndarray, forecast: ForecastResult) -> float:
    """Mean over levels of 2·Σ pinball / Σ|actual| (lower is better; ≈ CRPS for many levels)."""
    actual = np.asarray(actual, dtype=np.float64)
    denominator = np.abs(actual).sum()
    losses = []
    for level in forecast.levels:
        predicted = forecast.q(level).to_numpy(np.float64)
        diff = actual - predicted
        losses.append(2 * np.sum(np.maximum(level * diff, (level - 1) * diff)) / denominator)
    return float(np.mean(losses))


def interval_coverage(actual: np.ndarray, forecast: ForecastResult, low=0.1, high=0.9) -> float:
    lo, hi = forecast.q(low).to_numpy(), forecast.q(high).to_numpy()
    actual = np.asarray(actual)
    return float(np.mean((actual >= lo) & (actual <= hi)))
