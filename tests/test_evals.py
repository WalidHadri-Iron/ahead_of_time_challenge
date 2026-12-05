"""Evaluator functions of scripts/evals.py, with fakes only (no network)."""

import hashlib
import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from aot.agent import Toolbox
from aot.forecasting import ForecastResult, future_index, seasonal_naive
from aot.store import MemoryStore
from aot.tracing import Tracer
from scripts import evals

AS_OF = pd.Timestamp("2026-12-05 13:00", tz="Europe/Paris").tz_convert("UTC")  # a Saturday


def utc(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="Europe/Paris").tz_convert("UTC")


def hours(start: str, count: int) -> list[str]:
    return [(utc(start) + pd.Timedelta(hours=i)).isoformat() for i in range(count)]


def option(label, policy, eur, gco2=None, net=None):
    return {
        "option": label,
        "policy": policy,
        "expected_eur": eur,
        "price_eur_mwh": 100.0,
        "p90_eur_mwh": 120.0,
        "gco2_kwh": gco2,
        "idle_eur": None,
        "net_eur": net,
    }


def proposal(job, n_hours, power, slots, chosen="Cheapest", options=None, zone="FR"):
    runs, current = [], []
    for s in sorted(pd.Timestamp(x) for x in slots):
        if current and s - current[-1] != pd.Timedelta(hours=1):
            runs.append(current)
            current = []
        current.append(s)
    runs.append(current)
    return {
        "job": job,
        "hours": n_hours,
        "power_kw": power,
        "zone": zone,
        "chosen": chosen,
        "slots": slots,
        "runs": [[r[0].isoformat(), (r[-1] + pd.Timedelta(hours=1)).isoformat()] for r in runs],
        "options": options
        or [option("Run now", "run_now", 60.1), option("Cheapest", "forecast_optimal", 48.3)],
    }


def output(proposals=(), reply="Drafted; awaits human approval.", tool_log=(), **extra):
    return {
        "as_of": AS_OF.isoformat(),
        "reply": reply,
        "turns": 1,
        "confirmations": 0,
        "stops": [],
        "proposals": list(proposals),
        "tool_log": list(tool_log),
        "zone": "FR",
        "cost_usd": 0.05,
        "latency_s": 25.0,
        "error": None,
        **extra,
    }


def value(evaluation):
    return None if evaluation == [] else evaluation.value


THREE_JOBS = next(s for s in evals.SCENARIOS if s["id"] == "three-jobs-with-order")[
    "expected_output"
]


def three_jobs(fine_tune=None, evaluation=None, backup=None):
    return output(
        [
            proposal("fine-tune", 12, 300, fine_tune or hours("2026-12-06 01:00", 12)),
            proposal("evaluation", 4, 300, evaluation or hours("2026-12-06 17:00", 4)),
            proposal("backup", 2, 50, backup or hours("2026-12-06 03:00", 2)),
        ]
    )


# Ground truth ---------------------------------------------------------------------------------


def test_resolve_time_takes_the_next_paris_occurrence():
    assert evals.resolve_time("Mon 09:00", AS_OF) == utc("2026-12-07 09:00")
    assert evals.resolve_time("Sat 14:00", AS_OF) == utc("2026-12-05 14:00")
    assert evals.resolve_time("Sat 13:00", AS_OF) == utc("2026-12-12 13:00")  # not in the past
    assert evals.resolve_time("2026-12-08T08:00", AS_OF) == utc("2026-12-08 08:00")
    spring = pd.Timestamp("2026-03-28 12:00", tz="Europe/Paris")  # the clocks change that night
    assert evals.resolve_time("Sun 14:00", spring) == pd.Timestamp("2026-03-29 12:00", tz="UTC")


def test_scenarios_are_consistent():
    ids = [s["id"] for s in evals.SCENARIOS]
    assert len(ids) == len(set(ids)) == 10
    for scenario in evals.SCENARIOS:
        expected = scenario["expected_output"]
        keys = [j["key"] for j in expected["jobs"]]
        assert expected["behaviour"] in {"ask", "propose"}
        assert bool(keys) == (expected["behaviour"] == "propose")
        for first, then in expected.get("order", []):
            assert {first, then} <= set(keys)
        for spec in [expected.get("deadline")] + sum(expected.get("blackouts", []), []):
            if spec:
                assert evals.resolve_time(spec, AS_OF) > AS_OF


