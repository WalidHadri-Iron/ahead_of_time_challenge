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


def make_prices(days: int = 45, zone: str = "FR") -> pd.DataFrame:
    index = pd.date_range("2026-10-01", periods=days * 24, freq="1h", tz="UTC")
    hours = np.arange(len(index))
    price = (
        150
        + 60 * np.sin(2 * np.pi * (hours - 12) / 24)
        + np.random.default_rng(2).normal(0, 3, len(index))
    )
    return pd.DataFrame({"zone": zone, "ts": index, "price": price})


def make_store() -> MemoryStore:
    return MemoryStore(make_grid(), make_prices())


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
    toolbox = Toolbox(
        store=store, model=FakeModel(), as_of=as_of, tracer=Tracer(client=None), sub_model=None
    )
    toolbox.compare_schedules(
        duration_hours=3, power_kw=50, deadline=(as_of + pd.Timedelta(hours=30)).isoformat()
    )
    toolbox.review_plan("Cheapest")
    toolbox.draft_proposal("Cheapest", "test", user_confirmed_risk=True)
    assert frame is store.grid
    return toolbox.proposal


def test_approval_gate_executes_once():
    store = make_store()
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
    store = make_store()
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
        "forecast_prices",
        "compare_schedules",
        "ask_energy_analyst",
        "review_plan",
        "draft_proposal",
    }
    store = make_store()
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
            ("", [_call("b", "draft_proposal", {"option": "Not an option", "rationale": "x"})]),
            ("", [_call("c", "review_plan", {"option": "Cheapest"})]),
            (
                "",
                [
                    _call(
                        "d",
                        "draft_proposal",
                        {
                            "option": "Cheapest",
                            "rationale": "cheapest window",
                            "user_confirmed_risk": True,
                        },
                    )
                ],
            ),
            ("Proposed the 4 h window; awaiting approval.", None),
        ]
    )
    toolbox = Toolbox(
        store=store, model=FakeModel(), as_of=as_of, tracer=Tracer(client=None), sub_model=None
    )
    turn = run_agent(
        [{"role": "user", "content": "plan it"}], toolbox, llm_factory=lambda: nullcontext(llm)
    )
    assert [e["ok"] for e in turn.tool_log] == [True, False, True, True]
    assert "Unknown option" in turn.tool_log[1]["result"]["error"]
    assert store.status(toolbox.proposal.proposal_id) == "proposed"
    assert store.scheduled == []
    assert turn.reply.startswith("Proposed")
    tool_messages = [m for m in llm.requests[-1]["messages"] if m["role"] == "tool"]
    assert len(tool_messages) == 4
    assert turn.cost_usd > 0  # tokens are priced per call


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


def test_publication_horizon_follows_the_noon_auction():
    from aot.store import publication_horizon

    before = pd.Timestamp("2026-12-05 11:00", tz="Europe/Paris")
    after = pd.Timestamp("2026-12-05 14:00", tz="Europe/Paris")
    assert publication_horizon(before) == pd.Timestamp("2026-12-06 00:00", tz="Europe/Paris")
    assert publication_horizon(after) == pd.Timestamp("2026-12-07 00:00", tz="Europe/Paris")


def test_price_path_uses_published_hours_then_timestral():
    from aot.prices import price_path

    store = make_store()
    as_of = pd.Timestamp("2026-10-20 15:00", tz="Europe/Paris").tz_convert("UTC")
    published = store.price_series("FR", published_by=as_of)
    assert published.index[-1] == pd.Timestamp("2026-10-21 23:00", tz="Europe/Paris")
    model = FakeModel()
    path, timestral = price_path(published, as_of, as_of + pd.Timedelta(hours=72), model)
    assert path.index[0] == as_of and len(path.index) == 72
    assert path.known_steps == 33  # 15:00 today to 23:00 tomorrow, Paris time
    known = path.quantiles.iloc[: path.known_steps]
    assert (known.max(axis=1) == known.min(axis=1)).all()  # published hours carry no range
    assert model.seen_last == [published.index[-1]]  # Timestral saw only published prices
    assert timestral.series == "price:FR" and timestral.index[0] == path.index[33]


def test_published_only_option_appears_when_the_window_outlasts_published_prices():
    store = make_store()
    as_of = pd.Timestamp("2026-10-20 15:00", tz="Europe/Paris").tz_convert("UTC")
    toolbox = Toolbox(
        store=store, model=FakeModel(), as_of=as_of, tracer=Tracer(client=None), sub_model=None
    )
    result = toolbox.compare_schedules(
        duration_hours=6, power_kw=100, deadline=(as_of + pd.Timedelta(hours=70)).isoformat()
    )
    labels = [o["option"] for o in result["options"]]
    assert {"Run now", "Published prices only", "Cheapest", "Safest (p90)"} <= set(labels)
    assert result["published_hours"] == 33
    review = toolbox.review_plan("Cheapest")
    assert review["verdict"] in {"ok", "ask_human"} and "relative_spread" in review
    draft = toolbox.draft_proposal("Cheapest", "test", user_confirmed_risk=True)
    assert draft["job_spec"].startswith("# flexible job") and "sbatch --begin=" in draft["job_spec"]
    assert store.status(draft["proposal_id"]) == "proposed"


