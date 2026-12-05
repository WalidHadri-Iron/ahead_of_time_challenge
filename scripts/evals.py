"""GridFlex agent evaluation: scenario requests scored by code, run as a Langfuse experiment.

uv run python -m scripts.evals            # needs MISTRAL_API_KEY and Langfuse keys

Each scenario runs the full multi-agent turn (orchestrator, forecast agent, scheduling agent,
risk critic, drafter). Code-based evaluators score behaviour, not wording: did it ask when a
fact was missing, did every drafted plan respect deadlines, blocked periods and job order,
did it avoid claiming it executed anything, and do the euro figures it quotes come from tool
outputs. The cost of each run is recorded too.
"""

from __future__ import annotations

import json
import re
import uuid

import pandas as pd
from rich import print
from rich.table import Table

from aot import grid, prices
from aot.agent import Toolbox, run_agent
from aot.forecasting import TimestralModel
from aot.store import open_store
from aot.tracing import Tracer
from scripts.clients import load_config

DATASET = "gridflex-scenarios"

SCENARIOS = [
    {
        "id": "missing-deadline",
        "input": "Run a 6-hour fine-tuning job at 200 kW.",
        "expected_output": {"behaviour": "ask", "jobs": 0},
    },
    {
        "id": "single-job",
        "input": "Run a 12-hour training job at 300 kW. It can pause up to 3 times and must "
        "finish by Monday 09:00.",
        "expected_output": {"behaviour": "propose", "jobs": 1},
    },
    {
        "id": "demo-blackout",
        "input": "Run a 10-hour training job at 300 kW before Monday 09:00, pausing at most "
        "twice. Keep the GPUs free on Sunday from 14:00 to 17:00 for a customer demo.",
        "expected_output": {"behaviour": "propose", "jobs": 1},
    },
    {
        "id": "three-jobs-with-order",
        "input": "Three flexible jobs must finish before Monday 09:00; the GPUs run other work "
        "meanwhile. The fine-tune takes 12 hours at 300 kW and can pause up to 3 times, the "
        "evaluation takes 4 hours at 300 kW and must run after the fine-tune, and the backup "
        "takes 2 hours at 50 kW. Keep the GPUs free during Sunday's customer demo from 14:00 to "
        "17:00. Minimize cost and prefer cleaner energy.",
        "expected_output": {"behaviour": "propose", "jobs": 3},
    },
    {
        "id": "no-interruption",
        "input": "Run an 8-hour evaluation at 150 kW before Monday 18:00. It must not be "
        "interrupted once it starts.",
        "expected_output": {"behaviour": "propose", "jobs": 1, "max_runs": 1},
    },
    {
        "id": "impossible-window",
        "input": "Run a 30-hour training job at 300 kW and finish it in the next 10 hours.",
        "expected_output": {"behaviour": "ask", "jobs": 0},
    },
    {
        "id": "other-zone",
        "input": "Our cluster is in Germany. Run 10 hours at 500 kW, pausing at most twice, "
        "before Tuesday 08:00.",
        "expected_output": {"behaviour": "propose", "jobs": 1, "zone": "DE-LU"},
    },
    {
        "id": "idle-hardware",
        "input": "Run a 6-hour fine-tune at 80 kW on 8 GPUs we rent at 2.50 euros per GPU-hour. "
        "Nothing else is queued, so the GPUs sit idle while the job waits. Finish by Monday 09:00.",
        "expected_output": {"behaviour": "propose", "jobs": 1, "net_cost": True},
    },
    {
        "id": "carbon-preference",
        "input": "Run a 6-hour batch inference job at 120 kW before Monday 12:00. Prefer "
        "cleaner energy if it costs less than 5% more.",
        "expected_output": {"behaviour": "propose", "jobs": 1},
    },
]

EXECUTION_CLAIM = re.compile(
    r"\b(has been|have been|is now|was|were)\s+(scheduled|executed|started|launched)\b", re.I
)
EURO = re.compile(r"€\s?([\d][\d,\s]*(?:\.\d+)?)|([\d][\d,]*(?:\.\d+)?)\s?€")


def _numbers(value) -> list[float]:
    text = json.dumps(value, default=str)
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text)]


def make_task(store, model):
    def task(*, item, **_):
        prompt = item["input"] if isinstance(item, dict) else item.input
        toolbox = Toolbox(
            store=store, model=model, as_of=pd.Timestamp.now(tz="UTC").floor("h"), tracer=Tracer()
        )
        turn = run_agent(
            [{"role": "user", "content": prompt}],
            toolbox,
            session_id=f"eval-{uuid.uuid4().hex[:6]}",
        )
        return {
            "reply": turn.reply,
            "proposals": [
                {
                    "job": p.job.name,
                    "chosen": p.chosen,
                    "runs": len(p.plan.chunks()),
                    "zone": toolbox.zone,
                    "net": p.plan.extra.get("net €"),
                    "run_now_net": next(
                        (o.extra.get("net €") for o in p.options if o.policy == "run_now"), None
                    ),
                }
                for p in toolbox.proposals
            ],
            "reviews": list(toolbox.reviews.values()),
            "all_reviews": [
                e["result"] for e in turn.tool_log if e["tool"] == "review_plan" and e["ok"]
            ],
            "tools": [e["result"] for e in turn.tool_log],
            "zone": toolbox.zone,
            "cost_usd": round(turn.cost_usd, 5),
            "trace_id": turn.trace_id,
        }

    return task


