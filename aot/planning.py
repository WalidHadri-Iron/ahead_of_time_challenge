"""Constrained scheduling of a flexible job against a forecast cost signal.

A slot is one hour [t, t+1h) on a UTC index. The planner chooses exactly
`duration_hours` eligible slots made of at most `max_chunks` contiguous runs, minimizing
the sum of the per-slot cost. The same code plans with forecasts (proposals) and with
realized values (the oracle in backtests), so evaluation measures the shipped planner.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field, model_validator

from aot import TIMEZONE
from aot.forecasting import ForecastResult

HOUR = pd.Timedelta(hours=1)


class Blackout(BaseModel):
    start: datetime
    end: datetime


class Job(BaseModel):
    """A flexible workload: fixed energy, movable in time within [earliest_start, deadline]."""

    name: str = "flexible job"
    duration_hours: int = Field(ge=1, le=72)
    power_kw: float = Field(gt=0, le=1_000_000)
    earliest_start: datetime
    deadline: datetime  # the job must have finished by this time
    max_chunks: int = Field(default=1, ge=1, le=8)
    blackouts: list[Blackout] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> Job:
        for moment in (self.earliest_start, self.deadline):
            if moment.tzinfo is None:
                raise ValueError("Times must include a timezone")
        if self.deadline - self.earliest_start < pd.Timedelta(hours=self.duration_hours):
            raise ValueError("The window is shorter than the job duration")
        return self

    @property
    def energy_kwh(self) -> float:
        return self.power_kw * self.duration_hours


@dataclass
class Plan:
    label: str
    policy: str
    slots: list[pd.Timestamp]
    planned_intensity: float  # mean g/kWh over slots on the planning quantile
    cautious_intensity: float | None = None  # mean g/kWh on the p90 path, when available
    power_kw: float = 0.0
    notes: list[str] = field(default_factory=list)

    @property
    def expected_kg(self) -> float:
        return self.power_kw * len(self.slots) * self.planned_intensity / 1000

    def chunks(self) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
        runs: list[list[pd.Timestamp]] = []
        for slot in sorted(self.slots):
            if runs and slot - runs[-1][-1] == HOUR:
                runs[-1].append(slot)
            else:
                runs.append([slot])
        return [(run[0], run[-1] + HOUR) for run in runs]

    def describe(self) -> str:
        fmt = "%a %d %b %H:%M"
        return " + ".join(
            f"{a.tz_convert(TIMEZONE).strftime(fmt)}–{b.tz_convert(TIMEZONE).strftime('%H:%M')}"
            for a, b in self.chunks()
        )

    def as_row(self, baseline_kg: float | None = None) -> dict:
        row = {
            "option": self.label,
            "when (Paris)": self.describe(),
            "expected gCO2/kWh": round(self.planned_intensity, 1),
            "p90 gCO2/kWh": None
            if self.cautious_intensity is None
            else round(self.cautious_intensity, 1),
            "expected kgCO2": round(self.expected_kg, 1),
        }
        if baseline_kg:
            row["vs run now"] = f"{100 * (self.expected_kg / baseline_kg - 1):+.1f}%"
        if self.notes:
            row["note"] = "; ".join(self.notes)
        return row


def eligible_mask(job: Job, index: pd.DatetimeIndex) -> np.ndarray:
    start = pd.Timestamp(job.earliest_start).tz_convert("UTC")
    deadline = pd.Timestamp(job.deadline).tz_convert("UTC")
    ok = (index >= start) & (index + HOUR <= deadline)
    for blackout in job.blackouts:
        b0 = pd.Timestamp(blackout.start).tz_convert("UTC")
        b1 = pd.Timestamp(blackout.end).tz_convert("UTC")
        ok &= ~((index < b1) & (index + HOUR > b0))
    return np.asarray(ok)


def best_slots(
    costs: np.ndarray, eligible: np.ndarray, n: int, max_chunks: int
) -> list[int] | None:
    """Exact minimum-cost choice of n eligible slots in at most `max_chunks` runs, or None."""
    costs = np.asarray(costs, dtype=np.float64)
    eligible = np.asarray(eligible, dtype=bool) & np.isfinite(costs)
    T = len(costs)
    if n <= 0 or eligible.sum() < n:
        return None
    if max_chunks == 1:
        window = np.convolve(eligible.astype(int), np.ones(n, dtype=int), "valid") == n
        if not window.any():
            return None
        sums = np.convolve(np.where(eligible, costs, 0.0), np.ones(n), "valid")
        start = int(np.argmin(np.where(window, sums, np.inf)))
        return list(range(start, start + n))
    INF = np.inf
    # dp[j, r, on]: best cost after the current slot, j chosen, r runs, on = current slot chosen.
    dp = np.full((n + 1, max_chunks + 1, 2), INF)
    dp[0, 0, 0] = 0.0
    parents = np.zeros((T, n + 1, max_chunks + 1, 2, 3), dtype=np.int16)
    for t in range(T):
        new = np.full_like(dp, INF)
        for j in range(n + 1):
            for r in range(max_chunks + 1):
                for on in (0, 1):
                    value = dp[j, r, on]
                    if value == INF:
                        continue
                    if value < new[j, r, 0]:  # skip slot t
                        new[j, r, 0] = value
                        parents[t, j, r, 0] = (j, r, on)
                    if eligible[t] and j < n:  # take slot t
                        r2 = r if on else r + 1
                        if r2 <= max_chunks and value + costs[t] < new[j + 1, r2, 1]:
                            new[j + 1, r2, 1] = value + costs[t]
                            parents[t, j + 1, r2, 1] = (j, r, on)
        dp = new
    final = dp[n]
    if not np.isfinite(final).any():
        return None
    r, on = np.unravel_index(int(np.argmin(final)), final.shape)
    j, chosen = n, []
    for t in range(T - 1, -1, -1):
        if on:
            chosen.append(t)
        j, r, on = parents[t, j, r, on]
    return sorted(chosen)


def _plan(label, policy, job, index, idx, planning, cautious) -> Plan:
    return Plan(
        label=label,
        policy=policy,
        slots=[index[i] for i in idx],
        planned_intensity=float(np.mean(planning[idx])),
        cautious_intensity=None if cautious is None else float(np.mean(cautious[idx])),
        power_kw=job.power_kw,
    )


def compare_plans(job: Job, forecast: ForecastResult, level: float = 0.5) -> list[Plan]:
    """Run now, the fixed-night habit, the forecast-optimal plan and a cautious (p90) plan."""
    index = forecast.index
    planning = forecast.q(level).to_numpy(np.float64)
    cautious = forecast.q(0.9).to_numpy(np.float64) if 0.9 in forecast.levels else None
    eligible = eligible_mask(job, index)
    n, k = job.duration_hours, job.max_chunks
    plans: list[Plan] = []

    earliest = best_slots(np.arange(len(index), dtype=float), eligible, n, k)
    if earliest is None:
        raise ValueError(
            "No feasible schedule within the forecast horizon: check the window, blackouts "
            "and that the deadline is within the forecast."
        )
    plans.append(_plan("Run now", "run_now", job, index, earliest, planning, cautious))

    night = fixed_night_slots(job, index, eligible)
    if night is not None:
        plans.append(
            _plan("Night habit (01:00)", "fixed_night", job, index, night, planning, cautious)
        )

    best = best_slots(planning, eligible, n, k)
    plans.append(_plan("Recommended", "forecast_optimal", job, index, best, planning, cautious))

    if cautious is not None:
        safe = [index[i] for i in best_slots(cautious, eligible, n, k)]
        same = next((p for p in plans if p.slots == safe), None)
        if same is None:
            idx = [index.get_loc(s) for s in safe]
            plans.append(
                _plan("Cautious (p90)", "forecast_p90", job, index, idx, planning, cautious)
            )
        else:
            same.notes.append("also the cautious choice (lowest p90)")
    return plans


def fixed_night_slots(job: Job, index: pd.DatetimeIndex, eligible: np.ndarray) -> list[int] | None:
    """The common habit: start at the first local 01:00 where the whole job fits contiguously."""
    local_hours = index.tz_convert(TIMEZONE).hour
    n = job.duration_hours
    for i in np.flatnonzero(local_hours == 1):
        if i + n <= len(index) and eligible[i : i + n].all():
            return list(range(i, i + n))
    return None


def realized_intensity(slots: list[pd.Timestamp], actual: pd.Series) -> float:
    values = actual.reindex(slots)
    if values.isna().any():
        raise ValueError("Actual values are missing for some planned slots")
    return float(values.mean())
