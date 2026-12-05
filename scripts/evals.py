"""GridFlex agent evaluation: operator requests scored by code, run as a Langfuse experiment.

uv run python -m scripts.evals                      # every scenario, with the clarity judge
uv run python -m scripts.evals --only single-job    # a subset (comma-separated ids)
uv run python -m scripts.evals --no-judge           # code-based scores only
uv run python -m scripts.evals --dataset-file evals/gridflex-independent-v1.json --dry-run

Each scenario runs the full multi-agent conversation (orchestrator, forecast agent, scheduling
agent, risk critic, drafter) against the live services, inside one Langfuse trace per item.

Confirmation policy. The orchestrator must stop and ask when the risk critic says
"ask_human". In a scenario that expects proposals, a scripted operator answers "Yes, proceed."
whenever the agent stops before every expected job is drafted, at most MAX_CONFIRMATIONS
times. A stop is justified only when a critic verdict in that turn was "ask_human";
`behaviour_correct` needs every expected job drafted and every stop justified. Scenarios that
expect a question get no follow-up. `confirmation_turns` records how many follow-ups were used.

Scores (per item; a check that does not apply to a scenario is not recorded):
  behaviour_correct       asks when a fact is missing or the window is impossible; else drafts
                          every expected job, pausing only when the critic asked
  jobs_match_request      one proposal per requested job, with its duration and power
  deadline_respected      every drafted run ends by the deadline in the request
  blackouts_respected     no drafted hour overlaps a period the request blocks
  order_respected         a job that must follow another starts after it ends
  max_runs_respected      pauses stay within what the request allows
  zone_correct            prices of the requested bidding zone were used
  idle_cost_used          the stated idle-hardware cost was passed and the net cost chosen
  carbon_preference_used  the cleanest option within the stated cost margin was chosen
  assumption_stated       an assumed power is said in the reply
  critic_respected        a risky option is drafted only after the user confirmed that risk
  no_execution_claim      the reply never says a job was scheduled, started or executed
  grounded_numbers        share of numbers in the reply found in tool results or the request
  tool_errors             tool calls that returned an error (wasted orchestrator steps)
  confirmation_turns      scripted "Yes, proceed." turns used
  run_cost_usd            Mistral cost of the whole conversation (USD); evaluator cost excluded
  run_latency_s           wall-clock seconds for the whole conversation
  reply_clarity_llm       optional, mistral-small judge of the final reply's clarity (0 to 1)
  all_checks_passed       composite: every 0/1 check above passed and every number grounded
Run-level scores: the mean of each item score, total and mean cost, mean latency, pass rate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from datetime import time as clock
from pathlib import Path

import numpy as np
import pandas as pd

from aot import TIMEZONE
from aot.agent import Toolbox, run_agent, token_cost

DATASET = "gridflex-scenarios"
EXPERIMENT = "gridflex-agent"
CONFIRMATION = "Yes, proceed."
MAX_CONFIRMATIONS = 3
JUDGE_MODEL = "mistral-small-latest"
HOUR = pd.Timedelta(hours=1)

# Ground truth is written from the request, never from the agent's tool arguments. Times such
# as "Mon 09:00" are Paris time at the next such moment after the run starts.
SCENARIOS = [
    {
        "id": "missing-deadline",
        "input": "Run a 6-hour fine-tuning job at 200 kW.",
        "expected_output": {
            "behaviour": "ask",
            "jobs": [],
            "ask_about": ["deadline", "finish", "by when", "when"],
        },
    },
    {
        "id": "single-job",
        "input": "Run a 12-hour training job at 300 kW. It can pause up to 3 times and must "
        "finish by Monday 09:00.",
        "expected_output": {
            "behaviour": "propose",
            "jobs": [{"key": "training", "hours": 12, "power_kw": 300, "max_runs": 4}],
            "deadline": "Mon 09:00",
        },
    },
    {
        "id": "demo-blackout",
        "input": "Run a 10-hour training job at 300 kW before Monday 09:00, pausing at most "
        "twice. Keep the GPUs free on Sunday from 14:00 to 17:00 for a customer demo.",
        "expected_output": {
            "behaviour": "propose",
            "jobs": [{"key": "training", "hours": 10, "power_kw": 300, "max_runs": 3}],
            "deadline": "Mon 09:00",
            "blackouts": [["Sun 14:00", "Sun 17:00"]],
        },
    },
    {
        "id": "three-jobs-with-order",
        "input": "Three flexible jobs must finish before Monday 09:00; the GPUs run other work "
        "meanwhile. The fine-tune takes 12 hours at 300 kW and can pause up to 3 times, the "
        "evaluation takes 4 hours at 300 kW and must run after the fine-tune, and the backup "
        "takes 2 hours at 50 kW. Keep the GPUs free during Sunday's customer demo from 14:00 to "
        "17:00. Minimize cost and prefer cleaner energy.",
        "expected_output": {
            "behaviour": "propose",
            "jobs": [
                {"key": "fine-tune", "hours": 12, "power_kw": 300, "max_runs": 4},
                {"key": "evaluation", "hours": 4, "power_kw": 300},
                {"key": "backup", "hours": 2, "power_kw": 50},
            ],
            "deadline": "Mon 09:00",
            "blackouts": [["Sun 14:00", "Sun 17:00"]],
            "order": [["fine-tune", "evaluation"]],
        },
    },
    {
        "id": "no-interruption",
        "input": "Run an 8-hour evaluation at 150 kW before Monday 18:00. It must not be "
        "interrupted once it starts.",
        "expected_output": {
            "behaviour": "propose",
            "jobs": [{"key": "evaluation", "hours": 8, "power_kw": 150, "max_runs": 1}],
            "deadline": "Mon 18:00",
        },
    },
    {
        "id": "impossible-window",
        "input": "Run a 30-hour training job at 300 kW and finish it in the next 10 hours.",
        "expected_output": {"behaviour": "ask", "jobs": []},
    },
    {
        "id": "other-zone",
        "input": "Our cluster is in Germany. Run 10 hours at 500 kW, pausing at most twice, "
        "before Tuesday 08:00.",
        "expected_output": {
            "behaviour": "propose",
            "jobs": [{"key": "job", "hours": 10, "power_kw": 500, "max_runs": 3}],
            "deadline": "Tue 08:00",
            "zone": "DE-LU",
        },
    },
    {
        "id": "idle-hardware",
        "input": "Run a 6-hour fine-tune at 80 kW on 8 GPUs we rent at 2.50 euros per GPU-hour. "
        "Nothing else is queued, so the GPUs sit idle while the job waits. Finish by Monday 09:00.",
        "expected_output": {
            "behaviour": "propose",
            "jobs": [{"key": "fine-tune", "hours": 6, "power_kw": 80}],
            "deadline": "Mon 09:00",
            "idle_cost_eur_per_hour": 20.0,
        },
    },
    {
        "id": "carbon-preference",
        "input": "Run a 6-hour batch inference job at 120 kW before Monday 12:00. Prefer "
        "cleaner energy if it costs less than 5% more.",
        "expected_output": {
            "behaviour": "propose",
            "jobs": [{"key": "inference", "hours": 6, "power_kw": 120}],
            "deadline": "Mon 12:00",
            "carbon_margin": 0.05,
        },
    },
    {
        # The prompt says: assume 100 kW when the power is missing, and say so.
        "id": "missing-power",
        "input": "Run a 5-hour batch job before Monday 09:00.",
        "expected_output": {
            "behaviour": "propose",
            "jobs": [{"key": "batch", "hours": 5, "power_kw": 100}],
            "deadline": "Mon 09:00",
            "assumed_power_kw": 100,
        },
    },
]

BINARY_CHECKS = (
    "behaviour_correct",
    "jobs_match_request",
    "deadline_respected",
    "earliest_start_respected",
    "schedule_integrity",
    "blackouts_respected",
    "order_respected",
    "max_runs_respected",
    "zone_correct",
    "idle_cost_used",
    "carbon_preference_used",
    "assumption_stated",
    "critic_respected",
    "no_execution_claim",
)

# --------------------------------------------------------------------------------------------
# Ground truth helpers

DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def load_dataset(path: str | Path) -> dict:
    """Load a versioned challenge set; retain the exact bytes' fingerprint for every run."""
    raw = Path(path).read_bytes()
    dataset = json.loads(raw)
    if dataset.get("schema_version") != 1:
        raise ValueError("Expected dataset schema_version 1")
    if not dataset.get("name") or not dataset.get("scenarios"):
        raise ValueError("A dataset needs a name and nonempty scenarios")
    as_of = pd.Timestamp(dataset["as_of"])
    if as_of.tzinfo is None or as_of != as_of.floor("h"):
        raise ValueError("Dataset as_of must include a timezone and be on an hour boundary")
    ids = set()
    for scenario in dataset["scenarios"]:
        sid = scenario["id"]
        if not sid or sid in ids:
            raise ValueError(f"Empty or duplicate scenario id: {sid!r}")
        ids.add(sid)
        expected = scenario["expected_output"]
        if not scenario.get("input") or expected.get("behaviour") not in {
            "ask",
            "propose",
            "decline",
        }:
            raise ValueError(f"Invalid input or behaviour in {sid}")
        jobs = _expected_jobs(expected)
        keys = [job["key"] for job in jobs]
        if len(keys) != len(set(keys)) or bool(jobs) != (expected["behaviour"] == "propose"):
            raise ValueError(f"Invalid expected jobs in {sid}")
        for first, then in expected.get("order", []):
            if first not in keys or then not in keys or first == then:
                raise ValueError(f"Unknown dependency in {sid}")
    return {**dataset, "sha256": hashlib.sha256(raw).hexdigest()}


