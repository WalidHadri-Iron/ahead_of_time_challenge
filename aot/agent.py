"""GridFlex agents: a Mistral Large 4 orchestrator hands work to a small team.

  orchestrator (Mistral Large 4)  reads the request, asks for missing facts, plans the steps
    ├─ energy analyst (small Mistral)  answers market questions with read-only ClickHouse SQL
    ├─ forecast agent               published day-ahead prices + Timestral for later hours
    ├─ scheduling agent             exact optimizer: run now, habit, published-only, cheapest,
    │                               cheapest with buffer, safest (p90); jobs can follow one another
    ├─ risk critic                  checks range, deadline and job order; stops and asks a human
    └─ drafter                      writes the proposal and a job spec; nothing is executed

No agent has an approve or execute tool. Every run is one Langfuse trace: an agent span per
helper, a generation per model call (tokens and cost) and a span per tool call.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd

from aot import TIMEZONE
from aot.forecasting import ForecastResult, TimestralModel
from aot.planning import Blackout, Job, Plan, compare_plans
from aot.prices import price_path
from aot.store import Proposal
from aot.tracing import Tracer

MAX_STEPS = 12
SUB_STEPS = 4
MAX_HORIZON_HOURS = 96
DEFAULT_HORIZON_HOURS = 72
DEFAULT_SUB_MODEL = "mistral-small-latest"
REASONING_MODELS = ("mistral-large-4",)  # accept reasoning_effort "low" or "high", not "none"
REASONING_MAX_TOKENS = 4000
# USD per million tokens (input, output). Assumed list prices; override with MISTRAL_PRICES,
# a JSON object such as {"mistral-large": [2, 6]} keyed by model-name prefix.
DEFAULT_PRICES = {
    "mistral-large": (2.0, 6.0),
    "mistral-medium": (0.4, 2.0),
    "mistral-small": (0.1, 0.3),
}

ORCHESTRATOR_PROMPT = """You are GridFlex, the orchestrator of a small team of agents. You \
schedule flexible AI computing work (training, fine-tuning, batch inference) into the hours \
when European day-ahead power is forecast to be cheapest, and you hand the plan to a human.

Current time: {now} (Europe/Paris). Day-ahead prices are published up to {published} for {zone}. \
Zones in the database: {zones}.

Your team, called as tools:
- forecast_prices: the forecast agent. Published prices for hours already known, Timestral for \
the hours after them, stored in ClickHouse.
- compare_schedules: the scheduling agent. Feasible options for one job with expected price \
and p90 range.
- ask_energy_analyst: the energy analyst, with read-only SQL over the market history. Use it \
only when context would change the decision (for example how volatile prices have been lately).
- review_plan: the risk critic. Always call it on the option you intend to propose.
- draft_proposal: the drafter. Records the proposal for human approval; it executes nothing.

How you work:
1. For each job you need its duration in hours, its power in kW and its deadline; earliest \
start defaults to now and the zone to FR. If one is missing, ask one short question and stop. \
If the power is not given, assume 100 kW and say so.
2. Turn every constraint in the request into tool arguments: deadline, pauses allowed \
(max_chunks; 1 means it must not be interrupted), periods the job must avoid (blackouts, such \
as a customer demo when the GPUs must stay free).
3. Call forecast_prices once, then plan the jobs one at a time in dependency order: \
compare_schedules, review_plan, draft_proposal, then the next job. When a job must run after \
another, pass after=<that job's name> so it starts once the drafted job ends, \
and give the earlier job a deadline that leaves room for the later one (its deadline minus the \
later job's duration).
4. Choose an option. Default to "Cheapest". Prefer "Safest (p90)" when it costs under 2% more \
in expectation. Prefer "Cheapest with buffer" when it costs under 1% more than "Cheapest" or \
when the user stresses the deadline: it finishes earlier and leaves room for jobs that follow. \
If the user states a carbon preference, use the expected gCO2/kWh column. \
If nothing beats "Run now" by 2%, \
choose "Run now". GPUs are expensive: never leave reserved hardware idle to save power. If the \
user says the GPUs would sit idle while the job waits, or gives their hourly cost, pass \
idle_cost_eur_per_hour (for all the hardware the job reserves) and choose by the "net €" column; \
if no option beats "Run now" on net cost, choose "Run now". If the GPUs run other work \
meanwhile, leave it at 0: the job is only being reordered.
5. Call review_plan on that option. If the verdict is "ask_human", tell the user the critic's \
concern in one sentence, ask whether to proceed, and stop. Only when the user has confirmed, \
call draft_proposal with user_confirmed_risk set to true.
6. Call draft_proposal. When every job is drafted, reply in at most eight short lines: each \
job's window in Paris time, its expected cost and p90, the saving versus running now and versus \
"Published prices only" when it exists, the critic's verdict, and that the plan awaits human \
approval.

