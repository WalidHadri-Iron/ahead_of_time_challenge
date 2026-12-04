import itertools
import json
from contextlib import nullcontext
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from aot.agent import TOOLS, Toolbox, run_agent
from aot.approval import ApprovalError, approve, reject
from aot.evaluation import DecisionSpec, run_backtest
from aot.forecasting import ForecastResult, future_index, seasonal_naive
from aot.planning import Blackout, Job, best_slots, compare_plans, eligible_mask
from aot.store import ClickHouseStore, MemoryStore
from aot.tracing import Tracer


def make_grid(days: int = 45) -> pd.DataFrame:
    index = pd.date_range("2026-10-01", periods=days * 24, freq="1h", tz="UTC")
    hours = np.arange(len(index))
    co2 = (
        35
        + 10 * np.sin(2 * np.pi * (hours - 12) / 24)
        + np.random.default_rng(1).normal(0, 1, len(index))
    )
    return pd.DataFrame(
        {"co2": co2, "load_mw": 50000.0, "load_fc_j1_mw": 50000.0}, index=index
    ).astype("float32")


class FakeModel:
    """Seasonal-naive forecast with a symmetric band; records what history it saw."""

    model_id = "fake-model"

    def __init__(self):
        self.seen_last = []

    def forecast(self, history, horizon, context_hours=672, use_calendar=True):
        self.seen_last.append(history.index[-1])
        base = seasonal_naive(history, horizon).median.to_numpy()
        index = future_index(history.asfreq("1h").index[-1], horizon)
        frame = pd.DataFrame({0.1: base - 5, 0.5: base, 0.9: base + 5}, index=index)
        return ForecastResult(frame, self.model_id, index[0])


def runs(slots):
    s = sorted(slots)
    return 1 + sum(1 for a, b in zip(s, s[1:], strict=False) if b != a + 1)


def test_planner_matches_brute_force():
    rng = np.random.default_rng(0)
    for _ in range(200):
        T = int(rng.integers(4, 10))
        n = int(rng.integers(1, min(T, 5) + 1))
        k = int(rng.integers(1, 4))
        costs, ok = rng.normal(size=T), rng.random(T) > 0.25
        got = best_slots(costs, ok, n, k)
        feasible = [
            s for s in itertools.combinations(range(T), n) if all(ok[i] for i in s) and runs(s) <= k
        ]
        if not feasible:
            assert got is None
            continue
        assert got is not None and runs(got) <= k and all(ok[i] for i in got)
        assert sum(costs[got]) == pytest.approx(min(sum(costs[list(s)]) for s in feasible))


def test_eligibility_respects_deadline_and_blackouts():
    index = pd.date_range("2026-12-05 00:00", periods=10, freq="1h", tz="UTC")
    job = Job(
        duration_hours=2,
        power_kw=10,
        earliest_start=index[1].to_pydatetime(),
        deadline=index[8].to_pydatetime(),
        blackouts=[
            Blackout(
                start=index[3].to_pydatetime(),
                end=(index[4] + timedelta(minutes=30)).to_pydatetime(),
            )
        ],
    )
    assert eligible_mask(job, index).tolist() == [
        False,
        True,
        True,
        False,
        False,
        True,
        True,
        True,
        False,
        False,
    ]


def test_compare_plans_orders_and_constraints():
    frame = make_grid()
    model = FakeModel()
    as_of = frame.index[-48]
    forecast = model.forecast(frame["co2"][frame.index < as_of], 40)
    job = Job(
        duration_hours=4,
        power_kw=100,
        earliest_start=as_of.to_pydatetime(),
        deadline=(as_of + pd.Timedelta(hours=40)).to_pydatetime(),
    )
    plans = {p.policy: p for p in compare_plans(job, forecast)}
    assert plans["run_now"].slots[0] == as_of
    assert (
        plans["forecast_optimal"].planned_intensity
        <= min(p.planned_intensity for p in plans.values()) + 1e-9
    )
    assert plans["fixed_night"].slots[0].tz_convert("Europe/Paris").hour == 1
    for plan in plans.values():
        assert len(plan.slots) == 4 and len(plan.chunks()) == 1  # max_chunks=1: contiguous
        assert all(
            as_of <= s and s + pd.Timedelta(hours=1) <= pd.Timestamp(job.deadline)
            for s in plan.slots
        )


def test_backtest_never_sees_the_future():
    frame = make_grid()
    model = FakeModel()
    result, summary = run_backtest(
        frame, model, "2026-10-30", "2026-11-10", DecisionSpec(), context_hours=28 * 24
    )
    for decision, seen in zip(result["decision_time_utc"], model.seen_last, strict=True):
        assert seen < decision
    assert summary["period"]["decision_days"] == len(result) > 0
    policies = summary["policies"]
    assert (
        policies["oracle"]["realized_g_per_kwh"]
        <= policies["timestral_planner"]["realized_g_per_kwh"]
    )

    # Corrupting everything after the first decision cannot change that decision's plan.
    first = result["decision_time_utc"].iloc[0]
    poisoned = frame.copy()
    poisoned.loc[poisoned.index >= first, "co2"] = 999.0
    again, _ = run_backtest(poisoned, FakeModel(), "2026-10-30", "2026-10-30", DecisionSpec())
    assert (
        again["timestral_planner_start_utc"].iloc[0]
        == result["timestral_planner_start_utc"].iloc[0]
    )
    assert (
        again["timestral_planned_g_per_kwh"].iloc[0]
        == result["timestral_planned_g_per_kwh"].iloc[0]
    )