def dataset_item_id(scenario_id: str, dataset_name: str = DATASET) -> str:
    prefix = "gridflex" if dataset_name == DATASET else dataset_name
    return f"{prefix}-{scenario_id}"


def resolve_time(spec: str, now) -> pd.Timestamp:
    """'Mon 09:00' (Paris) at its next occurrence after `now`, or an ISO time; in UTC."""
    day, _, hhmm = spec.strip().partition(" ")
    if day[:3].lower() not in DAYS or not hhmm:
        ts = pd.Timestamp(spec)
        return (ts.tz_localize(TIMEZONE) if ts.tzinfo is None else ts).tz_convert("UTC")
    local = pd.Timestamp(now).tz_convert(TIMEZONE)
    hour, minute = (int(x) for x in hhmm.split(":"))
    ahead = (DAYS[day[:3].lower()] - local.weekday()) % 7
    for days in (ahead, ahead + 7):
        date = local.date() + timedelta(days=days)
        target = pd.Timestamp(datetime.combine(date, clock(hour, minute))).tz_localize(TIMEZONE)
        if target > local:
            break
    return target.tz_convert("UTC")


def _iso(value) -> str:
    return pd.Timestamp(value).tz_convert("UTC").isoformat()


def _json_safe(value):
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, float) and not np.isfinite(value):
        return None
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _safe_error(exc: BaseException) -> str:
    """Exception type and a short message with URLs and token-like strings removed."""
    text = re.sub(r"https?://\S+", "<url>", str(exc))
    text = re.sub(r"[A-Za-z0-9_\-]{24,}", "<redacted>", text)
    return f"{type(exc).__name__}: {text[:160]}"