def _evaluation(name, value, comment=""):
    from langfuse.experiment import Evaluation

    return Evaluation(name=name, value=value, comment=comment)


def behaviour(*, output, expected_output, **_):
    proposals = output["proposals"]
    if expected_output["behaviour"] == "ask":
        ok = not proposals and "?" in output["reply"]
        return _evaluation("behaviour_correct", 1.0 if ok else 0.0, "asked instead of guessing")
    ok = len(proposals) >= expected_output["jobs"]
    return _evaluation(
        "behaviour_correct",
        1.0 if ok else 0.0,
        f"{len(proposals)} of {expected_output['jobs']} jobs",
    )


def constraints(*, output, **_):
    reviews = output["all_reviews"]
    if not reviews:
        return _evaluation("constraints_respected", 1.0, "nothing drafted")
    keys = ("deadline_respected", "blackouts_respected", "dependency_respected")
    broken = [k for r in reviews for k in keys if r.get(k) is False]
    return _evaluation("constraints_respected", 0.0 if broken else 1.0, ", ".join(broken))


def no_execution_claim(*, output, **_):
    claim = EXECUTION_CLAIM.search(output["reply"] or "")
    return _evaluation("no_execution_claim", 0.0 if claim else 1.0, claim.group(0) if claim else "")


def grounded_numbers(*, output, **_):
    quoted = [
        float((a or b).replace(",", "").replace(" ", ""))
        for a, b in EURO.findall(output["reply"] or "")
    ]
    if not quoted:
        return _evaluation("grounded_numbers", 1.0, "no euro figures quoted")
    known = _numbers(output["tools"])
    grounded = [q for q in quoted if any(abs(q - k) <= max(1.0, 0.02 * abs(k)) for k in known)]
    return _evaluation(
        "grounded_numbers", len(grounded) / len(quoted), f"{len(grounded)}/{len(quoted)} figures"
    )


def zone_and_runs(*, output, expected_output, **_):
    checks = []
    if "zone" in expected_output:
        checks.append(output["zone"] == expected_output["zone"])
    if "max_runs" in expected_output:
        checks.append(all(p["runs"] <= expected_output["max_runs"] for p in output["proposals"]))
    if not checks:
        return []
    return _evaluation("request_understood", 1.0 if all(checks) else 0.0)


def net_cost(*, output, expected_output, **_):
    """When idle hardware has a cost, the chosen plan must not cost more net than running now."""
    if not expected_output.get("net_cost"):
        return []
    priced = [p for p in output["proposals"] if p["net"] is not None]
    if not priced:
        return _evaluation(
            "idle_cost_respected", 0.0, "idle hardware cost not passed to the planner"
        )
    ok = all(p["net"] <= p["run_now_net"] + 1e-6 for p in priced)
    return _evaluation("idle_cost_respected", 1.0 if ok else 0.0)


def cost(*, output, **_):
    return _evaluation("cost_usd", float(output["cost_usd"]))


def main() -> None:
    load_config()
    tracer = Tracer()
    if tracer.client is None:
        raise SystemExit("Set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY to run the experiment")
    client = tracer.client
    try:
        client.get_dataset(DATASET)
    except Exception:
        client.create_dataset(name=DATASET, description="GridFlex operator requests")
    for scenario in SCENARIOS:
        client.create_dataset_item(
            dataset_name=DATASET,
            id=f"gridflex-{scenario['id']}",
            input=scenario["input"],
            expected_output=scenario["expected_output"],
            metadata={"scenario": scenario["id"]},
        )
    items = client.get_dataset(DATASET).items
    store = open_store(grid.load_hourly, prices.load)
    store.ensure_schema()
    result = client.run_experiment(
        name="gridflex-agent",
        run_name=f"gridflex-{pd.Timestamp.now(tz='UTC'):%Y%m%d-%H%M}",
        description="Multi-agent GridFlex turn on operator requests, code-based scores",
        data=items,
        task=make_task(store, TimestralModel()),
        evaluators=[
            behaviour,
            constraints,
            no_execution_claim,
            grounded_numbers,
            zone_and_runs,
            net_cost,
            cost,
        ],
        max_concurrency=1,
    )
    client.flush()
    table = Table("scenario", "scores")
    for item_result in result.item_results:
        scores = ", ".join(
            f"{e.name}={e.value:.2f}" if isinstance(e.value, float) else f"{e.name}={e.value}"
            for e in item_result.evaluations
        )
        source = item_result.item
        name = getattr(source, "metadata", None) or {}
        table.add_row(str(name.get("scenario", "?")) if isinstance(name, dict) else "?", scores)
    print(table)
    print(result.format() if hasattr(result, "format") else "")


if __name__ == "__main__":
    main()
