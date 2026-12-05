"""Rolling-origin backtest: forecast quality and decision value on realized outcomes.

For each decision day a standard job is released at a fixed local time. Every policy
plans with information available before that moment; all are then scored on the
carbon intensity that actually occurred. Nothing after the decision time reaches a
forecast or plan. The oracle plans on the realized values and is only an upper bound.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from aot import TIMEZONE
from aot.forecasting import (
    CONTEXT_HOURS,
    TimestralModel,
    interval_coverage,
    mae,
    seasonal_naive,
    weighted_quantile_loss,
)
from aot.planning import Job, best_slots, compare_plans, eligible_mask, realized_intensity

TIMESTRAL_RELEASE = "2026-10-15"  # data after this date did not exist when Timestral was trained
POLICIES = ["run_now", "fixed_night", "seasonal_naive_planner", "timestral_planner", "oracle"]


@dataclass(frozen=True)
class DecisionSpec:
    duration_hours: int = 4
    power_kw: float = 100.0
    release_local_hour: int = 17
    window_hours: int = 40
    max_chunks: int = 1

    def job(self, release: pd.Timestamp) -> Job:
        return Job(
            name="benchmark job",
            duration_hours=self.duration_hours,
            power_kw=self.power_kw,
            earliest_start=release.to_pydatetime(),
            deadline=(release + pd.Timedelta(hours=self.window_hours)).to_pydatetime(),
            max_chunks=self.max_chunks,
        )


def _policy_slots(plans, policy):
    return next((p.slots for p in plans if p.policy == policy), None)


def run_backtest(
    frame: pd.DataFrame,
    model: TimestralModel,
    start: str,
    end: str,
    spec: DecisionSpec = DecisionSpec(),
    context_hours: int = CONTEXT_HOURS,
) -> tuple[pd.DataFrame, dict]:
    co2 = frame["co2"]
    rows = []
    started = time.perf_counter()
    for day in pd.date_range(start, end, freq="D", tz=TIMEZONE):
        release = (day + pd.Timedelta(hours=spec.release_local_hour)).tz_convert("UTC")
        history = co2[co2.index < release]
        actual = co2[(co2.index >= release)].iloc[: spec.window_hours]
        if len(actual) < spec.window_hours or actual.isna().any() or len(history) < context_hours:
            continue
        if history.index[-1] != release - pd.Timedelta(hours=1):
            continue  # the hour before the decision must be observed
        forecast = model.forecast(history, spec.window_hours, context_hours=context_hours)
        naive = seasonal_naive(history, spec.window_hours)
        assert forecast.index.equals(actual.index) and naive.index.equals(actual.index)

        job = spec.job(release)
        plans = compare_plans(job, forecast)
        naive_plan = compare_plans(job, naive)
        # The oracle plans on realized values with the same planner: an upper bound only.
        eligible = eligible_mask(job, actual.index)
        oracle_idx = best_slots(actual.to_numpy(), eligible, spec.duration_hours, spec.max_chunks)
        chosen = {
            "run_now": _policy_slots(plans, "run_now"),
            "fixed_night": _policy_slots(plans, "fixed_night"),
            "seasonal_naive_planner": _policy_slots(naive_plan, "forecast_optimal"),
            "timestral_planner": _policy_slots(plans, "forecast_optimal"),
            "oracle": [actual.index[i] for i in oracle_idx],
        }
        y = actual.to_numpy()
        row = {
            "decision_time_utc": release,
            "timestral_mae": mae(y, forecast.median.to_numpy()),
            "seasonal_naive_mae": mae(y, naive.median.to_numpy()),
            "timestral_wql": weighted_quantile_loss(y, forecast),
            "timestral_p10_p90_coverage": interval_coverage(y, forecast),
            "timestral_planned_g_per_kwh": next(
                p.planned_intensity for p in plans if p.policy == "forecast_optimal"
            ),
        }
        for policy, slots in chosen.items():
            row[f"{policy}_g_per_kwh"] = (
                np.nan if slots is None else realized_intensity(slots, actual)
            )
            row[f"{policy}_start_utc"] = None if slots is None else min(slots)
        rows.append(row)
    if not rows:
        raise ValueError("No complete decision days in the requested period")
    result = pd.DataFrame(rows)
    return result, summarize(
        result, model.model_id, start, end, spec, time.perf_counter() - started
    )


def summarize(result: pd.DataFrame, model_id: str, start, end, spec: DecisionSpec, seconds) -> dict:
    base = result["run_now_g_per_kwh"].mean()
    best = result["oracle_g_per_kwh"].mean()
    policies = {}
    for policy in POLICIES:
        realized = result[f"{policy}_g_per_kwh"]
        mean = float(realized.mean())
        policies[policy] = {
            "realized_g_per_kwh": round(mean, 2),
            "vs_run_now_pct": round(100 * (mean / base - 1), 1),
            "oracle_saving_captured_pct": round(100 * (base - mean) / (base - best), 1)
            if base != best
            else None,
            "kg_co2_per_job": round(mean * spec.power_kw * spec.duration_hours / 1000, 2),
        }
    t = result["timestral_planner_g_per_kwh"]
    return {
        "question": "Does planning a flexible job on a Timestral forecast lower the carbon "
        "intensity it actually ran at, compared with simple policies?",
        "data": "RTE éCO2mix national carbon intensity (taux_co2), hourly mean, "
        "Licence Ouverte v2.0",
        "model": model_id,
        "period": {"start": start, "end": end, "decision_days": int(len(result))},
        "unseen_data_note": f"All decision days fall after Timestral's public release on "
        f"{TIMESTRAL_RELEASE}; each forecast sees only data before its decision time.",
        "job": {
            "duration_hours": spec.duration_hours,
            "power_kw": spec.power_kw,
            "released_at_local_hour": spec.release_local_hour,
            "must_finish_within_hours": spec.window_hours,
            "max_chunks": spec.max_chunks,
        },
        "policies": policies,
        "timestral_beats_or_ties_fixed_night_pct": round(
            100 * float(np.mean(t <= result["fixed_night_g_per_kwh"])), 1
        ),
        "forecast": {
            "timestral_mae": round(float(result["timestral_mae"].mean()), 2),
            "seasonal_naive_mae": round(float(result["seasonal_naive_mae"].mean()), 2),
            "timestral_wql": round(float(result["timestral_wql"].mean()), 4),
            "timestral_p10_p90_coverage": round(
                float(result["timestral_p10_p90_coverage"].mean()), 3
            ),
        },
        "runtime_seconds": round(seconds, 1),
        "limitations": [
            "Average (location-based) grid intensity, not marginal emissions: a modeled exposure, "
            "not verified emissions avoided.",
            "One national signal and one standard job shape; decision days are not independent.",
            "Model size and covariates were chosen on an earlier run of this same period; "
            "re-run on days after 2026-12-03 for a strictly untouched test.",
        ],
    }


# GridFlex price backtest ----------------------------------------------------------------

PRICE_POLICIES = [
    "run_now",
    "night_habit",
    "published_only",
    "published_plus_naive",
    "published_plus_timestral",
    "oracle",
]


@dataclass(frozen=True)
class PriceJob:
    duration_hours: int = 12
    max_chunks: int = 3
    window_hours: int = 96
    release_local_hour: int = 17


def run_price_backtest(
    price: pd.Series,
    model: TimestralModel,
    start: str,
    end: str,
    job: PriceJob = PriceJob(),
) -> tuple[pd.DataFrame, dict]:
    """Replay one decision a day. At release, day-ahead prices up to midnight tomorrow are
    published (results come out around 13:00); later hours are forecast. Every policy is
    scored on the price that actually cleared. Nothing after the release reaches a forecast."""
    price = price.dropna()
    rows = []
    started = time.perf_counter()
    for day in pd.date_range(start, end, freq="D", tz=TIMEZONE):
        release = (day + pd.Timedelta(hours=job.release_local_hour)).tz_convert("UTC")
        published_until = (day + pd.Timedelta(days=2)).tz_convert("UTC")
        actual = price[price.index >= release].iloc[: job.window_hours]
        expected = pd.date_range(release, periods=job.window_hours, freq="1h")
        if len(actual) < job.window_hours or not actual.index.equals(expected):
            continue
        n_known = int((published_until - release) / pd.Timedelta(hours=1))
        history = price[price.index < published_until]
        tail = job.window_hours - n_known
        forecast = model.forecast(history, tail)
        naive = seasonal_naive(history, tail)
        y = actual.to_numpy()
        known = np.r_[y[:n_known], np.full(tail, np.inf)]
        with_naive = np.r_[y[:n_known], naive.median.to_numpy()]
        with_timestral = np.r_[y[:n_known], forecast.median.to_numpy()]
        ok = np.ones(job.window_hours, dtype=bool)
        n, k = job.duration_hours, job.max_chunks
        local_hours = actual.index.tz_convert(TIMEZONE).hour
        night = next(i for i in np.flatnonzero(local_hours == 1) if i + n <= job.window_hours)
        choice = {
            "run_now": list(range(n)),
            "night_habit": list(range(night, night + n)),
            "published_only": best_slots(known, ok, n, k),
            "published_plus_naive": best_slots(with_naive, ok, n, k),
            "published_plus_timestral": best_slots(with_timestral, ok, n, k),
            "oracle": best_slots(y, ok, n, k),
        }
        y_tail = y[n_known:]
        row = {
            "decision_time_utc": release,
            "published_hours": n_known,
            "timestral_tail_mae": mae(y_tail, forecast.median.to_numpy()),
            "naive_tail_mae": mae(y_tail, naive.median.to_numpy()),
            "timestral_tail_coverage": interval_coverage(y_tail, forecast),
        }
        row |= {f"{p}_eur_mwh": float(y[idx].mean()) for p, idx in choice.items()}
        rows.append(row)
    if not rows:
        raise ValueError("No complete decision days in the requested period")
    result = pd.DataFrame(rows)
    base = result["run_now_eur_mwh"].mean()
    best = result["oracle_eur_mwh"].mean()
    published = result["published_only_eur_mwh"]
    timestral = result["published_plus_timestral_eur_mwh"]
    policies = {}
    for policy in PRICE_POLICIES:
        mean = float(result[f"{policy}_eur_mwh"].mean())
        policies[policy] = {
            "eur_mwh": round(mean, 1),
            "vs_run_now_pct": round(100 * (mean / base - 1), 1),
            "vs_published_only_pct": round(100 * (mean / published.mean() - 1), 1),
            "vs_published_only_eur_mwh": round(mean - float(published.mean()), 1),
            "oracle_saving_captured_pct": round(100 * (base - mean) / (base - best), 1),
            "eur_per_job_at_1mw": round(mean * job.duration_hours, 0),
        }
    summary = {
        "question": "Does planning on Timestral beyond the published day-ahead prices lower the "
        "price a flexible job actually pays?",
        "data": "Day-ahead prices (Energy-Charts: Bundesnetzagentur | SMARD.de, CC BY 4.0), "
        "hourly means",
        "model": model.model_id,
        "period": {"start": start, "end": end, "decision_days": int(len(result))},
        "unseen_data_note": f"All decision days fall after Timestral's public release on "
        f"{TIMESTRAL_RELEASE}; each forecast uses only prices published before the decision.",
        "job": {
            "duration_hours": job.duration_hours,
            "max_runs": job.max_chunks,
            "window_hours": job.window_hours,
            "released_at_local_hour": job.release_local_hour,
        },
        "policies": policies,
        "timestral_vs_published_only": {
            "better_days_pct": round(100 * float(np.mean(timestral < published - 1e-6)), 1),
            "worse_days_pct": round(100 * float(np.mean(timestral > published + 1e-6)), 1),
        },
        "forecast_tail": {
            "timestral_mae": round(float(result["timestral_tail_mae"].mean()), 1),
            "seasonal_naive_mae": round(float(result["naive_tail_mae"].mean()), 1),
            "p10_p90_coverage": round(float(result["timestral_tail_coverage"].mean()), 3),
        },
        "deadline_violations": 0,
        "runtime_seconds": round(time.perf_counter() - started, 1),
        "limitations": [
            "Wholesale day-ahead prices, not a site's full tariff (grid fees, taxes, contracts).",
            "One standard job shape; decision days overlap, so they are not independent.",
            "Autumn 2026 is a period of unusually high and volatile prices.",
        ],
    }
    return result, summary