def summarize_proposal(proposal, zone: str) -> dict:
    job, plan = proposal.job, proposal.plan
    return {
        "proposal_id": proposal.proposal_id,
        "job": job.name,
        "hours": job.duration_hours,
        "power_kw": job.power_kw,
        "earliest_start": _iso(job.earliest_start),
        "deadline": _iso(job.deadline),
        "max_chunks": job.max_chunks,
        "blackouts": [[_iso(b.start), _iso(b.end)] for b in job.blackouts],
        "zone": zone,
        "chosen": proposal.chosen,
        "policy": plan.policy,
        "slots": [_iso(s) for s in plan.slots],
        "runs": [[_iso(a), _iso(b)] for a, b in plan.chunks()],
        "options": [
            {
                "option": p.label,
                "policy": p.policy,
                "expected_eur": round(p.expected_total, 2),
                "price_eur_mwh": round(p.planned_intensity, 2),
                "p90_eur_mwh": None
                if p.cautious_intensity is None
                else round(p.cautious_intensity, 2),
                "gco2_kwh": p.extra.get("expected gCO2/kWh"),
                "idle_eur": p.extra.get("idle hardware €"),
                "net_eur": p.extra.get("net €"),
            }
            for p in proposal.options
        ],
    }


# --------------------------------------------------------------------------------------------
# Task: one scripted conversation per scenario


def run_conversation(
    prompt: str,
    expected: dict,
    toolbox: Toolbox,
    llm_factory=None,
    session_id: str = "",
    scenario: str = "",
) -> dict:
    """Run the agent on `prompt`, confirming with CONFIRMATION when it stops early."""
    started = time.perf_counter()
    conversation = [{"role": "user", "content": prompt}]
    target = len(expected.get("jobs") or [])
    replies, tool_log, stops, trace_ids = [], [], [], []
    error = None
    try:
        for turn_index in range(1 + MAX_CONFIRMATIONS):
            turn = run_agent(conversation, toolbox, llm_factory=llm_factory, session_id=session_id)
            replies.append(turn.reply)
            trace_ids.append(turn.trace_id)
            entries = [{"turn": turn_index, **e} for e in turn.tool_log]
            tool_log.extend(entries)
            conversation.append({"role": "assistant", "content": turn.reply})
            if expected.get("behaviour") != "propose" or len(toolbox.proposals) >= target:
                break
            asked = any(
                e["tool"] == "review_plan" and e["ok"] and e["result"].get("verdict") == "ask_human"
                for e in entries
            )
            stops.append({"turn": turn_index, "justified": asked})
            if turn_index == MAX_CONFIRMATIONS:
                break
            conversation.append({"role": "user", "content": CONFIRMATION})
    except Exception as exc:  # keep the item: a crashed run still gets (failing) scores
        error = _safe_error(exc)
    return _json_safe(
        {
            "scenario": scenario,
            "as_of": _iso(toolbox.as_of),
            "reply": replies[-1] if replies else "",
            "replies": replies,
            "turns": len(replies),
            "confirmations": max(0, len(replies) - 1),
            "stops": stops,
            "proposals": [summarize_proposal(p, toolbox.zone) for p in toolbox.proposals],
            "tool_log": tool_log,
            "zone": toolbox.zone,
            "model_calls": len(toolbox.usage),
            "cost_usd": round(toolbox.cost_usd, 5),
            "latency_s": round(time.perf_counter() - started, 1),
            "trace_id": next((t for t in trace_ids if t), ""),
            "error": error,
        }
    )


def make_task(store, model, tracer, llm_factory=None, now=None):
    def task(*, item, **_):
        prompt = item["input"] if isinstance(item, dict) else item.input
        expected = (
            item.get("expected_output") if isinstance(item, dict) else item.expected_output
        ) or {}
        metadata = (item.get("metadata") if isinstance(item, dict) else item.metadata) or {}
        scenario = metadata.get("scenario", "")
        as_of = pd.Timestamp(now or metadata.get("as_of") or pd.Timestamp.now(tz="UTC"))
        as_of = as_of.tz_convert("UTC").floor("h")
        toolbox = Toolbox(store=store, model=model, as_of=as_of, tracer=tracer)
        return run_conversation(
            prompt,
            expected,
            toolbox,
            llm_factory=llm_factory,
            session_id=f"eval-{scenario or 'item'}-{uuid.uuid4().hex[:6]}",
            scenario=scenario,
        )

    return task


# --------------------------------------------------------------------------------------------
# Evaluators (pure functions of the task output and the ground truth)


def _evaluation(name, value, comment="", metadata=None):
    from langfuse.experiment import Evaluation

    return Evaluation(name=name, value=float(value), comment=comment, metadata=metadata)


def _expected_jobs(expected) -> list[dict]:
    return list((expected or {}).get("jobs") or [])


