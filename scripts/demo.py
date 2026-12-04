"""A local Timestral backtest on synthetic hourly demand, with an unseen final horizon."""

import argparse
import json
import os

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import torch
from rich import print
from timestral import TimestralForecaster

from scripts.clients import ROOT, load_config


def make_series() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    t = np.arange(24 * 16)
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-11-01", periods=len(t), freq="h", tz="UTC"),
            "value": 100 + 20 * np.sin(2 * np.pi * t / 24) + 0.03 * t + rng.normal(0, 3, len(t)),
        }
    )


def backtest(frame: pd.DataFrame, forecaster, horizon: int = 48) -> tuple[pd.DataFrame, dict]:
    """Only the historical prefix reaches the forecaster; score after prediction."""
    if horizon <= 0 or len(frame) - horizon < 24:
        raise ValueError("Need a positive horizon and at least 24 historical observations")
    values = frame["value"].to_numpy(dtype=np.float32)
    if not np.isfinite(values).all():
        raise ValueError("This starter example expects finite observations")
    context, actual = values[:-horizon].copy(), values[-horizon:].copy()
    forecast = forecaster.forecast(context, prediction_length=horizon)
    median = np.asarray(forecast.median).reshape(-1)
    low = np.asarray(forecast.quantile(0.1)).reshape(-1)
    high = np.asarray(forecast.quantile(0.9)).reshape(-1)
    if any(len(prediction) != horizon for prediction in (median, low, high)):
        raise ValueError("Unexpected forecast horizon")
    if not all(np.isfinite(prediction).all() for prediction in (median, low, high)):
        raise ValueError("Forecast contains non-finite values")
    # Repeat the last observed day, including for horizons longer than one day.
    baseline = np.tile(context[-24:], int(np.ceil(horizon / 24)))[:horizon]
    result = pd.DataFrame(
        {
            "timestamp": frame["timestamp"].iloc[-horizon:].to_numpy(),
            "actual": actual,
            "timestral_median": median,
            "p10": low,
            "p90": high,
            "seasonal_naive": baseline,
        }
    )
    metrics = {
        "context_length": len(context),
        "horizon": horizon,
        "timestral_mae": float(np.mean(np.abs(actual - median))),
        "seasonal_naive_mae": float(np.mean(np.abs(actual - baseline))),
        "p10_p90_coverage": float(np.mean((actual >= low) & (actual <= high))),
        "holdout_start": str(frame["timestamp"].iloc[-horizon]),
        "holdout_end": str(frame["timestamp"].iloc[-1]),
    }
    return result, metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download-model", action="store_true", help="Allow downloading model weights if needed"
    )
    args = parser.parse_args()
    load_config()
    torch.set_num_threads(min(4, os.cpu_count() or 1))
    model_id = os.getenv("TIMESTRAL_MODEL", "mistralai/Timestral-5M")
    try:
        forecaster = TimestralForecaster.from_pretrained(
            model_id, device="cpu", local_files_only=not args.download_model
        )
    except OSError as exc:
        raise SystemExit(
            "Could not load Timestral. For the first run, use --download-model while online."
        ) from exc
    frame = make_series()
    result, metrics = backtest(frame, forecaster)
    metrics["model"] = model_id
    metrics["data"] = "synthetic hourly demand, seed 42; final 48 hours held out"
    output = ROOT / "artifacts"
    output.mkdir(exist_ok=True)
    frame.to_csv(output / "synthetic-demand.csv", index=False)
    result.to_csv(output / "backtest.csv", index=False)
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    figure = go.Figure()
    figure.add_scatter(x=frame.timestamp, y=frame.value, name="Observed demand")
    figure.add_scatter(x=result.timestamp, y=result.p10, name="p10", line={"width": 0})
    figure.add_scatter(
        x=result.timestamp, y=result.p90, name="p10–p90", fill="tonexty", line={"width": 0}
    )
    figure.add_scatter(x=result.timestamp, y=result.timestral_median, name="Timestral median")
    figure.add_scatter(x=result.timestamp, y=result.seasonal_naive, name="Seasonal naive")
    figure.add_vline(x=frame.timestamp.iloc[-48].timestamp() * 1000, line_dash="dash")
    figure.update_layout(title="Preparation backtest · final 48 hours held out", xaxis_title="UTC")
    figure.write_html(output / "backtest.html", include_plotlyjs=True, auto_open=False)
    print(metrics)
    print(f"Results and standalone chart: {output}")
    print("Local forecasting check complete. Cloud services and the agent are not exercised here.")


if __name__ == "__main__":
    main()
