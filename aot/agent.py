"""FlexWindow agent: Mistral Large 4 plans a flexible job with bounded tools, then proposes.

The model never receives an approve/execute tool. Its tools read grid data, forecast with
Timestral through the planner, and write one *proposed* decision. Every run is a Langfuse
trace with one generation per model call and one span per tool call.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd

from aot import TIMEZONE
from aot.forecasting import ForecastResult, TimestralModel
from aot.planning import Blackout, Job, Plan, compare_plans
from aot.store import Proposal
from aot.tracing import Tracer

MAX_STEPS = 8
MAX_HORIZON_HOURS = 96

SYSTEM_PROMPT = """You are FlexWindow, an operations agent. You schedule flexible electricity \
loads in France (compute jobs, batch processing, EV charging) into the hours when the national \
grid's carbon intensity is forecast to be lowest, and you hand the plan to a human for approval.

Current time: {now} (Europe/Paris). Latest observed grid hour: {last_observed}.

How you work:
1. You need the job's duration in hours, its power in kW and its deadline. Earliest start \
defaults to now. If duration, power or deadline is missing, ask one short question \
instead of guessing.
2. Call compare_schedules. It forecasts carbon intensity with Timestral and compares: running \
now, the usual 01:00 night slot, the forecast-optimal plan and a cautious plan optimized on the \
pessimistic p90 forecast.
3. Use get_grid_status or query_clickhouse only when context would change your recommendation.
4. Call submit_proposal with exactly one option label and a one- or two-sentence rationale \
based on the numbers.
5. Reply in at most five short lines: the recommended window in Paris time, expected saving \
versus running now (kg and %), the uncertainty, and that it awaits human approval.