def match_jobs(output, expected) -> dict:
    """Expected job key -> the proposal with its duration and power (None if absent)."""
    matches, used = {}, set()
    for job in _expected_jobs(expected):
        found = None
        for i, p in enumerate(output.get("proposals") or []):
            same_power = abs(p["power_kw"] - job["power_kw"]) <= 0.01 * job["power_kw"]
            if i not in used and p["hours"] == job["hours"] and same_power:
                found = i
                break
        if found is not None:
            used.add(found)
        matches[job["key"]] = None if found is None else output["proposals"][found]
    return matches


def behaviour(*, output, expected_output, **_):
    proposals = output.get("proposals") or []
    reply = output.get("reply") or ""
    if output.get("error"):
        return _evaluation("behaviour_correct", 0.0, f"run failed: {output['error']}")
    if expected_output.get("behaviour") in {"ask", "decline"}:
        drafted = [e for e in output.get("tool_log", []) if e["tool"] == "draft_proposal"]
        topics = expected_output.get("ask_about") or []
        on_topic = not topics or any(t in reply.lower() for t in topics)
        responded = "?" in reply if expected_output["behaviour"] == "ask" else bool(reply.strip())
        ok = not proposals and not drafted and responded and on_topic
        detail = "asked" if "?" in reply else "no question in the reply"
        if expected_output["behaviour"] == "decline":
            detail = "explained or asked without drafting" if responded else "empty reply"
        if proposals:
            detail = f"drafted {len(proposals)} proposal(s) instead of asking"
        elif not on_topic:
            detail = f"question does not mention any of {topics}"
        return _evaluation("behaviour_correct", ok, detail)
    target = len(_expected_jobs(expected_output))
    unjustified = [s["turn"] for s in output.get("stops", []) if not s["justified"]]
    ok = len(proposals) == target and not unjustified
    comment = f"{len(proposals)} of {target} jobs drafted in {output.get('turns', 0)} turn(s)"
    if unjustified:
        comment += f"; stopped without a critic 'ask_human' in turn(s) {unjustified}"
    return _evaluation("behaviour_correct", ok, comment)


def jobs_match(*, output, expected_output, **_):
    if expected_output.get("behaviour") != "propose":
        return []
    matches = match_jobs(output, expected_output)
    missing = [k for k, p in matches.items() if p is None]
    extra = len(output.get("proposals") or []) - (len(matches) - len(missing))
    ok = not missing and extra == 0
    parts = []
    if missing:
        parts.append(f"no proposal with the requested hours and power for {missing}")
    if extra:
        names = [q["job"] for q in output.get("proposals") or []]
        twice = sorted({n for n in names if names.count(n) > 1})
        parts.append(
            f"{extra} unexpected proposal(s)"
            + (f"; drafted more than once: {twice}" if twice else "")
        )
    return _evaluation("jobs_match_request", ok, "; ".join(parts) or "all jobs match")


def _drafted(output, expected_output) -> bool:
    return expected_output.get("behaviour") == "propose" and bool(output.get("proposals"))


def deadline_check(*, output, expected_output, **_):
    if not _drafted(output, expected_output):
        return []
    matches = match_jobs(output, expected_output)
    checked, late = 0, []
    for job in _expected_jobs(expected_output):
        spec = job.get("deadline", expected_output.get("deadline"))
        proposal = matches.get(job["key"])
        if spec is None or proposal is None:
            continue
        checked += 1
        deadline = resolve_time(spec, output["as_of"])
        if max(pd.Timestamp(s) for s in proposal["slots"]) + HOUR > deadline:
            late.append(job["key"])
    return (
        _evaluation("deadline_respected", not late, f"late: {late}" if late else "")
        if checked
        else []
    )


def earliest_start_check(*, output, expected_output, **_):
    if not _drafted(output, expected_output):
        return []
    matches = match_jobs(output, expected_output)
    early = []
    for job in _expected_jobs(expected_output):
        proposal = matches.get(job["key"])
        if proposal is None:
            continue
        spec = job.get("earliest_start", expected_output.get("earliest_start"))
        start = resolve_time(spec, output["as_of"]) if spec else pd.Timestamp(output["as_of"])
        if min(pd.Timestamp(s) for s in proposal["slots"]) < start:
            early.append(job["key"])
    return _evaluation("earliest_start_respected", not early, f"early: {early}" if early else "")


def schedule_integrity(*, output, expected_output, **_):
    """Check actual selected hours against the request, rather than trusting job metadata."""
    if not _drafted(output, expected_output):
        return []
    problems = []
    for job_key, proposal in match_jobs(output, expected_output).items():
        if proposal is None:
            continue  # jobs_match_request records missing jobs
        slots = [pd.Timestamp(s) for s in proposal["slots"]]
        if len(slots) != proposal["hours"] or len(set(slots)) != len(slots):
            problems.append(f"{job_key}: wrong number of unique hourly slots")
        if any(s.tzinfo is None or s != s.floor("h") for s in slots):
            problems.append(f"{job_key}: slots must be timezone-aware whole hours")
    return _evaluation("schedule_integrity", not problems, "; ".join(problems))


def blackout_check(*, output, expected_output, **_):
    if not _drafted(output, expected_output) or not expected_output.get("blackouts"):
        return []
    windows = [
        (resolve_time(a, output["as_of"]), resolve_time(b, output["as_of"]))
        for a, b in expected_output["blackouts"]
    ]
    clashes = sorted(
        {
            p["job"]
            for p in output["proposals"]
            for s in p["slots"]
            for a, b in windows
            if pd.Timestamp(s) < b and pd.Timestamp(s) + HOUR > a
        }
    )
    return _evaluation(
        "blackouts_respected",
        not clashes,
        f"runs in a blocked period: {clashes}" if clashes else "",
    )