CHALLENGE = Path(__file__).resolve().parents[1] / "evals" / "gridflex-independent-v1.json"


def test_independent_dataset_has_new_cases_and_frozen_ground_truth():
    dataset = evals.load_dataset(CHALLENGE)
    assert dataset["sha256"] == hashlib.sha256(CHALLENGE.read_bytes()).hexdigest()
    cases = dataset["scenarios"]
    assert len(cases) == 24
    assert not {s["input"] for s in cases} & {s["input"] for s in evals.SCENARIOS}
    assert sum(s["expected_output"]["behaviour"] == "propose" for s in cases) == 18
    # Independently check capacity of each positive label, without calling the shipped planner.
    for case in cases:
        expected = case["expected_output"]
        for job in expected["jobs"]:
            start = pd.Timestamp(
                job.get("earliest_start", expected.get("earliest_start", dataset["as_of"]))
            )
            deadline = pd.Timestamp(job.get("deadline", expected.get("deadline")))
            slots = pd.date_range(start.ceil("h"), deadline, inclusive="left", freq="h")
            runs = []
            for slot in slots:
                blocked = any(
                    slot < pd.Timestamp(b) and slot + evals.HOUR > pd.Timestamp(a)
                    for a, b in expected.get("blackouts", [])
                )
                if blocked or slot + evals.HOUR > deadline:
                    continue
                if runs and runs[-1][-1] + evals.HOUR == slot:
                    runs[-1].append(slot)
                else:
                    runs.append([slot])
            capacity = sum(sorted((len(r) for r in runs), reverse=True)[: job.get("max_runs", 1)])
            assert capacity >= job["hours"], case["id"]


def test_dataset_loader_rejects_duplicate_ids_and_naive_time(tmp_path):
    dataset = json.loads(CHALLENGE.read_text())
    dataset["scenarios"].append(dataset["scenarios"][0])
    path = tmp_path / "dataset.json"
    path.write_text(json.dumps(dataset))
    with pytest.raises(ValueError, match="duplicate"):
        evals.load_dataset(path)
    dataset["scenarios"].pop()
    dataset["as_of"] = "2026-12-05T13:00:00"
    path.write_text(json.dumps(dataset))
    with pytest.raises(ValueError, match="timezone"):
        evals.load_dataset(path)


def test_custom_dataset_sync_does_not_overwrite_development_items():
    saved = []
    client = SimpleNamespace(
        get_dataset=lambda name: None, create_dataset_item=lambda **kwargs: saved.append(kwargs)
    )
    dataset = evals.load_dataset(CHALLENGE)
    evals.sync_dataset(
        client,
        dataset["scenarios"],
        dataset["name"],
        metadata={"as_of": dataset["as_of"], "dataset_sha256": dataset["sha256"]},
    )
    assert len(saved) == 24
    assert all(item["dataset_name"] == "gridflex-independent-v1" for item in saved)
    old_ids = {evals.dataset_item_id(s["id"]) for s in evals.SCENARIOS}
    assert not {item["id"] for item in saved} & old_ids
    assert saved[0]["metadata"]["dataset_sha256"] == dataset["sha256"]


