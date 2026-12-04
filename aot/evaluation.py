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