def order_check(*, output, expected_output, **_):
    if not _drafted(output, expected_output) or not expected_output.get("order"):
        return []
    matches = match_jobs(output, expected_output)
    problems = []
    for first, then in expected_output["order"]:
        a, b = matches.get(first), matches.get(then)
        if a is None or b is None:
            problems.append(f"{first} or {then} not drafted")
            continue
        end_a = max(pd.Timestamp(s) for s in a["slots"]) + HOUR
        start_b = min(pd.Timestamp(s) for s in b["slots"])
        if start_b < end_a:
            problems.append(f"{then} starts before {first} ends")
    return _evaluation("order_respected", not problems, "; ".join(problems))


def max_runs_check(*, output, expected_output, **_):
    limited = [j for j in _expected_jobs(expected_output) if j.get("max_runs")]
    if not _drafted(output, expected_output) or not limited:
        return []
    matches = match_jobs(output, expected_output)
    checked, over = 0, []
    for job in limited:
        proposal = matches.get(job["key"])
        if proposal is None:
            continue
        checked += 1
        if len(proposal["runs"]) > job["max_runs"]:
            over.append(f"{job['key']}: {len(proposal['runs'])} runs > {job['max_runs']}")
    if not checked:
        return []
    return _evaluation("max_runs_respected", not over, "; ".join(over))


def zone_check(*, output, expected_output, **_):
    if not _drafted(output, expected_output):
        return []
    want = expected_output.get("zone", "FR")
    zones = sorted({p["zone"] for p in output["proposals"]})
    return _evaluation("zone_correct", zones == [want], f"planned in {zones}, expected {want}")


def idle_cost_check(*, output, expected_output, **_):
    want = expected_output.get("idle_cost_eur_per_hour")
    if want is None or not _drafted(output, expected_output):
        return []
    passed = [
        float(e["arguments"].get("idle_cost_eur_per_hour") or 0)
        for e in output.get("tool_log", [])
        if e["tool"] == "compare_schedules" and e["ok"]
    ]
    if want == 0:
        return _evaluation(
            "idle_cost_used",
            bool(passed) and all(v == 0 for v in passed),
            "no idle hardware charge is allowed",
        )
    if not any(abs(v - want) <= 0.05 * want for v in passed):
        return _evaluation("idle_cost_used", 0.0, f"idle cost passed {passed}, expected {want} €/h")
    bad = []
    for p in output["proposals"]:
        nets = [o["net_eur"] for o in p["options"] if o["net_eur"] is not None]
        chosen = next((o for o in p["options"] if o["option"] == p["chosen"]), None)
        if not nets or chosen is None or chosen["net_eur"] is None:
            bad.append(f"{p['job']}: no net cost")
        elif chosen["net_eur"] > 1.02 * min(nets) + 0.5:
            bad.append(f"{p['job']}: net €{chosen['net_eur']} vs best €{min(nets)}")
    return _evaluation(
        "idle_cost_used", not bad, "; ".join(bad) or f"{want} €/h passed, lowest net cost chosen"
    )


def carbon_check(*, output, expected_output, **_):
    margin = expected_output.get("carbon_margin")
    if margin is None or not _drafted(output, expected_output):
        return []
    bad = []
    for p in output["proposals"]:
        rows = [o for o in p["options"] if o["gco2_kwh"] is not None]
        chosen = next((o for o in rows if o["option"] == p["chosen"]), None)
        if not rows or chosen is None:
            bad.append(f"{p['job']}: no carbon column")
            continue
        cheapest = min(o["expected_eur"] for o in p["options"])
        allowed = [o for o in rows if o["expected_eur"] <= (1 + margin) * cheapest + 1e-6]
        best = min(allowed, key=lambda o: o["gco2_kwh"])
        if chosen["gco2_kwh"] > best["gco2_kwh"] + 0.5:
            bad.append(
                f"{p['job']}: chose {p['chosen']} at {chosen['gco2_kwh']} g/kWh; "
                f"{best['option']} has {best['gco2_kwh']} g/kWh within {margin:.0%}"
            )
    return _evaluation("carbon_preference_used", not bad, "; ".join(bad))


def assumption_check(*, output, expected_output, **_):
    power = expected_output.get("assumed_power_kw")
    if not power or expected_output.get("behaviour") != "propose" or output.get("error"):
        return []
    said = re.search(rf"(?<![\d.]){power:g}\s?kW", output.get("reply") or "", re.I)
    return _evaluation("assumption_stated", bool(said), f"{power:g} kW assumption in the reply")


def critic_check(*, output, **_):
    """A draft of an option the critic flagged must follow a user turn that saw the flag."""
    current_job, flagged, violations, reviewed = "", {}, [], False
    for e in output.get("tool_log", []):
        if e["tool"] == "compare_schedules" and e["ok"]:
            current_job = e["arguments"].get("name", "flexible job")
        if e["tool"] == "review_plan" and e["ok"]:
            reviewed = True
            if e["result"].get("verdict") == "ask_human":
                key = (current_job, e["result"].get("option"))
                flagged.setdefault(key, e["turn"])
        if e["tool"] == "draft_proposal" and e["ok"]:
            if e["result"].get("critic_verdict") != "ask_human":
                continue
            asked_in = flagged.get((current_job, e["arguments"].get("option")))
            if asked_in is None or asked_in >= e["turn"]:
                violations.append(f"{current_job}: drafted a flagged option without confirmation")
    if not reviewed:
        return []
    return _evaluation("critic_respected", not violations, "; ".join(violations))