def _proposal(store, as_of):
    frame = store.grid
    toolbox = Toolbox(store=store, model=FakeModel(), as_of=as_of, tracer=Tracer(client=None))
    toolbox.compare_schedules(
        duration_hours=3, power_kw=50, deadline=(as_of + pd.Timedelta(hours=30)).isoformat()
    )
    toolbox.submit_proposal("Recommended", "test")
    assert frame is store.grid
    return toolbox.proposal


def test_approval_gate_executes_once():
    store = MemoryStore(make_grid())
    as_of = store.grid.index[-72]
    proposal = _proposal(store, as_of)
    with pytest.raises(ApprovalError):
        approve(store, proposal.proposal_id, reviewer="  ", now=as_of)
    assert approve(store, proposal.proposal_id, "alice", now=as_of) == "executed"
    assert store.status(proposal.proposal_id) == "executed"
    assert len(store.scheduled) == 3
    with pytest.raises(ApprovalError):
        approve(store, proposal.proposal_id, "alice", now=as_of)
    with pytest.raises(ApprovalError):
        reject(store, proposal.proposal_id, "bob")
    assert len(store.scheduled) == 3


def test_stale_proposal_expires_instead_of_executing():
    store = MemoryStore(make_grid())
    as_of = store.grid.index[-72]
    proposal = _proposal(store, as_of)
    with pytest.raises(ApprovalError):
        approve(store, proposal.proposal_id, "alice", now=as_of + pd.Timedelta(days=3))
    assert store.status(proposal.proposal_id) == "expired"
    assert store.scheduled == []


def _call(call_id, name, arguments):
    return SimpleNamespace(
        id=call_id, function=SimpleNamespace(name=name, arguments=json.dumps(arguments))
    )


class ScriptedLLM:
    def __init__(self, steps):
        self.steps, self.requests = list(steps), []
        self.chat = self

    def complete(self, **kwargs):
        self.requests.append(kwargs)
        content, calls = self.steps.pop(0)
        message = SimpleNamespace(content=content, tool_calls=calls)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message)],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
        )


def test_agent_proposes_but_cannot_execute():
    assert {t["function"]["name"] for t in TOOLS} == {
        "get_grid_status",
        "query_clickhouse",
        "compare_schedules",
        "submit_proposal",
    }
    store = MemoryStore(make_grid())
    as_of = store.grid.index[-72]
    deadline = (
        (as_of + pd.Timedelta(hours=30)).tz_convert("Europe/Paris").strftime("%Y-%m-%dT%H:%M")
    )
    llm = ScriptedLLM(
        [
            (
                "",
                [
                    _call(
                        "a",
                        "compare_schedules",
                        {"duration_hours": 4, "power_kw": 80, "deadline": deadline},
                    )
                ],
            ),
            ("", [_call("b", "submit_proposal", {"option": "Not an option", "rationale": "x"})]),
            (
                "",
                [
                    _call(
                        "c",
                        "submit_proposal",
                        {"option": "Recommended", "rationale": "cleanest window"},
                    )
                ],
            ),
            ("Proposed the 4 h window; awaiting approval.", None),
        ]
    )
    toolbox = Toolbox(store=store, model=FakeModel(), as_of=as_of, tracer=Tracer(client=None))
    turn = run_agent(
        [{"role": "user", "content": "plan it"}], toolbox, llm_factory=lambda: nullcontext(llm)
    )
    assert [e["ok"] for e in turn.tool_log] == [True, False, True]
    assert "Unknown option" in turn.tool_log[1]["result"]["error"]
    assert store.status(toolbox.proposal.proposal_id) == "proposed"
    assert store.scheduled == []
    assert turn.reply.startswith("Proposed")
    tool_messages = [m for m in llm.requests[-1]["messages"] if m["role"] == "tool"]
    assert len(tool_messages) == 3


class RecordingClient:
    def __init__(self):
        self.queries = []

    def query_df(self, sql, settings=None, parameters=None):
        self.queries.append((sql, settings))
        return pd.DataFrame({"x": [1]})


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE grid_hourly",
        "SELECT 1; DROP TABLE x",
        "INSERT INTO t VALUES (1)",
        "  alter table t delete where 1",
    ],
)
def test_agent_sql_is_read_only(sql):
    store = ClickHouseStore(RecordingClient())
    with pytest.raises(ValueError):
        store.run_readonly_sql(sql)
    assert store.client.queries == []


def test_agent_sql_runs_with_server_side_limits():
    store = ClickHouseStore(RecordingClient())
    store.run_readonly_sql("SELECT avg(co2) FROM grid_hourly;")
    sql, settings = store.client.queries[0]
    assert (
        sql.endswith("grid_hourly")
        and settings["readonly"] == 1
        and settings["max_result_rows"] == 200
    )


@pytest.mark.skipif(
    not any(Path.home().glob(".cache/huggingface/hub/models--mistralai--Timestral-5M")),
    reason="Timestral-5M not cached",
)
def test_real_timestral_with_calendar_covariates():
    from aot.forecasting import TimestralModel

    frame = make_grid()
    forecast = TimestralModel("mistralai/Timestral-5M").forecast(frame["co2"], 30)
    assert (
        forecast.index[0] == frame.index[-1] + pd.Timedelta(hours=1) and len(forecast.index) == 30
    )
    assert 0.5 in forecast.levels and 0.1 in forecast.levels and 0.9 in forecast.levels
    assert (forecast.q(0.9) >= forecast.q(0.1)).all()