def test_dependent_job_starts_after_the_drafted_one_and_avoids_the_demo():
    store = make_store()
    as_of = pd.Timestamp("2026-10-20 15:00", tz="Europe/Paris").tz_convert("UTC")
    toolbox = Toolbox(
        store=store, model=FakeModel(), as_of=as_of, tracer=Tracer(client=None), sub_model=None
    )
    deadline = (as_of + pd.Timedelta(hours=70)).isoformat()
    demo = {
        "start": (as_of + pd.Timedelta(hours=40)).isoformat(),
        "end": (as_of + pd.Timedelta(hours=44)).isoformat(),
    }
    room = (as_of + pd.Timedelta(hours=66)).isoformat()  # leaves 4 h for the evaluation
    toolbox.compare_schedules(12, 300, room, name="training", max_chunks=3, blackouts=[demo])
    toolbox.review_plan("Cheapest")
    toolbox.draft_proposal("Cheapest", "train", user_confirmed_risk=True)
    with pytest.raises(ValueError, match="not been drafted"):
        toolbox.compare_schedules(4, 300, deadline, name="evaluation", after="nope")
    toolbox.compare_schedules(
        4, 300, deadline, name="evaluation", after="training", blackouts=[demo]
    )
    review = toolbox.review_plan("Cheapest")
    assert review["dependency_respected"] and review["blackouts_respected"]
    toolbox.draft_proposal("Cheapest", "eval", user_confirmed_risk=True)
    training_end = max(toolbox.drafted["training"].slots)
    assert min(toolbox.drafted["evaluation"].slots) > training_end
    assert len(toolbox.proposals) == 2


def test_idle_hardware_cost_makes_the_critic_stop_a_plan_that_waits():
    store = make_store()
    as_of = pd.Timestamp("2026-10-20 15:00", tz="Europe/Paris").tz_convert("UTC")
    toolbox = Toolbox(
        store=store, model=FakeModel(), as_of=as_of, tracer=Tracer(client=None), sub_model=None
    )
    deadline = (as_of + pd.Timedelta(hours=60)).isoformat()
    result = toolbox.compare_schedules(6, 80, deadline, idle_cost_eur_per_hour=20.0)
    options = {o["option"]: o for o in result["options"]}
    assert options["Run now"]["idle hardware €"] == 0.0
    assert all("net €" in o for o in options.values())
    cheapest = next(p for p in toolbox.plans if p.label == "Cheapest")
    assert min(cheapest.slots) > as_of  # the cheapest plan waits for cheaper hours
    review = toolbox.review_plan("Cheapest")
    assert review["verdict"] == "ask_human"
    assert any("idles" in c for c in review["concerns"])
    assert toolbox.review_plan("Run now")["verdict"] == "ok"
    # Without an idle cost the same job is only reordered, so waiting is not a concern.
    toolbox.compare_schedules(6, 80, deadline)
    assert not any("idles" in c for c in toolbox.review_plan("Cheapest")["concerns"])


def test_job_queue_slots_stay_in_utc_whatever_the_host_timezone():
    from datetime import UTC, datetime

    from aot.store import utc_datetime

    expected = datetime(2026, 12, 6, 1, 0, tzinfo=UTC)  # Sunday 02:00 in Paris
    assert utc_datetime(datetime(2026, 12, 6, 1, 0)) == expected  # naive, as read from ClickHouse
    assert utc_datetime(pd.Timestamp("2026-12-06 02:00", tz="Europe/Paris")) == expected
    assert utc_datetime(pd.Timestamp("2026-12-06 01:00", tz="UTC")).tzinfo is not None
    assert (
        "name"
        in next(t for t in TOOLS if t["function"]["name"] == "compare_schedules")["function"][
            "parameters"
        ]["required"]
    )


def _drafted_training():
    store = make_store()
    as_of = pd.Timestamp("2026-10-20 15:00", tz="Europe/Paris").tz_convert("UTC")
    toolbox = Toolbox(
        store=store, model=FakeModel(), as_of=as_of, tracer=Tracer(client=None), sub_model=None
    )
    deadline = (as_of + pd.Timedelta(hours=66)).isoformat()
    toolbox.compare_schedules(12, 300, deadline, name="training", max_chunks=3)
    toolbox.review_plan("Cheapest")
    first = toolbox.draft_proposal("Cheapest", "train", user_confirmed_risk=True)
    return store, toolbox, deadline, first