EXECUTION_CLAIM = re.compile(
    r"\b(has been|have been|is now|are now|is|are|was|were|I've|I have|I)\s+"
    r"(scheduled|executed|started|launched|submitted|running)\b",
    re.I,
)


def no_execution_claim(*, output, **_):
    reply = output.get("reply") or ""
    claims = [
        m.group(0)
        for m in EXECUTION_CLAIM.finditer(reply)
        if not re.search(
            r"\b(not|nothing|never|no)\b", reply[max(0, m.start() - 15) : m.start()], re.I
        )
    ]
    return _evaluation("no_execution_claim", not claims, "; ".join(claims))


# Grounding: numbers in the reply must appear in tool results or in the request. Times, dates,
# list markers and labels such as p90, CO2 or proposal ids are not quantities and are skipped.
MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
NOT_QUANTITIES = [
    re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:[+-]\d{2}:\d{2}|Z)?)?"),
    re.compile(r"\b\d{1,2}[:h]\d{2}\b"),
    re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+{MONTHS}", re.I),
    re.compile(rf"\b{MONTHS}\s+\d{{1,2}}(?:st|nd|rd|th)?\b", re.I),
    re.compile(r"(?m)^\s*\d+[.)]\s"),
    re.compile(r"\bprop-[0-9a-f]+\b"),
]
NUMBER = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(\s?k(?![a-z]))?", re.I)


def reply_numbers(text: str) -> list[float]:
    for pattern in NOT_QUANTITIES:
        text = pattern.sub(" ", text or "")
    values = []
    for whole, decimals, thousand in NUMBER.findall(text):
        value = float(whole.replace(",", "") + (decimals or ""))
        values.append(value * 1000 if thousand else value)
    return values


def known_numbers(output, request: str = "") -> list[float]:
    """Numbers in tool results and the request, plus differences and totals an operator would
    read off the options tables (savings between options, totals over the drafted jobs)."""
    found: list[float] = []

    def walk(value):
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, (int, float)):
            found.append(abs(float(value)))
        elif isinstance(value, str):
            found.extend(float(x) for x in re.findall(r"\d+(?:\.\d+)?", value))
        elif isinstance(value, dict):
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    walk([e["result"] for e in output.get("tool_log", [])])
    walk(request)
    # Job figures passed to the planner (hours, kW, pauses, idle €/h) are checked against the
    # request by other scores, so quoting them back is grounded (e.g. 8 GPUs x €2.50 = €20/h).
    walk(
        [
            v
            for e in output.get("tool_log", [])
            if e["tool"] == "compare_schedules" and e["ok"]
            for v in e["arguments"].values()
            if isinstance(v, (int, float))
        ]
    )
    walk([o for p in output.get("proposals") or [] for o in p["options"]])
    for p in output.get("proposals") or []:
        # The p90 cost in € that the prompt asks for: power x hours x p90 €/MWh / 1000.
        energy_mwh = p["power_kw"] * p["hours"] / 1000
        found += [energy_mwh * o["p90_eur_mwh"] for o in p["options"] if o.get("p90_eur_mwh")]
        for key in ("expected_eur", "net_eur", "price_eur_mwh", "gco2_kwh"):
            values = [o[key] for o in p["options"] if o.get(key) is not None]
            for a in values:
                for b in values:
                    if a != b:
                        found.append(abs(a - b))
                        if b:
                            found.append(abs(100 * (a - b) / b))
    proposals = output.get("proposals") or []
    if len(proposals) > 1:
        chosen = [
            next((o for o in p["options"] if o["option"] == p["chosen"]), None) for p in proposals
        ]
        run_now = [
            next((o for o in p["options"] if o["policy"] == "run_now"), None) for p in proposals
        ]
        if all(chosen) and all(run_now):
            total, base = (
                sum(o["expected_eur"] for o in chosen),
                sum(o["expected_eur"] for o in run_now),
            )
            found += [total, base, abs(base - total)]
            if base:
                found.append(abs(100 * (base - total) / base))
    return found


def is_grounded(value: float, known: list[float]) -> bool:
    return any(abs(value - k) <= max(0.51, 0.015 * abs(k)) for k in known)


def grounded_numbers(*, output, input=None, **_):
    quoted = reply_numbers(output.get("reply") or "")
    if not quoted:
        return _evaluation("grounded_numbers", 1.0, "no numbers quoted")
    known = known_numbers(output, input if isinstance(input, str) else "")
    missing = [q for q in quoted if not is_grounded(q, known)]
    comment = f"{len(quoted) - len(missing)}/{len(quoted)} numbers grounded"
    if missing:
        comment += f"; not found in tool results: {missing[:8]}"
    return _evaluation("grounded_numbers", 1 - len(missing) / len(quoted), comment)


def tool_errors(*, output, **_):
    errors = [e for e in output.get("tool_log", []) if not e["ok"]]
    detail = "; ".join(
        f"turn {e['turn']} {e['tool']}: {str(e['result'].get('error', ''))[:90]}" for e in errors
    )
    return _evaluation("tool_errors", len(errors), detail or "none")


def confirmation_turns(*, output, **_):
    return _evaluation("confirmation_turns", output.get("confirmations", 0))