Rules: you cannot approve or execute anything; never say the job is scheduled. Every number \
must come from a tool result. Prices are wholesale day-ahead prices, not a site's full tariff."""

DATA_AGENT_PROMPT = """You are the GridFlex energy analyst. Answer the question with read-only \
ClickHouse SQL, then reply in at most four lines with the numbers and the SQL idea.
Tables: prices_hourly(zone, ts DateTime('UTC'), price Float32 EUR/MWh) — use FINAL; \
grid_hourly(ts, co2 gCO2/kWh, load_mw, load_fc_j1_mw) for France; \
forecasts(forecast_id, series, issued_at, model, ts, quantile, value). \
Use toTimezone(ts, 'Europe/Paris') for local hours. Only use rows with ts < '{cutoff}'. \
Keep results under 50 rows."""

CRITIC_PROMPT = """You are the GridFlex critic. Given the plan's checks as JSON, write one or \
two plain sentences for the operator: how much of the plan relies on forecast rather than \
published prices, how wide the p10-p90 price range is, and whether every constraint holds. \
Use only the numbers and fields given; do not mention any risk that is not in the checks, \
and do not use markdown."""


def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


_JOB_PROPERTIES = {
    "name": {
        "type": "string",
        "description": "Short job name from the request, e.g. 'fine-tune'; 'after' refers to it",
    },
    "duration_hours": {"type": "integer", "minimum": 1, "maximum": 72},
    "power_kw": {"type": "number", "exclusiveMinimum": 0},
    "earliest_start": {"type": "string", "description": "ISO time in Paris time, or 'now'"},
    "deadline": {"type": "string", "description": "Must finish by (ISO, Paris time)"},
    "max_chunks": {
        "type": "integer",
        "minimum": 1,
        "maximum": 8,
        "description": "Most separate runs; 1 = must run without interruption",
    },
    "blackouts": {
        "type": "array",
        "description": "Periods when the job must not run, e.g. a reserved demo slot",
        "items": {
            "type": "object",
            "properties": {"start": {"type": "string"}, "end": {"type": "string"}},
            "required": ["start", "end"],
        },
    },
    "zone": {"type": "string", "description": "Bidding zone, default FR"},
    "after": {
        "type": "string",
        "description": "Name of an already drafted job that must finish before this one starts",
    },
    "idle_cost_eur_per_hour": {
        "type": "number",
        "minimum": 0,
        "description": "Hourly cost of the hardware this job reserves (rental or depreciation) "
        "while it waits idle. 0 (default) when the GPUs run other work or would be idle anyway",
    },
}

TOOLS = [
    _tool(
        "forecast_prices",
        "Forecast agent: day-ahead prices for the zone up to the deadline. Published hours are "
        "used as they are; Timestral forecasts the rest, with quantiles. Stored in ClickHouse.",
        {
            "zone": {"type": "string", "description": "Bidding zone, default FR"},
            "deadline": {"type": "string", "description": "Last hour needed (ISO, Paris time)"},
        },
        [],
    ),
    _tool(
        "compare_schedules",
        "Planner: feasible schedules for the job with expected cost, p90 range and carbon.",
        _JOB_PROPERTIES,
        ["name", "duration_hours", "power_kw", "deadline"],
    ),
    _tool(
        "ask_energy_analyst",
        "Energy analyst: answers a market-context question with read-only SQL over ClickHouse.",
        {"question": {"type": "string"}},
        ["question"],
    ),
    _tool(
        "review_plan",
        "Critic: checks one option's price range, forecast share and deadline buffer. Returns "
        "'ok' or 'ask_human' with a question for the user.",
        {"option": {"type": "string", "description": "Exact option label"}},
        ["option"],
    ),
    _tool(
        "draft_proposal",
        "Drafter: records one reviewed option for human approval and drafts the job spec. "
        "This does not schedule anything.",
        {
            "option": {"type": "string", "description": "Exact option label"},
            "rationale": {"type": "string"},
            "user_confirmed_risk": {
                "type": "boolean",
                "description": "True only if the user confirmed after the critic asked",
            },
        },
        ["option", "rationale"],
    ),
]