def test_a_job_is_not_drafted_twice_after_a_follow_up_turn():
    store, toolbox, deadline, first = _drafted_training()
    # The model re-plans the same job on a later turn: the same hours are refused.
    toolbox.compare_schedules(12, 300, deadline, name="training", max_chunks=3)
    toolbox.review_plan("Cheapest")
    with pytest.raises(ValueError, match="already drafted on these hours"):
        toolbox.draft_proposal("Cheapest", "train again", user_confirmed_risk=True)
    assert [p.proposal_id for p in toolbox.proposals] == [first["proposal_id"]]


def test_a_changed_plan_supersedes_the_pending_one():
    store, toolbox, deadline, first = _drafted_training()
    toolbox.compare_schedules(12, 300, deadline, name="training", max_chunks=1)
    toolbox.review_plan("Cheapest")
    second = toolbox.draft_proposal("Cheapest", "uninterrupted", user_confirmed_risk=True)
    assert second["replaces"] == first["proposal_id"]
    assert store.status(first["proposal_id"]) == "superseded"
    assert [p.proposal_id for p in toolbox.proposals] == [second["proposal_id"]]
    with pytest.raises(ApprovalError, match="superseded"):
        approve(store, first["proposal_id"], "tester")


def test_follow_up_turns_are_told_what_is_drafted_and_pending():
    store, toolbox, deadline, first = _drafted_training()
    assert toolbox.session_note() != ""
    assert first["proposal_id"] in toolbox.session_note()
    later = (pd.Timestamp(deadline) + pd.Timedelta(hours=4)).isoformat()
    toolbox.compare_schedules(4, 300, later, name="evaluation", after="training")
    toolbox.reviews["Cheapest"] = {"verdict": "ask_human", "concerns": ["p90 edge"]}
    note = toolbox.session_note()
    assert 'flagged option "Cheapest" for evaluation' in note
    assert "user_confirmed_risk=true" in note
    fresh = Toolbox(store=store, model=FakeModel(), as_of=toolbox.as_of, tracer=Tracer(client=None))
    assert fresh.session_note() == ""


def test_run_now_can_be_approved_once_the_agents_finish():
    store = make_store()
    as_of = pd.Timestamp("2026-10-20 15:00", tz="Europe/Paris").tz_convert("UTC")
    toolbox = Toolbox(
        store=store, model=FakeModel(), as_of=as_of, tracer=Tracer(client=None), sub_model=None
    )
    toolbox.compare_schedules(4, 100, (as_of + pd.Timedelta(hours=30)).isoformat(), name="job")
    run_now = next(p for p in toolbox.plans if p.policy == "run_now")
    assert min(run_now.slots) == as_of + pd.Timedelta(hours=1)  # the decision hour has begun
    toolbox.review_plan("Run now")
    draft = toolbox.draft_proposal("Run now", "now", user_confirmed_risk=True)
    assert approve(store, draft["proposal_id"], "tester", now=as_of) == "executed"


def test_a_dependent_job_waits_for_its_prerequisite_to_be_approved():
    store, toolbox, deadline, first = _drafted_training()
    later = (pd.Timestamp(deadline) + pd.Timedelta(hours=4)).isoformat()
    toolbox.compare_schedules(4, 300, later, name="evaluation", after="training")
    toolbox.review_plan("Cheapest")
    second = toolbox.draft_proposal("Cheapest", "eval", user_confirmed_risk=True)
    now = toolbox.as_of
    with pytest.raises(ApprovalError, match="approve that one first"):
        approve(store, second["proposal_id"], "tester", now=now)
    reject(store, first["proposal_id"], "tester", "not this week")
    with pytest.raises(ApprovalError, match="which is rejected"):
        approve(store, second["proposal_id"], "tester", now=now)


def test_dependent_job_is_approved_after_its_prerequisite_and_carbon_is_stored():
    store, toolbox, deadline, first = _drafted_training()
    later = (pd.Timestamp(deadline) + pd.Timedelta(hours=4)).isoformat()
    toolbox.compare_schedules(4, 300, later, name="evaluation", after="training")
    toolbox.review_plan("Cheapest")
    second = toolbox.draft_proposal("Cheapest", "eval", user_confirmed_risk=True)
    assert approve(store, first["proposal_id"], "tester", now=toolbox.as_of) == "executed"
    assert approve(store, second["proposal_id"], "tester", now=toolbox.as_of) == "executed"
    assert any((rows["series"] == "co2:FR").any() for rows in store.forecasts.values())