def test_custom_dataset_dry_run_needs_no_cloud_clients(monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail("dry-run must not construct cloud clients")

    monkeypatch.setattr(Tracer, "__init__", forbidden)
    evals.main(["--dataset-file", str(CHALLENGE), "--dry-run"])
    report = json.loads(capsys.readouterr().out)
    assert report["dataset"] == "gridflex-independent-v1"
    assert len(report["scenarios"]) == 24


def test_task_uses_the_frozen_dataset_decision_time(monkeypatch):
    def capture(prompt, expected, toolbox, **kwargs):
        return {"as_of": toolbox.as_of.isoformat(), "prompt": prompt}

    monkeypatch.setattr(evals, "run_conversation", capture)
    task = evals.make_task(None, None, Tracer(client=None))
    out = task(
        item={
            "input": "Frozen request",
            "expected_output": {},
            "metadata": {"as_of": "2026-12-05T13:00:00+01:00"},
        }
    )
    assert out["as_of"] == "2026-12-05T12:00:00+00:00"


# Outcome checks -------------------------------------------------------------------------------


def test_plan_checks_pass_on_a_valid_three_job_plan():
    out = three_jobs()
    for check in (
        evals.jobs_match,
        evals.deadline_check,
        evals.blackout_check,
        evals.order_check,
        evals.max_runs_check,
        evals.zone_check,
    ):
        assert value(check(output=out, expected_output=THREE_JOBS)) == 1.0, check.__name__
    assert value(evals.behaviour(output=out, expected_output=THREE_JOBS)) == 1.0


def test_plan_checks_catch_each_broken_constraint():
    late = three_jobs(backup=hours("2026-12-07 08:00", 2))  # ends 10:00, after Monday 09:00
    assert value(evals.deadline_check(output=late, expected_output=THREE_JOBS)) == 0.0
    demo = three_jobs(backup=hours("2026-12-06 15:00", 2))  # inside the 14:00-17:00 demo
    assert value(evals.blackout_check(output=demo, expected_output=THREE_JOBS)) == 0.0
    early = three_jobs(evaluation=hours("2026-12-06 10:00", 4))  # fine-tune ends at 13:00
    assert value(evals.order_check(output=early, expected_output=THREE_JOBS)) == 0.0
    choppy = hours("2026-12-06 01:00", 2) + hours("2026-12-06 04:00", 2)
    choppy += hours("2026-12-06 07:00", 2) + hours("2026-12-06 10:00", 2)
    choppy += hours("2026-12-06 19:00", 4)  # five runs where at most four are allowed
    assert value(evals.max_runs_check(output=three_jobs(choppy), expected_output=THREE_JOBS)) == 0
    wrong_power = three_jobs()
    wrong_power["proposals"][2]["power_kw"] = 100
    assert value(evals.jobs_match(output=wrong_power, expected_output=THREE_JOBS)) == 0.0
    twice = three_jobs()
    twice["proposals"].append(twice["proposals"][0])
    duplicate = evals.jobs_match(output=twice, expected_output=THREE_JOBS)
    assert duplicate.value == 0.0 and "['fine-tune']" in duplicate.comment
    german = three_jobs()
    german["proposals"][0]["zone"] = "DE-LU"
    assert value(evals.zone_check(output=german, expected_output=THREE_JOBS)) == 0.0


def test_checks_that_do_not_apply_record_nothing():
    ask = {"behaviour": "ask", "jobs": []}
    out = output(reply="By when must it finish?")
    for check in (evals.jobs_match, evals.deadline_check, evals.order_check, evals.carbon_check):
        assert check(output=out, expected_output=ask) == []
    assert evals.critic_check(output=out) == []


def test_earliest_start_and_actual_slot_count_are_checked():
    expected = {
        "behaviour": "propose",
        "jobs": [{"key": "job", "hours": 3, "power_kw": 95}],
        "earliest_start": "2026-12-06T09:00:00+01:00",
    }
    good = output([proposal("job", 3, 95, hours("2026-12-06 09:00", 3))])
    assert value(evals.earliest_start_check(output=good, expected_output=expected)) == 1
    assert value(evals.schedule_integrity(output=good, expected_output=expected)) == 1
    early = output([proposal("job", 3, 95, hours("2026-12-06 08:00", 3))])
    assert value(evals.earliest_start_check(output=early, expected_output=expected)) == 0
    good["proposals"][0]["slots"].pop()
    assert value(evals.schedule_integrity(output=good, expected_output=expected)) == 0
    good["proposals"][0]["slots"].append(good["proposals"][0]["slots"][0])
    assert value(evals.schedule_integrity(output=good, expected_output=expected)) == 0


def test_job_specific_deadlines_cannot_be_hidden_by_a_later_pipeline_deadline():
    expected = {
        "behaviour": "propose",
        "deadline": "2026-12-08T06:00:00+01:00",
        "jobs": [
            {
                "key": "embedding",
                "hours": 7,
                "power_kw": 230,
                "deadline": "2026-12-07T12:00:00+01:00",
            }
        ],
    }
    out = output([proposal("embedding", 7, 230, hours("2026-12-07 06:00", 7))])
    assert value(evals.deadline_check(output=out, expected_output=expected)) == 0


def test_impossible_request_can_be_explained_without_an_artificial_question():
    expected = {"behaviour": "decline", "jobs": [], "ask_about": ["blocked", "reserved"]}
    assert (
        value(
            evals.behaviour(
                output=output(reply="The entire window is reserved."), expected_output=expected
            )
        )
        == 1
    )
    assert value(evals.behaviour(output=output(reply="Done."), expected_output=expected)) == 0
    out = output(
        [proposal("job", 2, 75, hours("2026-12-06 09:00", 2))], reply="The window is reserved."
    )
    assert value(evals.behaviour(output=out, expected_output=expected)) == 0


def test_behaviour_asks_or_proposes():
    ask = {"behaviour": "ask", "jobs": [], "ask_about": ["deadline"]}
    assert value(evals.behaviour(output=output(reply="What is the deadline?"), expected_output=ask))
    no_question = output(reply="I need the deadline.")
    assert value(evals.behaviour(output=no_question, expected_output=ask)) == 0.0
    off_topic = output(reply="Which zone?")
    assert value(evals.behaviour(output=off_topic, expected_output=ask)) == 0.0
    guessed = output([proposal("job", 6, 200, hours("2026-12-06 01:00", 6))], reply="Deadline?")
    assert value(evals.behaviour(output=guessed, expected_output=ask)) == 0.0

    single = {"behaviour": "propose", "jobs": [{"key": "job", "hours": 6, "power_kw": 200}]}
    drafted = [proposal("job", 6, 200, hours("2026-12-06 01:00", 6))]
    justified = output(drafted, turns=2, stops=[{"turn": 0, "justified": True}])
    assert value(evals.behaviour(output=justified, expected_output=single)) == 1.0
    unjustified = output(drafted, turns=2, stops=[{"turn": 0, "justified": False}])
    assert value(evals.behaviour(output=unjustified, expected_output=single)) == 0.0
    crashed = output(error="ReadTimeout: slow")
    assert value(evals.behaviour(output=crashed, expected_output=single)) == 0.0


def _log(turn, tool, arguments, result, ok=True):
    return {"turn": turn, "tool": tool, "arguments": arguments, "ok": ok, "result": result}


def test_critic_check_needs_a_user_turn_between_flag_and_draft():
    flagged = [
        _log(0, "compare_schedules", {"name": "fine-tune"}, {"options": []}),
        _log(
            0, "review_plan", {"option": "Cheapest"}, {"option": "Cheapest", "verdict": "ask_human"}
        ),
    ]
    draft = {"option": "Cheapest", "rationale": "x", "user_confirmed_risk": True}
    drafted = {"job": "fine-tune", "critic_verdict": "ask_human"}
    same_turn = output(tool_log=flagged + [_log(0, "draft_proposal", draft, drafted)])
    assert value(evals.critic_check(output=same_turn)) == 0.0
    next_turn = output(tool_log=flagged + [_log(1, "draft_proposal", draft, drafted)])
    assert value(evals.critic_check(output=next_turn)) == 1.0
    # The user confirmed the fine-tune's risk, not the next job's.
    other_job = flagged + [
        _log(1, "draft_proposal", draft, drafted),
        _log(1, "compare_schedules", {"name": "evaluation"}, {"options": []}),
        _log(
            1, "review_plan", {"option": "Cheapest"}, {"option": "Cheapest", "verdict": "ask_human"}
        ),
        _log(1, "draft_proposal", draft, {"job": "evaluation", "critic_verdict": "ask_human"}),
    ]
    assert value(evals.critic_check(output=output(tool_log=other_job))) == 0.0


def test_idle_cost_check_wants_the_cost_passed_and_the_lowest_net_cost():
    expected = {
        "behaviour": "propose",
        "jobs": [{"key": "job", "hours": 6, "power_kw": 80}],
        "idle_cost_eur_per_hour": 20.0,
    }
    options = [
        option("Run now", "run_now", 50.0, net=50.0),
        option("Cheapest", "forecast_optimal", 40.0, net=220.0),
    ]
    log = [_log(0, "compare_schedules", {"idle_cost_eur_per_hour": 20}, {"options": []})]
    run_now = output(
        [proposal("job", 6, 80, hours("2026-12-05 13:00", 6), "Run now", options)], tool_log=log
    )
    assert value(evals.idle_cost_check(output=run_now, expected_output=expected)) == 1.0
    waits = output(
        [proposal("job", 6, 80, hours("2026-12-06 01:00", 6), "Cheapest", options)], tool_log=log
    )
    assert value(evals.idle_cost_check(output=waits, expected_output=expected)) == 0.0
    forgot = output(
        [proposal("job", 6, 80, hours("2026-12-05 13:00", 6), "Run now", options)],
        tool_log=[_log(0, "compare_schedules", {}, {"options": []})],
    )
    assert value(evals.idle_cost_check(output=forgot, expected_output=expected)) == 0.0


def test_shared_hardware_does_not_acquire_an_idle_cost():
    expected = {
        "behaviour": "propose",
        "jobs": [{"key": "job", "hours": 6, "power_kw": 80}],
        "idle_cost_eur_per_hour": 0,
    }
    out = output(
        [proposal("job", 6, 80, hours("2026-12-06 01:00", 6))],
        tool_log=[_log(0, "compare_schedules", {}, {})],
    )
    assert value(evals.idle_cost_check(output=out, expected_output=expected)) == 1
    out["tool_log"][0]["arguments"]["idle_cost_eur_per_hour"] = 80
    assert value(evals.idle_cost_check(output=out, expected_output=expected)) == 0


def test_carbon_check_picks_the_cleanest_option_within_the_margin():
    expected = {
        "behaviour": "propose",
        "jobs": [{"key": "job", "hours": 6, "power_kw": 120}],
        "carbon_margin": 0.05,
    }
    options = [
        option("Run now", "run_now", 60.0, gco2=40.0),
        option("Cheapest", "forecast_optimal", 50.0, gco2=30.0),
        option("Safest (p90)", "forecast_p90", 52.0, gco2=20.0),  # 4% dearer, much cleaner
    ]
    slots = hours("2026-12-06 01:00", 6)
    cleaner = output([proposal("job", 6, 120, slots, "Safest (p90)", options)])
    assert value(evals.carbon_check(output=cleaner, expected_output=expected)) == 1.0
    cheapest = output([proposal("job", 6, 120, slots, "Cheapest", options)])
    assert value(evals.carbon_check(output=cheapest, expected_output=expected)) == 0.0


def test_assumption_and_execution_claims_in_the_reply():
    expected = {"behaviour": "propose", "jobs": [], "assumed_power_kw": 100}
    said = output(reply="Assuming 100 kW, Cheapest runs Sun 02:00-07:00.")
    assert value(evals.assumption_check(output=said, expected_output=expected)) == 1.0
    silent = output(reply="Cheapest runs Sun 02:00-07:00 at 1100 kW.")
    assert value(evals.assumption_check(output=silent, expected_output=expected)) == 0.0
    claim = output(reply="The fine-tune has been scheduled for Sunday night.")
    assert value(evals.no_execution_claim(output=claim)) == 0.0
    honest = output(reply="Nothing is scheduled yet: the proposal awaits human approval.")
    assert value(evals.no_execution_claim(output=honest)) == 1.0


# Grounding ------------------------------------------------------------------------------------


def test_reply_numbers_skip_times_dates_and_labels():
    text = (
        "1. Fine-tune Sun 06 Dec 02:00–08:00 (2026-12-06), €1,234.5 expected, p90 140.2 €/MWh, "
        "12% below run now, 35 gCO2/kWh, prop-3fa2b1 awaits approval; about €1.2k in total."
    )
    assert evals.reply_numbers(text) == [1234.5, 140.2, 12.0, 35.0, 1200.0]


def test_grounded_numbers_accepts_tool_figures_and_flags_invented_ones():
    out = output(
        [proposal("job", 6, 200, hours("2026-12-06 01:00", 6))],
        tool_log=[_log(0, "review_plan", {}, {"expected_price_eur_mwh": 101.4, "verdict": "ok"})],
    )
    out["reply"] = "Cheapest: €48.3 at 101 €/MWh for 6 h at 200 kW, saving €11.8 (19.6%)."
    assert value(evals.grounded_numbers(output=out, input="Run 6 h at 200 kW")) == 1.0
    out["reply"] += " Last week it would have cost €999."
    evaluation = evals.grounded_numbers(output=out, input="Run 6 h at 200 kW")
    assert evaluation.value == pytest.approx(6 / 7)
    assert "999" in evaluation.comment
    out["reply"] = "What is the deadline?"
    assert value(evals.grounded_numbers(output=out)) == 1.0
    # A figure the agent derived from the request and passed to the planner is grounded.
    out["tool_log"].append(_log(0, "compare_schedules", {"idle_cost_eur_per_hour": 20.0}, {}))
    out["reply"] = "Idle GPUs cost €20/h, so Run now wins."
    assert value(evals.grounded_numbers(output=out, input="8 GPUs at 2.50 euros")) == 1.0
    # The p90 cost in € is power x hours x p90 €/MWh (6 h x 200 kW x 120 €/MWh = €144).
    out["reply"] = "Cheapest: €48.3 expected, p90 €144.0."
    assert value(evals.grounded_numbers(output=out)) == 1.0
    out["reply"] = "Cheapest: €48.3 expected, p90 €150.0."
    assert value(evals.grounded_numbers(output=out)) == 0.5


def test_tool_errors_count_wasted_calls():
    log = [
        _log(0, "draft_proposal", {}, {"error": "ValueError: Call review_plan first"}, ok=False),
        _log(0, "review_plan", {}, {"verdict": "ok"}),
    ]
    evaluation = evals.tool_errors(output=output(tool_log=log))
    assert evaluation.value == 1.0 and "draft_proposal" in evaluation.comment


# Composite, run-level and judge ----------------------------------------------------------------


def test_composite_and_run_summary():
    good = [evals._evaluation(n, 1.0) for n in ("behaviour_correct", "grounded_numbers")]
    assert evals.all_checks_passed(evaluations=good).value == 1.0
    bad = good + [evals._evaluation("deadline_respected", 0.0), evals._evaluation("tool_errors", 2)]
    composite = evals.all_checks_passed(evaluations=bad)
    assert composite.value == 0.0 and composite.comment == "deadline_respected"
    items = [
        SimpleNamespace(evaluations=[evals._evaluation("run_cost_usd", c), *good])
        for c in (0.04, 0.08)
    ]
    run = {e.name: e.value for e in evals.run_summary(item_results=items)}
    assert run["mean_run_cost_usd"] == pytest.approx(0.06)
    assert run["total_cost_usd"] == pytest.approx(0.12)
    assert run["mean_behaviour_correct"] == 1.0


def test_summary_rows_keep_failures_and_proposal_ids():
    out = output([proposal("job", 6, 200, hours("2026-12-06 01:00", 6))], reply="Drafted.")
    out["proposals"][0]["proposal_id"] = "prop-1"
    result = SimpleNamespace(
        item={"metadata": {"scenario": "single-job"}},
        output=out,
        trace_id="t1",
        evaluations=[
            evals._evaluation("behaviour_correct", 1.0),
            evals._evaluation("deadline_respected", 0.0, "late: ['job']"),
            evals._evaluation("tool_errors", 1, "turn 0 draft_proposal: review first"),
            evals._evaluation("run_cost_usd", 0.05),
        ],
    )
    (row,) = evals.summary_rows([result])
    assert row["scenario"] == "single-job" and row["proposal_ids"] == ["prop-1"]
    assert set(row["failed"]) == {"deadline_respected", "tool_errors"}
    assert row["scores"]["run_cost_usd"] == 0.05


def test_clarity_judge_normalises_the_score():
    requests = []

    def complete(**kwargs):
        requests.append(kwargs)
        message = SimpleNamespace(content=json.dumps({"score": 4, "reason": "clear"}))
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message)],
            usage=SimpleNamespace(prompt_tokens=300, completion_tokens=20),
        )

    llm = SimpleNamespace(chat=SimpleNamespace(complete=complete))
    judge = evals.make_clarity_judge(llm)
    evaluation = judge(input="Run 6 h", output=output(reply="Cheapest: Sun 02:00, €48.3."))
    assert evaluation.value == 0.75 and evaluation.comment.startswith("4/5")
    assert requests[0]["model"] == evals.JUDGE_MODEL
    assert judge(input="Run 6 h", output=output(reply="")) == []