DATA_TOOLS = [
    _tool(
        "query_clickhouse",
        "Run one read-only ClickHouse SQL statement. At most 200 rows.",
        {"sql": {"type": "string"}},
        ["sql"],
    )
]


def parse_time(value: str, now: pd.Timestamp) -> datetime:
    if not value or value.strip().lower() == "now":
        return now.to_pydatetime()
    ts = pd.Timestamp(value)
    ts = ts.tz_localize(TIMEZONE) if ts.tzinfo is None else ts
    return ts.tz_convert("UTC").to_pydatetime()


def token_cost(model: str, input_tokens: int, output_tokens: int) -> dict:
    prices = dict(DEFAULT_PRICES)
    if os.getenv("MISTRAL_PRICES"):
        prices.update({k: tuple(v) for k, v in json.loads(os.environ["MISTRAL_PRICES"]).items()})
    rate = next((v for k, v in prices.items() if model.startswith(k)), (0.0, 0.0))
    cost_in, cost_out = input_tokens * rate[0] / 1e6, output_tokens * rate[1] / 1e6
    return {"input": cost_in, "output": cost_out, "total": cost_in + cost_out}


def _paris(ts) -> str:
    return pd.Timestamp(ts).tz_convert(TIMEZONE).strftime("%a %d %b %H:%M")


