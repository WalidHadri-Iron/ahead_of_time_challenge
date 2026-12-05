"""Price gate: does a Timestral forecast add value beyond published day-ahead prices?

Run from the project root:
    uv run python ideas/experiments/price_gate.py

A flexible job is released at 17:00 Paris time each day. French day-ahead prices up to
midnight tomorrow are already published at that moment (auction results come out
around 13:00), so the planner knows them. Later hours must be forecast. Every policy
is scored on the hourly price that actually cleared.

Data: Energy-Charts price API (Bundesnetzagentur | SMARD.de, CC BY 4.0), no key needed.
This measures wholesale energy prices only: grid fees, capacity costs and contract
terms are not modelled.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from aot.forecasting import TimestralModel, seasonal_naive  # noqa: E402
from aot.planning import best_slots  # noqa: E402

TZ = "Europe/Paris"
URL = "https://api.energy-charts.info/price"
CACHE = ROOT / "data" / "prices" / "fr_day_ahead.json"
FIRST_DAY, LAST_DAY = "2026-10-16", "2026-11-30"  # all after Timestral's 15 Oct release
SPECS = {  # name: (duration_hours, max_runs, window_hours)
    "4 h job, 40 h window": (4, 1, 40),
    "4 h job, 96 h window": (4, 1, 96),
    "12 h job in up to 3 runs, 96 h window": (12, 3, 96),
}
POLICIES = [
    "run now",
    "01:00 habit",
    "published prices only",
    "published + same-as-yesterday tail",
    "published + Timestral tail",
    "perfect foresight",
]


def hourly_prices(refresh: bool = False) -> pd.Series:
    if refresh or not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        params = {"bzn": "FR", "start": "2026-08-15", "end": "2026-12-05"}
        response = httpx.get(URL, params=params, timeout=120)
        response.raise_for_status()
        CACHE.write_text(response.text)
    raw = json.loads(CACHE.read_text())
    index = pd.to_datetime(raw["unix_seconds"], unit="s", utc=True)
    return pd.Series(raw["price"], index=index, dtype=float).resample("1h").mean()


def main() -> None:
    price = hourly_prices(refresh="--refresh" in sys.argv)
    model = TimestralModel()
    longest = max(window for _, _, window in SPECS.values())
    rows = []
    for day in pd.date_range(FIRST_DAY, LAST_DAY, freq="D", tz=TZ):
        release = (day + pd.Timedelta(hours=17)).tz_convert("UTC")
        published_until = (day + pd.Timedelta(days=2)).tz_convert("UTC")  # midnight tomorrow
        actual = price[price.index >= release].iloc[:longest]
        if len(actual) < longest or actual.isna().any():
            continue
        n_known = int((published_until - release) / pd.Timedelta(hours=1))
        history = price[price.index < published_until]
        forecast = model.forecast(history, longest - n_known)
        naive = seasonal_naive(history, longest - n_known)
        assert forecast.index.equals(actual.index[n_known:])
        local_hours = actual.index.tz_convert(TZ).hour
        for name, (n, runs, window) in SPECS.items():
            y = actual.to_numpy()[:window]
            tail = window - n_known
            known = np.r_[y[:n_known], np.full(tail, np.inf)]
            with_naive = np.r_[y[:n_known], naive.median.to_numpy()[:tail]]
            with_timestral = np.r_[y[:n_known], forecast.median.to_numpy()[:tail]]
            ok = np.ones(window, dtype=bool)
            night = next(i for i in np.flatnonzero(local_hours[:window] == 1) if i + n <= window)
            choice = {
                "run now": list(range(n)),
                "01:00 habit": list(range(night, night + n)),
                "published prices only": best_slots(known, ok, n, runs),
                "published + same-as-yesterday tail": best_slots(with_naive, ok, n, runs),
                "published + Timestral tail": best_slots(with_timestral, ok, n, runs),
                "perfect foresight": best_slots(y, ok, n, runs),
            }
            row = {"spec": name, "day": day.date()}
            row |= {policy: float(y[idx].mean()) for policy, idx in choice.items()}
            rows.append(row)
    result = pd.DataFrame(rows)
    print(f"Model {model.model_id}; realized French day-ahead price, EUR/MWh, mean over days")
    for name, group in result.groupby("spec", sort=False):
        means = group[POLICIES].mean()
        base, best = means["run now"], means["perfect foresight"]
        print(f"\n{name}: {len(group)} decision days, {FIRST_DAY} to {LAST_DAY}")
        for policy in POLICIES:
            captured = 100 * (base - means[policy]) / (base - best)
            print(f"  {policy:36s} {means[policy]:7.1f}   {captured:5.1f}% of possible saving")
        published = group["published prices only"]
        timestral = group["published + Timestral tail"]
        better = np.mean(timestral < published - 1e-6)
        worse = np.mean(timestral > published + 1e-6)
        print(
            f"  Timestral tail vs published only: better on {better:.0%} of days, "
            f"worse on {worse:.0%}"
        )


if __name__ == "__main__":
    main()