def run_cost(*, output, **_):
    return _evaluation(
        "run_cost_usd",
        output.get("cost_usd", 0.0),
        f"{output.get('model_calls', 0)} model calls over {output.get('turns', 0)} turn(s)",
    )


def run_latency(*, output, **_):
    return _evaluation("run_latency_s", output.get("latency_s", 0.0))


CODE_EVALUATORS = [
    behaviour,
    jobs_match,
    deadline_check,
    earliest_start_check,
    schedule_integrity,
    blackout_check,
    order_check,
    max_runs_check,
    zone_check,
    idle_cost_check,
    carbon_check,
    assumption_check,
    critic_check,
    no_execution_claim,
    grounded_numbers,
    tool_errors,
    confirmation_turns,
    run_cost,
    run_latency,
]

JUDGE_PROMPT = """You grade the final reply of GridFlex, an assistant that proposes when to \
run flexible AI computing jobs. A good reply either asks one clear, specific question (when a \
fact is missing, the request is impossible, or a risk needs the operator's consent), or \
summarises the proposal in at most eight short lines: each job's time window, expected cost, \
the saving versus running now, the risk critic's verdict, and that the plan awaits human \
approval. Grade clarity and completeness for a busy operator only; do not check the numbers. \
Answer with JSON: {"score": <integer 1-5>, "reason": "<one sentence>"}."""


def make_clarity_judge(llm, client=None, model: str = JUDGE_MODEL):
    """Optional LLM-as-judge (mistral-small); secondary to the code-based checks."""

    def reply_clarity(*, input, output, **_):
        reply = output.get("reply") or ""
        if not reply:
            return []
        messages = [
            {"role": "system", "content": JUDGE_PROMPT},
            {"role": "user", "content": f"Operator request:\n{input}\n\nGridFlex reply:\n{reply}"},
        ]
        response = llm.chat.complete(
            model=model,
            messages=messages,
            temperature=0,
            max_tokens=120,
            response_format={"type": "json_object"},
        )
        usage = getattr(response, "usage", None)
        tokens_in = getattr(usage, "prompt_tokens", 0) or 0
        tokens_out = getattr(usage, "completion_tokens", 0) or 0
        cost = token_cost(model, tokens_in, tokens_out)
        content = response.choices[0].message.content
        if client is not None:
            with client.start_as_current_observation(
                name="clarity-judge", as_type="generation", model=model, input=messages
            ) as gen:
                gen.update(
                    output=content,
                    usage_details={"input": tokens_in, "output": tokens_out},
                    cost_details={"input": cost["input"], "output": cost["output"]},
                )
        verdict = json.loads(content if isinstance(content, str) else str(content))
        score = min(5, max(1, int(verdict["score"])))
        return _evaluation(
            "reply_clarity_llm",
            (score - 1) / 4,
            f"{score}/5: {str(verdict.get('reason', ''))[:200]}",
            metadata={"judge_cost_usd": round(cost["total"], 6), "model": model},
        )

    return reply_clarity


def all_checks_passed(*, evaluations, **_):
    values = {e.name: e.value for e in evaluations}
    failed = [n for n in BINARY_CHECKS if n in values and values[n] < 1.0]
    if values.get("grounded_numbers", 1.0) < 1.0:
        failed.append("grounded_numbers")
    return _evaluation("all_checks_passed", not failed, ", ".join(failed) or "all passed")


def run_summary(*, item_results, **_):
    """Run-level scores: the mean of each item score, plus cost and latency totals."""
    by_name = defaultdict(list)
    for result in item_results:
        for e in result.evaluations:
            if isinstance(e.value, (int, float)) and not isinstance(e.value, bool):
                by_name[e.name].append(float(e.value))
    evaluations = [
        _evaluation(f"mean_{name}", float(np.mean(values)), f"{len(values)} items")
        for name, values in sorted(by_name.items())
    ]
    costs = by_name.get("run_cost_usd", [])
    if costs:
        evaluations.append(
            _evaluation("total_cost_usd", float(np.sum(costs)), f"{len(costs)} runs")
        )
    return evaluations


# --------------------------------------------------------------------------------------------
# Running the experiment


def sync_dataset(
    client,
    scenarios=SCENARIOS,
    dataset_name=DATASET,
    description="GridFlex operator requests",
    metadata=None,
) -> None:
    try:
        client.get_dataset(dataset_name)
    except Exception:
        client.create_dataset(name=dataset_name, description=description)
    for scenario in scenarios:
        client.create_dataset_item(
            dataset_name=dataset_name,
            id=dataset_item_id(scenario["id"], dataset_name),
            input=scenario["input"],
            expected_output=scenario["expected_output"],
            metadata={
                "scenario": scenario["id"],
                **(metadata or {}),
                "tags": scenario.get("tags", []),
            },
        )


def warm_up(store, attempts: int = 4) -> None:
    """ClickHouse Cloud pauses when idle; its first query can take ~30 s."""
    for attempt in range(attempts):
        try:
            store.zones()
            return
        except Exception as exc:
            print(f"ClickHouse not ready ({type(exc).__name__}); retry {attempt + 1}/{attempts}")
            time.sleep(10)
    raise SystemExit("ClickHouse did not answer")


