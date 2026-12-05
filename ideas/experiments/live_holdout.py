"""Live holdout: forecast tomorrow's day-ahead prices before the auction, score them after.

Run from the project root:
    uv run python ideas/experiments/live_holdout.py issue   # before 12:00 Paris time
    uv run python ideas/experiments/live_holdout.py score   # after the results (~12:45)

`issue` uses only prices already published, forecasts the next 48 hours with Timestral
(p10, p50, p90) and a "same as the last day" baseline, and writes them with the time of
issue and the model to artifacts/holdout/. `score` compares every forecast hour that has
since been published. Data: Energy-Charts price API (Bundesnetzagentur | SMARD.de,
CC BY 4.0).
"""

from __future__ import annotations

import hashlib
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from aot.forecasting import TimestralModel, seasonal_naive  # noqa: E402

URL = "https://api.energy-charts.info/price"
ZONES = ["FR", "DE-LU", "ES", "IT-North", "NL", "BE", "NO2", "FI"]
OUT = ROOT / "artifacts" / "holdout"
HORIZON = 48


def hourly(zone: str, start: str, end: str) -> pd.Series:
    for wait in (0, 10, 30, 60):  # the free API rate-limits bursts of requests
        time.sleep(wait)
        response = httpx.get(URL, params={"bzn": zone, "start": start, "end": end}, timeout=120)
        if response.status_code != 429:
            break
    response.raise_for_status()
    raw = response.json()
    index = pd.to_datetime(raw["unix_seconds"], unit="s", utc=True)
    prices = pd.Series(raw["price"], index=index, dtype=float).dropna()
    return prices.resample("1h").mean().dropna()


def issue() -> None:
    now = pd.Timestamp.now(tz="UTC")
    start = (now - pd.Timedelta(days=35)).strftime("%Y-%m-%d")
    end = (now + pd.Timedelta(days=3)).strftime("%Y-%m-%d")
    model = TimestralModel()
    rows = []
    for zone in ZONES:
        try:
            history = hourly(zone, start, end)
        except httpx.HTTPError as error:
            print(f"{zone:9s} skipped: {error}")
            continue
        time.sleep(3)
        forecast = model.forecast(history, HORIZON)
        naive = seasonal_naive(history, HORIZON)
        frame = pd.DataFrame(
            {
                "zone": zone,
                "issued_at_utc": now.isoformat(),
                "model": model.model_id,
                "last_published_utc": history.index[-1].isoformat(),
                "ts_utc": forecast.index,
                "p10": forecast.q(0.1).to_numpy(),
                "p50": forecast.median.to_numpy(),
                "p90": forecast.q(0.9).to_numpy(),
                "naive": naive.median.to_numpy(),
            }
        )
        rows.append(frame)
        print(f"{zone:9s} last published {history.index[-1]} next {forecast.index[0]} +{HORIZON}h")
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"forecast_issued_{now.strftime('%Y%m%dT%H%MZ')}.csv"
    pd.concat(rows).to_csv(path, index=False)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    print(f"\nWrote {path.relative_to(ROOT)}\nsha256 {digest}")


def score() -> None:
    files = sorted(OUT.glob("forecast_issued_*.csv"))
    if not files:
        raise SystemExit("No issued forecast found; run `issue` first.")
    issued = pd.read_csv(files[-1], parse_dates=["ts_utc"])
    first, last = issued["ts_utc"].min(), issued["ts_utc"].max()
    print(f"Scoring {files[-1].name}, issued {issued['issued_at_utc'].iloc[0]}")
    results = []
    for zone, group in issued.groupby("zone", sort=False):
        actual = hourly(
            zone, first.strftime("%Y-%m-%d"), (last + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        )
        merged = group.set_index("ts_utc").join(actual.rename("actual"), how="inner")
        if merged.empty:
            print(f"{zone:9s} no published prices yet")
            continue
        y = merged["actual"].to_numpy()
        results.append(
            {
                "zone": zone,
                "hours": len(merged),
                "timestral_mae": float(np.mean(np.abs(y - merged["p50"]))),
                "naive_mae": float(np.mean(np.abs(y - merged["naive"]))),
                "p10_p90_coverage": float(np.mean((y >= merged["p10"]) & (y <= merged["p90"]))),
            }
        )
    if results:
        table = pd.DataFrame(results).round(2)
        print(table.to_string(index=False))
        print(
            f"\nAll zones: Timestral MAE {table['timestral_mae'].mean():.1f} EUR/MWh, "
            f"baseline MAE {table['naive_mae'].mean():.1f}, "
            f"p10-p90 coverage {table['p10_p90_coverage'].mean():.0%} (nominal 80%)"
        )
    print(f"Scored at {datetime.now(UTC).isoformat(timespec='minutes')}")


if __name__ == "__main__":
    {"issue": issue, "score": score}[sys.argv[1] if len(sys.argv) > 1 else "issue"]()