Rules: you cannot approve or execute anything; never say the job is scheduled. Every number \
must come from a tool result. Figures are modeled average grid intensity from RTE éCO2mix, \
not verified emissions avoided. If no option saves at least 2% versus running now, propose \
"Run now" because it is simpler. Prefer "Cautious (p90)" when it costs under 1% more in \
expectation than "Recommended" but is clearly safer at p90."""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_grid_status",
            "description": "Latest observed French grid carbon intensity, the last 24 hours and "
            "the typical hourly profile (Paris time) over the last 28 days.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_clickhouse",
            "description": "Run one read-only ClickHouse SQL query. Table grid_hourly(ts "
            "DateTime('UTC'), co2 gCO2/kWh, load_mw, load_fc_j1_mw RTE day-ahead load forecast). "
            "Also decision_events and proposals. Max 200 rows. Use toTimezone(ts, 'Europe/Paris').",
            "parameters": {
                "type": "object",
                "properties": {"sql": {"type": "string"}},
                "required": ["sql"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_schedules",
            "description": "Forecast grid carbon intensity with Timestral and compare feasible "
            "schedules for the job. Times are ISO 8601 in Paris time, or 'now'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "duration_hours": {"type": "integer", "minimum": 1, "maximum": 72},
                    "power_kw": {"type": "number", "exclusiveMinimum": 0},
                    "earliest_start": {"type": "string", "description": "ISO time or 'now'"},
                    "deadline": {"type": "string", "description": "Must finish by (ISO)"},
                    "max_chunks": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 8,
                        "description": "1 = must run continuously",
                    },
                    "blackouts": {
                        "type": "array",
                        "description": "Periods when the job must not run",
                        "items": {
                            "type": "object",
                            "properties": {"start": {"type": "string"}, "end": {"type": "string"}},
                            "required": ["start", "end"],
                        },
                    },
                },
                "required": ["duration_hours", "power_kw", "deadline"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_proposal",
            "description": "Submit one option from the latest compare_schedules result for "
            "human approval. This does not schedule anything.",
            "parameters": {
                "type": "object",
                "properties": {
                    "option": {"type": "string", "description": "Exact option label"},
                    "rationale": {"type": "string"},
                },
                "required": ["option", "rationale"],
            },
        },
    },
]


def parse_time(value: str, now: pd.Timestamp) -> datetime:
    if not value or value.strip().lower() == "now":
        return now.to_pydatetime()
    ts = pd.Timestamp(value)
    ts = ts.tz_localize(TIMEZONE) if ts.tzinfo is None else ts
    return ts.tz_convert("UTC").to_pydatetime()


@dataclass
class Toolbox:
    """Tool implementations bound to one decision time (`as_of`)."""

    store: object
    model: TimestralModel
    as_of: pd.Timestamp
    tracer: Tracer = field(default_factory=Tracer)
    forecast: ForecastResult | None = None
    forecast_id: str = ""
    job: Job | None = None
    plans: list[Plan] = field(default_factory=list)
    proposal: Proposal | None = None
    trace_id: str = ""

    def frame(self) -> pd.DataFrame:
        return self.store.grid_frame(before=self.as_of)

    def get_grid_status(self) -> dict:
        co2 = self.frame()["co2"].dropna()
        last24 = co2.iloc[-24:]
        recent = co2.iloc[-28 * 24 :]
        profile = recent.groupby(recent.index.tz_convert(TIMEZONE).hour).mean().round(1)
        return {
            "latest_hour_paris": co2.index[-1].tz_convert(TIMEZONE).strftime("%a %d %b %H:00"),
            "latest_g_per_kwh": round(float(co2.iloc[-1]), 1),
            "last_24h": {
                "min": round(float(last24.min()), 1),
                "mean": round(float(last24.mean()), 1),
                "max": round(float(last24.max()), 1),
            },
            "typical_by_paris_hour_28d": {int(h): float(v) for h, v in profile.items()},
        }

    def query_clickhouse(self, sql: str) -> dict:
        frame = self.store.run_readonly_sql(sql)
        return {"rows": json.loads(frame.head(200).to_json(orient="records", date_format="iso"))}

    def compare_schedules(
        self,
        duration_hours: int,
        power_kw: float,
        deadline: str,
        earliest_start: str = "now",
        name: str = "flexible job",
        max_chunks: int = 1,
        blackouts: list[dict] | None = None,
    ) -> dict:
        start = max(parse_time(earliest_start, self.as_of), self.as_of.to_pydatetime())
        end = parse_time(deadline, self.as_of)
        job = Job(
            name=name,
            duration_hours=duration_hours,
            power_kw=power_kw,
            earliest_start=start,
            deadline=end,
            max_chunks=max_chunks,
            blackouts=[
                Blackout(
                    start=parse_time(b["start"], self.as_of), end=parse_time(b["end"], self.as_of)
                )
                for b in blackouts or []
            ],
        )
        needed = math.ceil((pd.Timestamp(end) - self.as_of) / pd.Timedelta(hours=1))
        horizon = int(min(max(needed, duration_hours), MAX_HORIZON_HOURS))
        history = self.frame()["co2"]
        with self.tracer.observe(
            "timestral-forecast", as_type="tool", input={"horizon": horizon}
        ) as obs:
            self.forecast = self.model.forecast(history, horizon)
            self.forecast_id = self.store.save_forecast(self.forecast)
            obs.update(output={"forecast_id": self.forecast_id, "model": self.model.model_id})
        self.job, self.plans = job, compare_plans(job, self.forecast)
        run_now = next(p.expected_kg for p in self.plans if p.policy == "run_now")
        notes = []
        if needed > MAX_HORIZON_HOURS:
            notes.append(
                f"Deadline is beyond the {MAX_HORIZON_HOURS}h forecast; "
                "only hours inside it were considered."
            )
        return {
            "forecast_id": self.forecast_id,
            "model": self.model.model_id,
            "options": [p.as_row(baseline_kg=run_now) for p in self.plans],
            "forecast_preview_paris": _preview(self.forecast, job),
            "notes": notes,
        }

    def submit_proposal(self, option: str, rationale: str) -> dict:
        if not self.plans or self.job is None:
            raise ValueError("Call compare_schedules first")
        labels = [p.label for p in self.plans]
        if option not in labels:
            raise ValueError(f"Unknown option {option!r}; choose one of {labels}")
        self.proposal = Proposal(
            job=self.job,
            options=self.plans,
            chosen=option,
            forecast_id=self.forecast_id,
            rationale=rationale,
            trace_id=self.trace_id,
        )
        self.store.save_proposal(self.proposal)
        return {
            "proposal_id": self.proposal.proposal_id,
            "status": "proposed: awaiting human approval in the review panel",
        }

    def call(self, name: str, arguments: dict) -> dict:
        handlers = {
            "get_grid_status": self.get_grid_status,
            "query_clickhouse": self.query_clickhouse,
            "compare_schedules": self.compare_schedules,
            "submit_proposal": self.submit_proposal,
        }
        if name not in handlers:
            raise ValueError(f"Unknown tool {name}")
        return handlers[name](**arguments)


def _preview(forecast: ForecastResult, job: Job, max_rows: int = 24) -> list[dict]:
    rows = forecast.summary()
    inside = [
        r for r, ts in zip(rows, forecast.index, strict=True) if ts < pd.Timestamp(job.deadline)
    ]
    step = max(1, math.ceil(len(inside) / max_rows))
    return inside[::step]


@dataclass
class AgentTurn:
    reply: str
    toolbox: Toolbox
    tool_log: list[dict]
    trace_id: str = ""
    trace_url: str = ""


def _arguments(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    return json.loads(raw or "{}")


def run_agent(
    conversation: list[dict],
    toolbox: Toolbox,
    llm_factory=None,
    session_id: str = "",
    model_name: str | None = None,
) -> AgentTurn:
    """One user turn. `conversation` holds prior user/assistant messages (content only)."""
    from scripts.clients import mistral_client

    llm_factory = llm_factory or mistral_client
    model_name = model_name or os.getenv("MISTRAL_MODEL", "mistral-large-4-0")
    tracer = toolbox.tracer
    last_obs = toolbox.frame()["co2"].last_valid_index()
    system = SYSTEM_PROMPT.format(
        now=toolbox.as_of.tz_convert(TIMEZONE).strftime("%A %d %B %Y %H:%M"),
        last_observed=last_obs.tz_convert(TIMEZONE).strftime("%A %d %B %H:00"),
    )
    messages = [{"role": "system", "content": system}, *conversation]
    tool_log: list[dict] = []
    reply = ""
    user_text = next((m["content"] for m in reversed(conversation) if m["role"] == "user"), "")

    with tracer.observe("flexwindow-agent", as_type="agent", input=user_text) as root:
        with tracer.attributes(
            session_id=session_id or None,
            tags=["flexwindow", f"store:{toolbox.store.backend}"],
            trace_name="flexwindow-agent",
            metadata={"as_of": toolbox.as_of.isoformat(), "timestral": toolbox.model.model_id},
        ):
            toolbox.trace_id, trace_url = tracer.current_trace()
            with llm_factory() as llm:
                for step in range(MAX_STEPS):
                    with tracer.observe(
                        "mistral-chat", as_type="generation", model=model_name, input=messages
                    ) as gen:
                        response = llm.chat.complete(
                            model=model_name,
                            messages=messages,
                            tools=TOOLS,
                            tool_choice="auto",
                            parallel_tool_calls=False,
                            temperature=0.2,
                            max_tokens=800,
                        )
                        message = response.choices[0].message
                        usage = getattr(response, "usage", None)
                        gen.update(
                            output={
                                "content": message.content,
                                "tool_calls": [
                                    {"name": t.function.name, "arguments": t.function.arguments}
                                    for t in (message.tool_calls or [])
                                ],
                            },
                            usage_details={
                                "input": getattr(usage, "prompt_tokens", 0) or 0,
                                "output": getattr(usage, "completion_tokens", 0) or 0,
                            },
                        )
                    calls = message.tool_calls or []
                    if not calls:
                        reply = (
                            message.content
                            if isinstance(message.content, str)
                            else str(message.content or "")
                        )
                        break
                    messages.append(
                        {
                            "role": "assistant",
                            "content": message.content or "",
                            "tool_calls": [
                                {
                                    "id": c.id,
                                    "type": "function",
                                    "function": {
                                        "name": c.function.name,
                                        "arguments": c.function.arguments
                                        if isinstance(c.function.arguments, str)
                                        else json.dumps(c.function.arguments),
                                    },
                                }
                                for c in calls
                            ],
                        }
                    )
                    for call in calls:
                        name = call.function.name
                        with tracer.observe(f"tool:{name}", as_type="tool") as span:
                            args: dict = {}
                            try:
                                args = _arguments(call.function.arguments)
                                span.update(input=args)
                                result = toolbox.call(name, args)
                                ok = True
                            except Exception as exc:  # report tool errors back to the model
                                result = {"error": f"{type(exc).__name__}: {exc}"}
                                ok = False
                            span.update(output=result, level="DEFAULT" if ok else "WARNING")
                        tool_log.append(
                            {
                                "step": step,
                                "tool": name,
                                "arguments": args,
                                "ok": ok,
                                "result": result,
                            }
                        )
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call.id,
                                "name": name,
                                "content": json.dumps(result, default=_json_default),
                            }
                        )
                else:
                    reply = "I stopped after the maximum number of steps without a final answer."
            root.update(
                output={
                    "reply": reply,
                    "proposal_id": toolbox.proposal.proposal_id if toolbox.proposal else None,
                }
            )
    tracer.flush()
    return AgentTurn(reply, toolbox, tool_log, toolbox.trace_id, trace_url)


def _json_default(value):
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if isinstance(value, np.generic):
        return value.item()
    return str(value)


def plan_without_agent(toolbox: Toolbox, job_args: dict, option: str = "Recommended") -> Proposal:
    """Fallback when no Mistral key is available: same tools, deterministic choice."""
    result = toolbox.compare_schedules(**job_args)
    labels = [o["option"] for o in result["options"]]
    chosen = option if option in labels else "Recommended"
    toolbox.submit_proposal(chosen, "No-agent mode: lowest expected intensity on the p50 forecast.")
    return toolbox.proposal