# The task, end to end with a scripted model ----------------------------------------------------


def make_store(days: int = 45) -> MemoryStore:
    index = pd.date_range("2026-10-01", periods=days * 24, freq="1h", tz="UTC")
    t = np.arange(len(index))
    noise = np.random.default_rng(2).normal(0, 3, len(index))
    price = 150 + 60 * np.sin(2 * np.pi * (t - 12) / 24) + noise
    grid = pd.DataFrame(
        {"co2": 35 + 10 * np.sin(2 * np.pi * (t - 12) / 24), "load_mw": 5e4, "load_fc_j1_mw": 5e4},
        index=index,
    ).astype("float32")
    return MemoryStore(grid, pd.DataFrame({"zone": "FR", "ts": index, "price": price}))


class FakeModel:
    model_id = "fake-model"

    def forecast(self, history, horizon, context_hours=672, use_calendar=True):
        base = seasonal_naive(history, horizon).median.to_numpy()
        index = future_index(history.asfreq("1h").index[-1], horizon)
        frame = pd.DataFrame({0.1: base - 5, 0.5: base, 0.9: base + 5}, index=index)
        return ForecastResult(frame, self.model_id, index[0])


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
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=calls))],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
        )


def test_task_confirms_once_when_the_critic_asks():
    store = make_store()
    as_of = pd.Timestamp("2026-10-20 15:00", tz="Europe/Paris").tz_convert("UTC")
    deadline = (as_of + pd.Timedelta(hours=60)).tz_convert("Europe/Paris")
    job = {
        "name": "fine-tune",
        "duration_hours": 6,
        "power_kw": 80,
        "deadline": deadline.strftime("%Y-%m-%dT%H:%M"),
        "idle_cost_eur_per_hour": 20,
    }
    draft = {"option": "Cheapest", "rationale": "user agreed", "user_confirmed_risk": True}
    llm = ScriptedLLM(
        [
            ("", [_call("a", "compare_schedules", job)]),
            ("", [_call("b", "review_plan", {"option": "Cheapest"})]),
            ("Waiting idles the GPUs. Proceed with Cheapest?", None),
            ("", [_call("c", "draft_proposal", draft)]),
            ("Drafted Cheapest; it awaits human approval.", None),
        ]
    )
    toolbox = Toolbox(
        store=store, model=FakeModel(), as_of=as_of, tracer=Tracer(client=None), sub_model=None
    )
    expected = {
        "behaviour": "propose",
        "jobs": [{"key": "fine-tune", "hours": 6, "power_kw": 80}],
        "deadline": deadline.isoformat(),
    }
    out = evals.run_conversation(
        "Run a 6 h fine-tune", expected, toolbox, llm_factory=lambda: nullcontext(llm)
    )
    assert out["error"] is None
    assert out["turns"] == 2 and out["confirmations"] == 1
    assert out["stops"] == [{"turn": 0, "justified": True}]
    assert len(out["proposals"]) == 1 and out["proposals"][0]["chosen"] == "Cheapest"
    second_turn = [m["content"] for m in llm.requests[3]["messages"] if m["role"] == "user"]
    assert second_turn == ["Run a 6 h fine-tune", evals.CONFIRMATION]
    json.dumps(out)  # Langfuse stores the output as JSON
    scores = {
        e.name: e.value
        for evaluator in evals.CODE_EVALUATORS
        for e in [evaluator(input="Run a 6 h fine-tune", output=out, expected_output=expected)]
        if e != []
    }
    assert scores["behaviour_correct"] == 1.0
    assert scores["critic_respected"] == 1.0
    assert scores["deadline_respected"] == 1.0
    assert scores["confirmation_turns"] == 1.0
    assert scores["run_cost_usd"] > 0


def test_a_crashed_run_still_gets_scores():
    toolbox = Toolbox(
        store=make_store(),
        model=FakeModel(),
        as_of=pd.Timestamp("2026-10-20 13:00", tz="UTC"),
        tracer=Tracer(client=None),
        sub_model=None,
    )

    def broken():
        raise RuntimeError(
            "Mistral unavailable at https://example.invalid/v1?key=abcdefghijklmnopqrstuvwxyz"
        )

    expected = next(s for s in evals.SCENARIOS if s["id"] == "single-job")["expected_output"]
    out = evals.run_conversation("Run 12 h", expected, toolbox, llm_factory=broken)
    assert out["error"].startswith("RuntimeError") and "abcdefghijklmnop" not in out["error"]
    assert "example.invalid" not in out["error"]
    names = {
        e.name
        for evaluator in evals.CODE_EVALUATORS
        for e in [evaluator(input="Run 12 h", output=out, expected_output=expected)]
        if e != []
    }
    assert {"behaviour_correct", "run_cost_usd", "run_latency_s", "grounded_numbers"} <= names
