"""European day-ahead power prices and the GridFlex price path.

Prices come from the Energy-Charts API (Bundesnetzagentur | SMARD.de, CC BY 4.0), hourly
means of the 15-minute day-ahead results, in €/MWh. Day-ahead prices for tomorrow are
published around 13:00 Paris time, so at any decision time some future hours are already
known. `price_path` uses those published hours as they are and asks Timestral only for the
hours after them.
"""

from __future__ import annotations

import time

import httpx
import numpy as np
import pandas as pd

from aot.forecasting import ForecastResult, TimestralModel
from scripts.clients import ROOT

API = "https://api.energy-charts.info/price"
ZONES = (
    "FR",
    "DE-LU",
    "ES",
    "IT-North",
    "NL",
    "BE",
    "NO2",
    "FI",
    "AT",
    "PL",
    "SE3",
    "DK1",
    "PT",
    "CH",
)
DATA_DIR = ROOT / "data" / "prices"
CACHE = DATA_DIR / "day_ahead.parquet"
HOUR = pd.Timedelta(hours=1)


def fetch(zone: str, start: str, end: str, timeout: float = 120) -> pd.Series:
    """Hourly €/MWh for one bidding zone, [start, end] dates. Retries when rate-limited."""
    for wait in (0, 10, 30, 60):
        time.sleep(wait)
        response = httpx.get(API, params={"bzn": zone, "start": start, "end": end}, timeout=timeout)
        if response.status_code != 429:
            break
    response.raise_for_status()
    raw = response.json()
    index = pd.to_datetime(raw["unix_seconds"], unit="s", utc=True)
    prices = pd.Series(raw["price"], index=index, dtype="float64").dropna()
    return prices.resample("1h").mean().dropna().rename(zone)


def download(zones=ZONES, since: str = "2026-08-01", pause: float = 3.0) -> pd.DataFrame:
    """Fetch every zone from `since` to two days ahead and cache a long frame (zone, ts, price)."""
    end = (pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=2)).strftime("%Y-%m-%d")
    frames, failed = [], []
    for zone in zones:
        try:
            series = fetch(zone, since, end)
        except httpx.HTTPError:
            failed.append(zone)
            continue
        frames.append(pd.DataFrame({"zone": zone, "ts": series.index, "price": series.values}))
        time.sleep(pause)
    if not frames:
        raise RuntimeError(f"No zone could be downloaded ({failed})")
    fresh = pd.concat(frames, ignore_index=True)
    if CACHE.exists():
        old = pd.read_parquet(CACHE)
        fresh = pd.concat([old, fresh]).drop_duplicates(["zone", "ts"], keep="last")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fresh = fresh.sort_values(["zone", "ts"]).reset_index(drop=True)
    fresh.to_parquet(CACHE, index=False)
    if failed:
        print(f"Skipped after retries: {', '.join(failed)}")
    return fresh


def load() -> pd.DataFrame:
    if not CACHE.exists():
        raise FileNotFoundError("No cached prices: run `scripts.grid prices --download`")
    frame = pd.read_parquet(CACHE)
    frame["ts"] = pd.to_datetime(frame["ts"], utc=True)
    return frame


def zone_series(frame: pd.DataFrame, zone: str) -> pd.Series:
    rows = frame[frame["zone"] == zone]
    return rows.set_index("ts")["price"].sort_index().asfreq("1h").rename(zone)


def price_path(
    published: pd.Series,
    start: pd.Timestamp,
    end: pd.Timestamp,
    model: TimestralModel,
    zone: str = "FR",
) -> tuple[ForecastResult, ForecastResult | None]:
    """Prices for every hour in [start, end): published values first, Timestral after them.

    `published` holds every price known at decision time, including tomorrow's once the
    auction has cleared. Returns the combined path and the Timestral part (None when every
    hour is already published). In the path, published hours carry the same value in every
    quantile: they are known.
    """
    start = pd.Timestamp(start).tz_convert("UTC").ceil("h")
    end = pd.Timestamp(end).tz_convert("UTC").ceil("h")
    index = pd.date_range(start, end, freq="1h", inclusive="left")
    if len(index) == 0:
        raise ValueError("The planning window is empty")
    known = published.dropna()
    known = known[known.index < end]
    last_published = known.index[-1] if len(known) else start - HOUR
    known_part = known.reindex(index[index <= last_published])
    if known_part.isna().any():
        raise ValueError("Published prices have gaps inside the planning window")
    n_forecast = int((end - (last_published + HOUR)) / HOUR)  # trimmed to `start` below
    levels = [round(0.05 * i, 2) for i in range(1, 20)]
    timestral = None
    parts = []
    if len(known_part):
        parts.append(pd.DataFrame({lv: known_part.values for lv in levels}, index=known_part.index))
    if n_forecast > 0:
        context = known[known.index <= last_published]
        timestral = model.forecast(context, n_forecast)
        timestral.series = f"price:{zone}"
        if start > timestral.index[0]:  # forecast starts before the planning window
            keep = timestral.index >= start
            timestral.quantiles = timestral.quantiles[keep]
        levels = timestral.levels
        if parts:
            parts = [pd.DataFrame({lv: known_part.values for lv in levels}, index=known_part.index)]
        parts.append(timestral.quantiles)
    quantiles = pd.concat(parts).astype(np.float64)
    quantiles.columns = [float(c) for c in quantiles.columns]
    path = ForecastResult(
        quantiles=quantiles,
        model=model.model_id if timestral is not None else "published prices",
        issued_at=start,
        context_hours=timestral.context_hours if timestral is not None else 0,
        covariates=timestral.covariates if timestral is not None else [],
        series=f"price:{zone}",
        known_steps=len(known_part),
    )
    return path, timestral