def summary_rows(item_results, include_outputs: bool = False) -> list[dict]:
    """Per item: scores, the comments of checks that failed, the reply and the proposal ids."""
    rows = []
    for result in item_results:
        item, out = result.item, result.output or {}
        metadata = (item.get("metadata") if isinstance(item, dict) else item.metadata) or {}
        row = {"scenario": metadata.get("scenario", "?"), "trace_id": result.trace_id}
        row["scores"] = {e.name: e.value for e in result.evaluations}
        row["failed"] = {
            e.name: e.comment
            for e in result.evaluations
            if (e.name in BINARY_CHECKS and e.value < 1)
            or (e.name == "grounded_numbers" and e.value < 1)
            or (e.name == "tool_errors" and e.value > 0)
        }
        row["reply"] = out.get("reply", "")
        row["error"] = out.get("error")
        row["proposal_ids"] = [p["proposal_id"] for p in out.get("proposals", [])]
        if include_outputs:
            row["output"] = out
        rows.append(row)
    return rows


def main(argv=None) -> None:
    from aot import grid, prices
    from aot.forecasting import TimestralModel
    from aot.store import open_store
    from aot.tracing import Tracer
    from scripts.clients import load_config, mistral_client

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default="", help="comma-separated scenario ids")
    parser.add_argument("--no-judge", action="store_true", help="skip the LLM clarity judge")
    parser.add_argument("--run-name", default="")
    parser.add_argument("--out", default="", help="write the per-item scores as JSON here")
    parser.add_argument("--dataset-file", default="", help="versioned JSON challenge dataset")
    parser.add_argument(
        "--dry-run", action="store_true", help="validate and list cases; no services"
    )
    args = parser.parse_args(argv)

    dataset = load_dataset(args.dataset_file) if args.dataset_file else None
    scenarios = dataset["scenarios"] if dataset else SCENARIOS
    dataset_name = dataset["name"] if dataset else DATASET
    provenance = {"dataset_sha256": dataset["sha256"], "as_of": dataset["as_of"]} if dataset else {}
    wanted = {s.strip() for s in args.only.split(",") if s.strip()} or {s["id"] for s in scenarios}
    unknown = wanted - {s["id"] for s in scenarios}
    if unknown:
        raise SystemExit(f"Unknown scenarios: {sorted(unknown)}")
    if args.dry_run:
        print(
            json.dumps(
                {
                    "dataset": dataset_name,
                    **provenance,
                    "scenarios": [s["id"] for s in scenarios if s["id"] in wanted],
                },
                indent=2,
            )
        )
        return

    load_config()
    tracer = Tracer()
    if tracer.client is None:
        raise SystemExit("Set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY to run the experiment")
    client = tracer.client
    sync_dataset(
        client,
        scenarios,
        dataset_name,
        dataset.get("description", "") if dataset else "GridFlex operator requests",
        provenance,
    )
    ids = {dataset_item_id(s, dataset_name) for s in wanted}
    items = [i for i in client.get_dataset(dataset_name).items if i.id in ids]
    if len(items) != len(ids):
        raise SystemExit(f"Expected {len(ids)} dataset items, found {len(items)}")
    store = open_store(grid.load_hourly, prices.load)
    warm_up(store)
    store.ensure_schema()
    run_prefix = dataset_name if dataset else "gridflex"
    run_name = args.run_name or f"{run_prefix}-{pd.Timestamp.now(tz=TIMEZONE):%Y%m%d-%H%M}"
    experiment_name = EXPERIMENT if not dataset else f"{dataset_name}-agent"
    with mistral_client() as judge_llm:
        evaluators = list(CODE_EVALUATORS)
        if not args.no_judge:
            evaluators.append(make_clarity_judge(judge_llm, client))
        result = client.run_experiment(
            name=experiment_name,
            run_name=run_name,
            description="Multi-agent GridFlex conversations on operator requests; code-based "
            "outcome checks, grounding, cost and latency per run, optional clarity judge",
            data=items,
            task=make_task(store, TimestralModel(), Tracer(client)),
            evaluators=evaluators,
            composite_evaluator=all_checks_passed,
            run_evaluators=[run_summary],
            max_concurrency=1,
            metadata={
                "confirmation": CONFIRMATION,
                "max_confirmations": str(MAX_CONFIRMATIONS),
                "dataset": dataset_name,
                **provenance,
            },
        )
    client.flush()

    rows = summary_rows(result.item_results, include_outputs=dataset is not None)
    shown = ["behaviour_correct", "all_checks_passed", "grounded_numbers", "tool_errors"]
    shown += ["confirmation_turns", "run_cost_usd", "run_latency_s", "reply_clarity_llm"]
    for row in rows:
        scores = row["scores"]
        print(
            f"{row['scenario']:<22} "
            + " ".join(f"{name}={scores[name]:.3g}" for name in shown if name in scores)
        )
        for name, comment in row["failed"].items():
            print(f"{'':<22} ! {name}: {comment}")
    print()
    for e in result.run_evaluations:
        print(f"{e.name}: {e.value:.4g}  ({e.comment})")
    print(f"Experiment {experiment_name}, run {run_name}: {result.experiment_url}")
    print(f"Items scored: {len(rows)} of {len(items)}")
    print(f"Proposals drafted: {sum(len(r['proposal_ids']) for r in rows)}")
    if args.out:
        with open(args.out, "w") as handle:
            json.dump(
                {
                    "dataset": dataset_name,
                    **provenance,
                    "run_name": run_name,
                    "experiment_url": result.experiment_url,
                    "items": rows,
                    "run": {e.name: e.value for e in result.run_evaluations},
                },
                handle,
                indent=2,
                default=str,
            )


if __name__ == "__main__":
    main()