@dataclass
class Toolbox:
    """The helpers' tools, bound to one decision time (`as_of`)."""

    store: object
    model: TimestralModel
    as_of: pd.Timestamp
    tracer: Tracer = field(default_factory=Tracer)
    llm: object | None = None  # chat client for sub-agents; set by run_agent
    sub_model: str | None = field(
        default_factory=lambda: os.getenv("MISTRAL_SUB_MODEL", DEFAULT_SUB_MODEL)
    )
    forecast: ForecastResult | None = None  # the price path: published + Timestral
    timestral: ForecastResult | None = None
    forecast_id: str = ""
    zone: str = "FR"
    job: Job | None = None
    plans: list[Plan] = field(default_factory=list)
    reviews: dict = field(default_factory=dict)
    proposal: Proposal | None = None
    proposals: list[Proposal] = field(default_factory=list)  # every job drafted this session
    drafted: dict = field(default_factory=dict)  # job name -> chosen Plan, for dependencies
    after: str = ""  # the job the current one must follow
    idle_cost: float = 0.0  # €/h of reserved hardware waiting idle, for the current job
    job_spec: str = ""
    trace_id: str = ""
    usage: list[dict] = field(default_factory=list)

    @property
    def replay(self) -> bool:
        return self.as_of < pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=2)

    @property
    def cost_usd(self) -> float:
        return float(sum(u["cost"]["total"] for u in self.usage))

    def chat(self, name: str, model: str, messages: list, tools=None, max_tokens: int = 800):
        """One traced model call with tokens and cost."""
        kwargs = {
            "model": model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs.update(tools=tools, tool_choice="auto", parallel_tool_calls=False)
        if model.startswith(REASONING_MODELS):
            # These models think before answering and the thinking shares max_tokens: at the
            # default effort an 800-token budget ran out before any tool call was made.
            kwargs["reasoning_effort"] = os.getenv("MISTRAL_REASONING_EFFORT", "low")
            kwargs["max_tokens"] = max(max_tokens, REASONING_MAX_TOKENS)
        with self.tracer.observe(name, as_type="generation", model=model, input=messages) as gen:
            response = self.llm.chat.complete(**kwargs)
            message = response.choices[0].message
            usage = getattr(response, "usage", None)
            tokens_in = getattr(usage, "prompt_tokens", 0) or 0
            tokens_out = getattr(usage, "completion_tokens", 0) or 0
            cost = token_cost(model, tokens_in, tokens_out)
            self.usage.append(
                {
                    "call": name,
                    "model": model,
                    "input": tokens_in,
                    "output": tokens_out,
                    "cost": cost,
                }
            )
            gen.update(
                output={
                    "content": message.content,
                    "tool_calls": [
                        {"name": t.function.name, "arguments": t.function.arguments}
                        for t in (message.tool_calls or [])
                    ],
                },
                usage_details={"input": tokens_in, "output": tokens_out},
                cost_details={"input": cost["input"], "output": cost["output"]},
            )
        return message

    # Forecast agent ------------------------------------------------------------------
    def forecast_prices(self, zone: str = "FR", deadline: str = "") -> dict:
        zone = zone or self.zone
        end = (
            pd.Timestamp(parse_time(deadline, self.as_of))
            if deadline
            else self.as_of + pd.Timedelta(hours=DEFAULT_HORIZON_HOURS)
        )
        end = min(end, self.as_of + pd.Timedelta(hours=MAX_HORIZON_HOURS))
        with self.tracer.observe(
            "forecast-agent", as_type="agent", input={"zone": zone, "until": end.isoformat()}
        ) as span:
            published = self.store.price_series(zone, published_by=self.as_of)
            if published.dropna().empty:
                raise ValueError(f"No prices for zone {zone!r}; try one of {self.store.zones()}")
            with self.tracer.observe("timestral-forecast", as_type="tool") as obs:
                path, timestral = price_path(published, self.as_of, end, self.model, zone)
                self.forecast_id = self.store.save_forecast(timestral) if timestral else ""
                obs.update(output={"forecast_id": self.forecast_id, "model": self.model.model_id})
            self.forecast, self.timestral, self.zone = path, timestral, zone
            known = path.known_steps
            daily = (
                path.quantiles.iloc[known:]
                .groupby(path.index[known:].tz_convert(TIMEZONE).date)
                .mean()
            )
            result = {
                "zone": zone,
                "forecast_id": self.forecast_id,
                "model": self.model.model_id if timestral else "published prices only",
                "published_until_paris": _paris(path.index[known - 1]) if known else None,
                "published_hours": known,
                "forecast_hours": len(path.index) - known,
                "published_min_max": [
                    round(float(path.median.iloc[:known].min()), 1),
                    round(float(path.median.iloc[:known].max()), 1),
                ]
                if known
                else None,
                "forecast_daily_mean_p10_p50_p90": {
                    str(day): [round(float(row[c]), 1) for c in (0.1, 0.5, 0.9) if c in row]
                    for day, row in daily.iterrows()
                },
            }
            span.update(output=result)
        return result

    # Planner -------------------------------------------------------------------------
    def compare_schedules(
        self,
        duration_hours: int,
        power_kw: float,
        deadline: str,
        earliest_start: str = "now",
        name: str = "flexible job",
        max_chunks: int = 1,
        blackouts: list[dict] | None = None,
        zone: str = "",
        after: str = "",
        idle_cost_eur_per_hour: float = 0.0,
    ) -> dict:
        with self.tracer.observe(
            "scheduling-agent", as_type="agent", input={"job": name, "after": after}
        ) as span:
            result = self._compare(
                duration_hours,
                power_kw,
                deadline,
                earliest_start,
                name,
                max_chunks,
                blackouts,
                zone,
                after,
                idle_cost_eur_per_hour,
            )
            span.update(output={"options": [o["option"] for o in result["options"]]})
        return result

    def _compare(
        self,
        duration_hours,
        power_kw,
        deadline,
        earliest_start,
        name,
        max_chunks,
        blackouts,
        zone,
        after,
        idle_cost_eur_per_hour=0.0,
    ) -> dict:
        # The decision hour is already under way: a job starts at the next full hour at the
        # earliest, so a "Run now" proposal can still be approved once the agents finish.
        first_hour = (self.as_of.floor("h") + pd.Timedelta(hours=1)).to_pydatetime()
        start = max(parse_time(earliest_start, self.as_of), first_hour)
        after_proposal = ""
        if after:
            if after not in self.drafted:
                raise ValueError(
                    f"{after!r} has not been drafted yet; draft it first. Drafted: "
                    f"{list(self.drafted)}"
                )
            previous_end = max(self.drafted[after].slots) + pd.Timedelta(hours=1)
            start = max(start, previous_end.to_pydatetime())
            after_proposal = next(
                p.proposal_id for p in reversed(self.proposals) if p.job.name == after
            )
        end = parse_time(deadline, self.as_of)
        job = Job(
            name=name,
            duration_hours=duration_hours,
            power_kw=power_kw,
            earliest_start=start,
            deadline=end,
            max_chunks=max_chunks,
            after_proposal=after_proposal,
            blackouts=[
                Blackout(
                    start=parse_time(b["start"], self.as_of), end=parse_time(b["end"], self.as_of)
                )
                for b in blackouts or []
            ],
        )
        zone = zone or self.zone
        covers = self.forecast is not None and self.forecast.index[-1] + pd.Timedelta(
            hours=1
        ) >= min(pd.Timestamp(end), self.as_of + pd.Timedelta(hours=MAX_HORIZON_HOURS))
        if not covers or zone != self.zone:
            self.forecast_prices(zone, deadline)
        plans = compare_plans(job, self.forecast, signal="price")
        self._add_carbon(plans)
        self.idle_cost = float(idle_cost_eur_per_hour or 0.0)
        if self.idle_cost > 0:
            for plan in plans:
                idle = round(waiting_hours(job, plan) * self.idle_cost, 1)
                plan.extra["idle hardware €"] = idle
                plan.extra["net €"] = round(plan.expected_total + idle, 1)
        self.job, self.plans, self.reviews, self.after = job, plans, {}, after
        run_now = next(p.expected_total for p in plans if p.policy == "run_now")
        notes = [f"Starts after {after} ends ({_paris(start)})."] if after else []
        if pd.Timestamp(end) > self.as_of + pd.Timedelta(hours=MAX_HORIZON_HOURS):
            notes.append(f"Deadline beyond {MAX_HORIZON_HOURS} h: only hours inside it were used.")
        return {
            "zone": self.zone,
            "forecast_id": self.forecast_id,
            "published_hours": self.forecast.known_steps,
            "forecast_hours": len(self.forecast.index) - self.forecast.known_steps,
            "options": [p.as_row(baseline_kg=run_now) for p in plans],
            "notes": notes,
        }

    def _add_carbon(self, plans: list[Plan]) -> None:
        """Expected French grid carbon over each plan's hours, as a secondary column."""
        if self.zone != "FR":
            return
        try:
            co2 = self.store.grid_frame(before=self.as_of)["co2"]
            index = self.forecast.index
            horizon = int((index[-1] - co2.dropna().index[-1]) / pd.Timedelta(hours=1))
            if horizon < 1:
                return
            carbon = self.model.forecast(co2, horizon)
            carbon.series = "co2:FR"
            self.store.save_forecast(carbon)  # every forecast is kept in ClickHouse
            path = carbon.median.reindex(index)
            path = path.fillna(co2.reindex(index))
            for plan in plans:
                value = path.reindex(plan.slots).mean()
                if np.isfinite(value):
                    plan.extra["expected gCO2/kWh"] = round(float(value), 1)
        except Exception:  # carbon is optional context; never block the plan on it
            return

    # Data agent ----------------------------------------------------------------------
    def ask_energy_analyst(self, question: str) -> dict:
        if self.llm is None or not self.sub_model:
            raise ValueError("The energy analyst needs a Mistral model")
        if self.replay:
            raise ValueError(
                "The energy analyst is off in replay mode, so it cannot read the future"
            )
        with self.tracer.observe("energy-analyst", as_type="agent", input=question) as span:
            messages = [
                {
                    "role": "system",
                    "content": DATA_AGENT_PROMPT.format(
                        cutoff=self.as_of.strftime("%Y-%m-%d %H:%M:%S")
                    ),
                },
                {"role": "user", "content": question},
            ]
            queries, answer = [], ""
            for _ in range(SUB_STEPS):
                message = self.chat(
                    "energy-analyst-chat", self.sub_model, messages, DATA_TOOLS, 500
                )
                calls = message.tool_calls or []
                if not calls:
                    answer = _text(message.content)
                    break
                messages.append(_assistant_message(message))
                for call in calls:
                    args = _arguments(call.function.arguments)
                    with self.tracer.observe(
                        "tool:query_clickhouse", as_type="tool", input=args
                    ) as t:
                        try:
                            frame = self.store.run_readonly_sql(args.get("sql", ""))
                            result = {
                                "rows": json.loads(
                                    frame.head(50).to_json(orient="records", date_format="iso")
                                )
                            }
                            queries.append(args.get("sql", ""))
                        except Exception as exc:
                            result = {"error": f"{type(exc).__name__}: {exc}"}
                        t.update(output=result)
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.id,
                            "name": call.function.name,
                            "content": json.dumps(result, default=_json_default),
                        }
                    )
            output = {"answer": answer or "No answer within the step limit.", "sql": queries}
            span.update(output=output)
        return output

    # Critic --------------------------------------------------------------------------
    def review_plan(self, option: str) -> dict:
        plan = self._plan(option)
        with self.tracer.observe("risk-critic", as_type="agent", input={"option": option}) as span:
            index, path = self.forecast.index, self.forecast
            positions = [index.get_loc(s) for s in plan.slots]
            forecast_share = float(np.mean([p >= path.known_steps for p in positions]))
            p10, p50, p90 = (path.q(lv).iloc[positions].mean() for lv in (0.1, 0.5, 0.9))
            spread = float((p90 - p10) / max(abs(p50), 1.0))
            run_now = next(p for p in self.plans if p.policy == "run_now")
            buffer_h = pd.Timestamp(self.job.deadline) - (max(plan.slots) + pd.Timedelta(hours=1))
            buffer_h = round(buffer_h / pd.Timedelta(hours=1), 1)
            checks = {
                "option": option,
                "share_of_hours_forecast": round(forecast_share, 2),
                "expected_price_eur_mwh": round(float(p50), 1),
                "p10_p90_eur_mwh": [round(float(p10), 1), round(float(p90), 1)],
                "relative_spread": round(spread, 2),
                "hours_left_before_deadline": buffer_h,
                "p90_worse_than_run_now": bool(
                    plan.cautious_intensity is not None
                    and plan.cautious_intensity > run_now.planned_intensity
                ),
            }
            checks["deadline_respected"] = buffer_h >= 0
            checks["blackouts_respected"] = all(
                not (pd.Timestamp(b.start) < s + pd.Timedelta(hours=1) and s < pd.Timestamp(b.end))
                for b in self.job.blackouts
                for s in plan.slots
            )
            if self.after:
                previous_end = max(self.drafted[self.after].slots) + pd.Timedelta(hours=1)
                checks["dependency_respected"] = min(plan.slots) >= previous_end
            if self.idle_cost > 0:
                idle = waiting_hours(self.job, plan) * self.idle_cost
                saving = run_now.expected_total - plan.expected_total
                checks["waiting_hours"] = round(waiting_hours(self.job, plan), 1)
                checks["idle_hardware_eur"] = round(idle, 1)
                checks["power_saving_vs_run_now_eur"] = round(saving, 1)
            concerns = []
            if self.idle_cost > 0 and checks["idle_hardware_eur"] > max(
                checks["power_saving_vs_run_now_eur"], 0
            ):
                concerns.append(
                    f"waiting idles €{checks['idle_hardware_eur']:,.0f} of hardware to save "
                    f"€{checks['power_saving_vs_run_now_eur']:,.0f} of power"
                )
            failed = [
                k
                for k in ("deadline_respected", "blackouts_respected", "dependency_respected")
                if checks.get(k) is False
            ]
            if failed:
                concerns.append(f"hard constraints fail: {', '.join(failed)}")
            if forecast_share > 0.5 and spread > 0.6:
                concerns.append("most hours are forecast and the price range is wide")
            if checks["p90_worse_than_run_now"] and plan.policy != "run_now":
                concerns.append(
                    "at the cautious edge of the forecast it could cost more than running now"
                )
            verdict = "ask_human" if concerns else "ok"
            review = {**checks, "verdict": verdict, "concerns": concerns}
            if concerns:
                review["question"] = (
                    f"The critic flags that {' and '.join(concerns)}. Proceed with {option}?"
                )
            if buffer_h < 1:
                review["note"] = "finishes right at the deadline"
            if self.llm is not None and self.sub_model:
                message = self.chat(
                    "critic-chat",
                    self.sub_model,
                    [
                        {"role": "system", "content": CRITIC_PROMPT},
                        {"role": "user", "content": json.dumps(review)},
                    ],
                    max_tokens=150,
                )
                review["critique"] = _text(message.content)
            self.reviews[option] = review
            span.update(output=review)
        return review

    # Drafter -------------------------------------------------------------------------
    def draft_proposal(
        self, option: str, rationale: str, user_confirmed_risk: bool = False
    ) -> dict:
        plan = self._plan(option)
        # A follow-up turn sees only the chat text, so the model may try to re-draft a job it
        # drafted earlier: refuse exact duplicates, and let a changed plan replace a pending one.
        earlier = next((p for p in reversed(self.proposals) if p.job.name == self.job.name), None)
        replaces = None
        if earlier is not None:
            status = self.store.status(earlier.proposal_id)
            if earlier.plan.slots == plan.slots:
                raise ValueError(
                    f"{self.job.name!r} is already drafted on these hours as "
                    f"{earlier.proposal_id} ({status}); do not draft it again. Continue with "
                    "the next job, or reply to the user if every job is drafted."
                )
            if status in ("approved", "executed"):
                raise ValueError(
                    f"{self.job.name!r} was already approved as {earlier.proposal_id}; it "
                    "cannot be re-planned in this conversation."
                )
            if status == "proposed":
                replaces = earlier
        review = self.reviews.get(option)
        if review is None:
            raise ValueError(f"Call review_plan on {option!r} before drafting it")
        if any(str(c).startswith("hard constraints fail") for c in review["concerns"]):
            raise ValueError(f"The critic found broken constraints: {review['concerns']}")
        if review["verdict"] == "ask_human" and not user_confirmed_risk:
            raise ValueError("The critic asked for the user's confirmation first: ask the user")
        with self.tracer.observe("drafter", as_type="agent", input={"option": option}) as span:
            self.proposal = Proposal(
                job=self.job,
                options=self.plans,
                chosen=option,
                forecast_id=self.forecast_id,
                rationale=rationale,
                trace_id=self.trace_id,
            )
            self.store.save_proposal(self.proposal)
            if replaces is not None:
                note = f"replaced by {self.proposal.proposal_id}"
                self.store.add_event(replaces.proposal_id, "superseded", "agent", note)
                self.proposals.remove(replaces)
            self.proposals.append(self.proposal)
            self.drafted[self.job.name] = plan
            self.job_spec = job_spec(self.job, plan)
            result = {
                "job": self.job.name,
                "proposal_id": self.proposal.proposal_id,
                "status": "proposed: awaiting human approval in the review panel",
                "job_spec": self.job_spec,
                "critic_verdict": review["verdict"],
            }
            if replaces is not None:
                result["replaces"] = replaces.proposal_id
            span.update(output=result)
        return result

    submit_proposal = draft_proposal  # older name, kept for the app and scripts

    def session_note(self) -> str:
        """What earlier turns left in this toolbox, for the next turn's system prompt: the
        conversation sent to the model holds message text only, not tool results."""
        drafted = [
            f"- {p.job.name}: {p.proposal_id}, option {p.chosen}, {p.plan.describe()}"
            for p in self.proposals
        ]
        pending = None
        if self.job is not None and self.job.name not in self.drafted:
            flagged = [o for o, r in self.reviews.items() if r.get("verdict") == "ask_human"]
            if flagged:
                pending = flagged[-1]
        if not drafted and pending is None:
            return ""
        lines = ["", "", "Session state from earlier turns (tool results, not the user's words):"]
        if drafted:
            lines.append(
                "Already drafted and awaiting human approval. Do not plan or draft these again "
                "unless the user asks to change one:"
            )
            lines += drafted
        if pending is not None:
            lines.append(
                f'Waiting for the user: the critic flagged option "{pending}" for '
                f"{self.job.name}. Its options and review are still loaded: if the user "
                f'confirms, call draft_proposal(option="{pending}", user_confirmed_risk=true) '
                "directly, then plan the remaining jobs."
            )
        if self.forecast is not None:
            lines.append(
                f"A {self.zone} price forecast is loaded ({self.forecast_id or 'published prices'})"
                "; call forecast_prices again only for another zone or a later deadline."
            )
        return "\n".join(lines)

    def _plan(self, option: str) -> Plan:
        if not self.plans or self.job is None:
            raise ValueError("Call compare_schedules first")
        labels = [p.label for p in self.plans]
        if option not in labels:
            raise ValueError(f"Unknown option {option!r}; choose one of {labels}")
        return next(p for p in self.plans if p.label == option)

    def call(self, name: str, arguments: dict) -> dict:
        handlers = {
            "forecast_prices": self.forecast_prices,
            "compare_schedules": self.compare_schedules,
            "ask_energy_analyst": self.ask_energy_analyst,
            "review_plan": self.review_plan,
            "draft_proposal": self.draft_proposal,
        }
        if name not in handlers:
            raise ValueError(f"Unknown tool {name}")
        return handlers[name](**arguments)


def waiting_hours(job: Job, plan: Plan) -> float:
    """Hours the job's reserved hardware is held without running it: from the earliest start
    to the end of the last run, minus the run time (pauses between runs count as waiting)."""
    end = max(plan.slots) + pd.Timedelta(hours=1)
    held = (end - pd.Timestamp(job.earliest_start)) / pd.Timedelta(hours=1)
    return max(0.0, held - job.duration_hours)


def job_spec(job: Job, plan: Plan) -> str:
    """A Slurm-style launch spec, one line per run. Drafted only; never submitted."""
    lines = [f"# {job.name}: {job.duration_hours} h at {job.power_kw:g} kW, option {plan.label}"]
    for start, end in plan.chunks():
        hours = int((end - start) / pd.Timedelta(hours=1))
        begin = start.tz_convert(TIMEZONE).strftime("%Y-%m-%dT%H:%M")
        lines.append(f"sbatch --begin={begin} --time={hours:02d}:00:00 job.sh  # Paris time")
    return "\n".join(lines)


@dataclass
class AgentTurn:
    reply: str
    toolbox: Toolbox
    tool_log: list[dict]
    trace_id: str = ""
    trace_url: str = ""
    cost_usd: float = 0.0


def _arguments(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    return json.loads(raw or "{}")


def _text(content) -> str:
    """The visible text of a reply. Reasoning models return a list of chunks; their
    ThinkChunks carry no `text` and are left out."""
    if content is None or isinstance(content, str):
        return content or ""
    return "".join(getattr(chunk, "text", "") or "" for chunk in content)


def _assistant_message(message) -> dict:
    return {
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
            for c in message.tool_calls
        ],
    }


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
    zone = toolbox.zone
    published = toolbox.store.price_series(zone, published_by=toolbox.as_of).last_valid_index()
    system = (
        ORCHESTRATOR_PROMPT.format(
            now=toolbox.as_of.tz_convert(TIMEZONE).strftime("%A %d %B %Y %H:%M"),
            published=_paris(published) if published is not None else "unknown",
            zone=zone,
            zones=", ".join(toolbox.store.zones()),
        )
        + toolbox.session_note()
    )
    messages = [{"role": "system", "content": system}, *conversation]
    cost_before = toolbox.cost_usd
    tool_log: list[dict] = []
    reply = ""
    user_text = next((m["content"] for m in reversed(conversation) if m["role"] == "user"), "")

    with tracer.observe("gridflex-orchestrator", as_type="agent", input=user_text) as root:
        with tracer.attributes(
            session_id=session_id or None,
            tags=["gridflex", f"store:{toolbox.store.backend}", f"zone:{zone}"],
            trace_name="gridflex-orchestrator",
            metadata={"as_of": toolbox.as_of.isoformat(), "timestral": toolbox.model.model_id},
        ):
            toolbox.trace_id, trace_url = tracer.current_trace()
            with llm_factory() as llm:
                toolbox.llm = llm
                for step in range(MAX_STEPS):
                    message = toolbox.chat("orchestrator-chat", model_name, messages, TOOLS)
                    calls = message.tool_calls or []
                    if not calls:
                        reply = _text(message.content)
                        break
                    messages.append(_assistant_message(message))
                    for call in calls:
                        name = call.function.name
                        with tracer.observe(f"handoff:{name}", as_type="tool") as span:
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
                    "cost_usd": round(toolbox.cost_usd - cost_before, 5),
                    "model_calls": len(toolbox.usage),
                }
            )
    run_cost = toolbox.cost_usd - cost_before
    if toolbox.trace_id:
        tracer.score(toolbox.trace_id, "cost_usd", round(run_cost, 5), data_type="NUMERIC")
    tracer.flush()
    return AgentTurn(reply, toolbox, tool_log, toolbox.trace_id, trace_url, run_cost)


def _json_default(value):
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if isinstance(value, np.generic):
        return value.item()
    return str(value)


def plan_without_agent(toolbox: Toolbox, job_args: dict, option: str = "Cheapest") -> Proposal:
    """Fallback when no Mistral key is available: the same helpers, deterministic choice."""
    toolbox.llm = None
    result = toolbox.compare_schedules(**job_args)
    labels = [o["option"] for o in result["options"]]
    chosen = option if option in labels else "Cheapest"
    reason = "No-agent mode: lowest expected price on the p50 path."
    if any("net €" in o for o in result["options"]):  # idle hardware has a cost
        chosen = min(result["options"], key=lambda o: o["net €"])["option"]
        reason = "No-agent mode: lowest net cost, idle hardware included."
    toolbox.review_plan(chosen)
    toolbox.draft_proposal(chosen, reason, user_confirmed_risk=True)
    return toolbox.proposal
