"""GridFlex web API: the dashboard's backend. Contract: web/API.md.

uv run uvicorn api.server:app --host 127.0.0.1 --port 8600

Thin layer over the existing code: the orchestrator and helpers (aot/agent.py), the price
path (aot/prices.py), the store (aot/store.py) and the approval gate (aot/approval.py). It
adds no decision logic. Approval stays human-only and is enforced by aot.approval.approve.
"""

from __future__ import annotations

import json
import math
import os
import threading
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from aot import TIMEZONE, grid, prices
from aot.agent import Toolbox, job_spec, run_agent
from aot.approval import ApprovalError, approve, reject
from aot.forecasting import TimestralModel
from aot.prices import price_path
from aot.store import open_store
from aot.tracing import Tracer
from scripts.clients import ROOT, load_config

load_config()
WEB = ROOT / "web"
ARTIFACTS = ROOT / "artifacts"
HOUR = pd.Timedelta(hours=1)
AGENTS = {
    "forecast_prices": "Forecast agent",
    "compare_schedules": "Scheduling agent",
    "ask_energy_analyst": "Energy analyst",
    "review_plan": "Risk critic",
    "draft_proposal": "Drafter",
}
RISKS = ("Cheapest", "Cheapest with buffer", "Safest (p90)")

STORE = open_store(grid.load_hourly, prices.load)
STORE.ensure_schema()
MODEL = TimestralModel()
TRACER = Tracer()
LOCK = threading.Lock()  # one heavy job at a time: agent runs, re-plans, forecasts
SESSIONS: dict[str, dict] = {}
_CACHE: dict = {}


# ---------- helpers ----------
def jsonable(value):
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, pd.Timestamp):
        if pd.isna(value):
            return None
        ts = value if value.tzinfo else value.tz_localize("UTC")
        return ts.tz_convert("UTC").isoformat()
    if isinstance(value, datetime):
        return jsonable(pd.Timestamp(value))
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def ok(data, status: int = 200) -> Response:
    return Response(json.dumps(jsonable(data)), status_code=status, media_type="application/json")


def error(message: str, status: int = 400) -> Response:
    return ok({"error": message}, status)


def live_now() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC").floor("h")


def decision_time(value) -> tuple[pd.Timestamp, bool]:
    """Live (empty) or a replay moment (ISO; no offset means Paris time)."""
    if not value:
        return live_now(), False
    ts = pd.Timestamp(value)
    ts = ts.tz_localize(TIMEZONE) if ts.tzinfo is None else ts
    ts = ts.tz_convert("UTC").floor("h")
    if ts > live_now() - pd.Timedelta(days=4):
        raise ValueError("Replay needs a moment at least 4 days ago")
    return ts, True


def round1(v):
    return None if v is None or not math.isfinite(float(v)) else round(float(v), 1)


def chunks_of(slots) -> list[list[pd.Timestamp]]:
    runs: list[list[pd.Timestamp]] = []
    for s in sorted(
        pd.Timestamp(x) if pd.Timestamp(x).tzinfo else pd.Timestamp(x).tz_localize("UTC")
        for x in slots
    ):
        if runs and s - runs[-1][1] == pd.Timedelta(0):
            runs[-1][1] = s + HOUR
        else:
            runs.append([s, s + HOUR])
    return runs


def describe(runs) -> str:
    return " + ".join(
        f"{a.tz_convert(TIMEZONE):%a %d %b %H:%M}–{b.tz_convert(TIMEZONE):%H:%M}" for a, b in runs
    )


# ---------- market ----------
def market(zone: str, as_of: pd.Timestamp, hours: int = 72) -> dict:
    key = ("market", zone, as_of, hours)
    if key in _CACHE:
        return _CACHE[key]
    published = STORE.price_series(zone, published_by=as_of)
    if published.dropna().empty:
        raise ValueError(f"No prices for zone {zone}")
    past = published[
        (published.index >= as_of - pd.Timedelta(hours=48)) & (published.index < as_of)
    ]
    with LOCK:
        path, _ = price_path(published, as_of, as_of + pd.Timedelta(hours=hours), MODEL, zone)
    replay = as_of < live_now() - pd.Timedelta(hours=2)
    actual = STORE.price_series(zone) if replay else None
    rows = [
        {
            "t": ts,
            "kind": "past",
            "p50": round1(v),
            "p10": None,
            "p90": None,
            "actual": round1(v) if replay else None,
        }
        for ts, v in past.dropna().items()
    ]
    for i, ts in enumerate(path.index):
        rows.append(
            {
                "t": ts,
                "kind": "published" if i < path.known_steps else "forecast",
                "p10": round1(path.q(0.1).iloc[i]),
                "p50": round1(path.q(0.5).iloc[i]),
                "p90": round1(path.q(0.9).iloc[i]),
                "actual": round1(actual.get(ts))
                if actual is not None and ts in actual.index
                else None,
            }
        )
    data = {
        "zone": zone,
        "as_of": as_of,
        "replay": replay,
        "published_until": published.dropna().index[-1],
        "model": MODEL.model_id,
        "rows": rows,
    }
    _CACHE[key] = data
    return data


# ---------- sessions ----------
def get_session(sid: str, zone: str, as_of: pd.Timestamp, replay: bool) -> dict:
    s = SESSIONS.get(sid)
    stale = s is not None and (
        s["zone"] != zone
        or s["replay"] != replay
        or (replay and s["as_of"] != as_of)
        or (not replay and as_of - s["as_of"] > HOUR)
    )
    if s is None or stale:
        tb = Toolbox(store=STORE, model=MODEL, as_of=as_of, tracer=TRACER, zone=zone)
        s = {
            "id": sid,
            "toolbox": tb,
            "zone": zone,
            "as_of": as_of,
            "replay": replay,
            "conversation": [],
            "chat": [],
            "turn": None,
            "plans": {},
            "reviews": {},
            "meta": {},
            "colors": {},
            "timings": [],
            "pending_review": None,
        }
        original = tb.call

        def timed_call(name, arguments, _s=s, _orig=original):
            started = time.perf_counter()
            try:
                result = _orig(name, arguments)
                capture(_s, name, arguments, result)
                return result
            finally:
                _s["timings"].append((name, (time.perf_counter() - started) * 1000))

        tb.call = timed_call
        SESSIONS[sid] = s
    return s


def capture(s: dict, name: str, arguments: dict, result: dict) -> None:
    """Snapshot what each helper produced, per job, for the dashboard."""
    tb = s["toolbox"]
    if name == "compare_schedules" and tb.job is not None:
        job = tb.job.name
        s["colors"].setdefault(job, len(s["colors"]) % 4)
        s["meta"][job] = {
            "after": arguments.get("after") or None,
            "idle_cost": float(arguments.get("idle_cost_eur_per_hour") or 0),
        }
        s["plans"][job] = [plan_row(p, tb) for p in tb.plans]
    if name == "review_plan" and tb.job is not None:
        s["reviews"][(tb.job.name, arguments.get("option"))] = result


def plan_row(p, tb) -> dict:
    run_now = next((q for q in tb.plans if q.policy == "run_now"), None)
    energy = p.power_kw * len(p.slots) / 1000
    return {
        "option": p.label,
        "policy": p.policy,
        "when": p.describe(),
        "chunks": [[a, b] for a, b in p.chunks()],
        "expected_eur_mwh": round1(p.planned_intensity),
        "p90_eur_mwh": round1(p.cautious_intensity) if p.cautious_intensity is not None else None,
        "expected_eur": round1(p.expected_total),
        "p90_eur": round1(p.cautious_intensity * energy)
        if p.cautious_intensity is not None
        else None,
        "vs_run_now_pct": round1(100 * (p.expected_total / run_now.expected_total - 1))
        if run_now and run_now.expected_total
        else None,
        "saving_eur": round1(run_now.expected_total - p.expected_total) if run_now else None,
        "idle_eur": p.extra.get("idle hardware €"),
        "net_eur": p.extra.get("net €"),
        "gco2_kwh": p.extra.get("expected gCO2/kWh"),
        "note": "; ".join(p.notes),
        "chosen": False,
    }


def steps_from(s: dict, tool_log: list[dict]) -> list[dict]:
    timings = list(s["timings"])
    steps = []
    for i, entry in enumerate(tool_log):
        name, result, args = entry["tool"], entry["result"], entry["arguments"]
        ms = timings[i][1] if i < len(timings) else None
        if not entry["ok"]:
            summary = str(result.get("error", ""))[:140]
        elif name == "forecast_prices":
            summary = (
                f"{result.get('published_hours')} published h + "
                f"{result.get('forecast_hours')} forecast h, {result.get('model')}"
            )
        elif name == "compare_schedules":
            summary = f"{args.get('name', 'job')}: {len(result.get('options', []))} options"
        elif name == "review_plan":
            summary = f"{args.get('option')}: {result.get('verdict')}"
        elif name == "draft_proposal":
            summary = f"{result.get('job')} → {result.get('proposal_id')}"
        else:
            summary = str(result.get("answer", ""))[:140]
        steps.append(
            {
                "agent": AGENTS.get(name, name),
                "tool": name,
                "ok": entry["ok"],
                "ms": round(ms) if ms is not None else None,
                "summary": summary,
            }
        )
    return steps


def proposal_detail(s: dict, p) -> dict:
    """One drafted proposal of a session, with the critic's checks and the scheduler command."""
    plan = p.plan
    energy = plan.power_kw * len(plan.slots) / 1000
    review = s["reviews"].get((p.job.name, p.chosen)) or {}
    meta = s["meta"].get(p.job.name, {})
    return {
        "proposal_id": p.proposal_id,
        "after": meta.get("after"),
        "deadline": p.job.deadline,
        "power_kw": plan.power_kw,
        "energy_mwh": round(energy, 3),
        "job": p.job.name,
        "color": s["colors"].get(p.job.name, 0),
        "option": p.chosen,
        "chunks": [[a, b] for a, b in plan.chunks()],
        "when": plan.describe(),
        "expected_eur": round1(plan.expected_total),
        "p90_eur": round1(plan.cautious_intensity * energy)
        if plan.cautious_intensity is not None
        else None,
        "run_now_eur": round1(p.run_now_total),
        "saving_eur": round1(p.run_now_total - plan.expected_total),
        "net_eur": plan.extra.get("net €"),
        "status": STORE.status(p.proposal_id),
        "rationale": p.rationale,
        "job_spec": job_spec(p.job, plan),
        "review": {
            k: review.get(k)
            for k in (
                "verdict",
                "concerns",
                "question",
                "critique",
                "note",
                "deadline_respected",
                "blackouts_respected",
                "dependency_respected",
                "idle_hardware_eur",
                "power_saving_vs_run_now_eur",
                "relative_spread",
                "share_of_hours_forecast",
                "p10_p90_eur_mwh",
            )
        },
    }


def state(s: dict, extra: dict | None = None) -> dict:
    tb = s["toolbox"]
    proposals, jobs = [], []
    chosen = {}
    for p in tb.proposals:
        chosen[p.job.name] = p.chosen
        proposals.append(proposal_detail(s, p))
    named = {p.job.name: p.job for p in tb.proposals}
    if tb.job is not None:
        named.setdefault(tb.job.name, tb.job)
    for name, job in named.items():
        meta = s["meta"].get(name, {})
        jobs.append(
            {
                "name": name,
                "duration_hours": job.duration_hours,
                "power_kw": job.power_kw,
                "earliest_start": job.earliest_start,
                "deadline": job.deadline,
                "max_chunks": job.max_chunks,
                "blackouts": [[b.start, b.end] for b in job.blackouts],
                "after": meta.get("after"),
                "idle_cost": meta.get("idle_cost", 0),
                "color": s["colors"].setdefault(name, len(s["colors"]) % 4),
                "drafted": name in chosen,
            }
        )
    plans = {}
    for job, rows in s["plans"].items():
        plans[job] = [dict(r, chosen=r["option"] == chosen.get(job)) for r in rows]
    deadlines = [pd.Timestamp(j["deadline"]) for j in jobs]
    hours = 72
    if deadlines:
        need = math.ceil((max(deadlines) - s["as_of"]) / HOUR) + 2
        hours = int(min(96, max(72, need)))
    try:
        mkt = market(s["zone"], s["as_of"], hours)
    except ValueError as exc:
        mkt = {"error": str(exc)}
    data = {
        "session": s["id"],
        "zone": s["zone"],
        "as_of": s["as_of"],
        "replay": s["replay"],
        "chat": s["chat"],
        "reply": next((m["content"] for m in reversed(s["chat"]) if m["role"] == "assistant"), ""),
        "turn": s["turn"],
        "market": mkt,
        "jobs": jobs,
        "plans": plans,
        "proposals": proposals,
        "pending_review": s["pending_review"],
    }
    if extra:
        data.update(extra)
    return data


# ---------- routes ----------
_HEALTH: dict = {}


def status(request: Request) -> Response:
    now = time.time()
    if now - _HEALTH.get("at", 0) > 30:
        clickhouse = False
        if STORE.backend == "clickhouse":
            try:
                STORE.client.query("SELECT 1")
                clickhouse = True
            except Exception:
                clickhouse = False
        _HEALTH.update(at=now, clickhouse=clickhouse)
    return ok(
        {
            "now": pd.Timestamp.now(tz="UTC"),
            "zones": STORE.zones(),
            "default_zone": "FR",
            "model": MODEL.model_id,
            "store": STORE.backend,
            "services": {
                "clickhouse": _HEALTH["clickhouse"],
                "mistral": bool(os.getenv("MISTRAL_API_KEY")),
                "langfuse": TRACER.enabled,
            },
        }
    )


def market_route(request: Request) -> Response:
    q = request.query_params
    try:
        as_of, _ = decision_time(q.get("as_of"))
        hours = int(min(96, max(24, int(q.get("hours") or 72))))
        return ok(market(q.get("zone") or "FR", as_of, hours))
    except ValueError as exc:
        return error(str(exc))


async def plan_route(request: Request) -> Response:
    body = await request.json()
    message = (body.get("message") or "").strip()
    if not message:
        return error("Write a request first")
    try:
        as_of, replay = decision_time(body.get("as_of"))
    except ValueError as exc:
        return error(str(exc))
    s = get_session(body.get("session") or "default", body.get("zone") or "FR", as_of, replay)
    settings = []
    risk = body.get("risk") or "Cheapest"
    if risk != "Cheapest":
        settings.append(f'Risk preference: prefer the option "{risk}".')
    idle = float(body.get("idle_cost") or 0)
    if idle > 0:
        settings.append(
            f"Our GPUs would sit idle while the jobs wait: idle hardware cost {idle:g} €/h."
        )
    sent = message + (f"\n\n(Operator settings: {' '.join(settings)})" if settings else "")
    s["chat"].append({"role": "user", "content": message})
    s["conversation"].append({"role": "user", "content": sent})
    s["timings"].clear()
    s["pending_review"] = None
    started = time.perf_counter()
    try:
        with LOCK:
            turn = run_agent(list(s["conversation"]), s["toolbox"], session_id=f"web-{s['id']}")
    except Exception as exc:  # report the failure, keep the session usable
        s["conversation"].pop()
        s["chat"].pop()
        return error(f"The agents could not finish: {type(exc).__name__}: {str(exc)[:200]}", 502)
    s["conversation"].append({"role": "assistant", "content": turn.reply})
    s["chat"].append({"role": "assistant", "content": turn.reply})
    s["turn"] = {
        "cost_usd": round(turn.cost_usd, 5),
        "latency_s": round(time.perf_counter() - started, 1),
        "trace_url": turn.trace_url or None,
        "steps": steps_from(s, turn.tool_log),
    }
    return ok(state(s))


async def replan_route(request: Request) -> Response:
    body = await request.json()
    sid = body.get("session") or "default"
    s = SESSIONS.get(sid)
    try:
        as_of, replay = decision_time(body.get("as_of")) if s is None else (s["as_of"], s["replay"])
    except ValueError as exc:
        return error(str(exc))
    s = get_session(sid, body.get("zone") or (s["zone"] if s else "FR"), as_of, replay)
    job = body.get("job") or {}
    risk = body.get("risk") if body.get("risk") in RISKS else "Cheapest"
    idle = float(job.get("idle_cost") or 0)
    arguments = {
        "name": job.get("name") or "job",
        "duration_hours": int(job.get("duration_hours") or 1),
        "power_kw": float(job.get("power_kw") or 100),
        "deadline": job.get("deadline"),
        "earliest_start": job.get("earliest_start") or "now",
        "max_chunks": int(job.get("max_chunks") or 1),
        "blackouts": [{"start": a, "end": b} for a, b in job.get("blackouts") or []],
        "idle_cost_eur_per_hour": idle,
    }
    if job.get("after"):
        arguments["after"] = job["after"]
    tb = s["toolbox"]
    s["timings"].clear()
    started = time.perf_counter()
    log = []
    notice = None
    try:
        with LOCK:
            result = tb.call("compare_schedules", arguments)
            log.append(
                {"tool": "compare_schedules", "ok": True, "arguments": arguments, "result": result}
            )
            options = result["options"]
            labels = [o["option"] for o in options]
            if idle > 0:
                option = min(options, key=lambda o: o.get("net €", math.inf))["option"]
            else:
                option = risk if risk in labels else "Cheapest"
            review = tb.call("review_plan", {"option": option})
            log.append(
                {
                    "tool": "review_plan",
                    "ok": True,
                    "arguments": {"option": option},
                    "result": review,
                }
            )
            if review.get("verdict") == "ask_human" and not body.get("confirm"):
                s["pending_review"] = {
                    "job": arguments["name"],
                    "option": option,
                    "question": review.get("question"),
                    "concerns": review.get("concerns"),
                }
            else:
                s["pending_review"] = None
                try:
                    draft = tb.call(
                        "draft_proposal",
                        {
                            "option": option,
                            "rationale": f"Re-planned in the dashboard with preference {risk}.",
                            "user_confirmed_risk": bool(body.get("confirm")),
                        },
                    )
                    log.append(
                        {"tool": "draft_proposal", "ok": True, "arguments": {}, "result": draft}
                    )
                except ValueError as exc:
                    notice = str(exc)
                    log.append(
                        {
                            "tool": "draft_proposal",
                            "ok": False,
                            "arguments": {},
                            "result": {"error": notice},
                        }
                    )
    except Exception as exc:
        return error(f"{type(exc).__name__}: {str(exc)[:240]}")
    s["turn"] = {
        "cost_usd": 0.0,
        "latency_s": round(time.perf_counter() - started, 1),
        "trace_url": None,
        "steps": steps_from(s, log),
    }
    return ok(state(s, {"notice": notice}))


def session_route(request: Request) -> Response:
    s = SESSIONS.get(request.path_params["sid"])
    if s is None:
        return error("Unknown session", 404)
    return ok(state(s))


def proposals_route(request: Request) -> Response:
    frame = STORE.list_proposals()
    live = {}
    for sess in list(SESSIONS.values()):  # a plan running in another thread may add sessions
        for p in list(sess["toolbox"].proposals):
            try:
                detail = proposal_detail(sess, p)
            except (KeyError, RuntimeError):
                continue
            keys = ("color", "p90_eur", "saving_eur", "job_spec", "review", "after", "energy_mwh")
            live[p.proposal_id] = {k: detail[k] for k in keys}
    rows = []
    for rec in frame.to_dict(orient="records") if len(frame) else []:
        full = STORE.get_proposal(rec["proposal_id"]) or {}
        try:
            job = json.loads(full.get("job_json") or "{}")
        except ValueError:
            job = {}
        runs = chunks_of(rec.get("slots") or [])
        rows.append(
            {
                "proposal_id": rec["proposal_id"],
                "created_at": pd.Timestamp(rec["created_at"]),
                "job": job.get("name"),
                "option": rec.get("chosen"),
                "when": describe(runs) if runs else None,
                "unit": rec.get("unit", "€"),
                "expected_total": round1(rec.get("expected_total")),
                "run_now_total": round1(rec.get("run_now_total")),
                "status": rec.get("status"),
                "rationale": rec.get("rationale"),
                "trace_id": rec.get("trace_id"),
                "chunks": runs,
                "start": runs[0][0] if runs else None,
                "deadline": job.get("deadline"),
                "power_kw": job.get("power_kw"),
            }
        )
        rows[-1].update(live.get(rec["proposal_id"], {}))
    return ok(rows)


def events_route(request: Request) -> Response:
    frame = STORE.events_for(request.path_params["pid"])
    rows = frame.to_dict(orient="records") if len(frame) else []
    return ok([{k: r.get(k) for k in ("at", "event", "actor", "note")} for r in rows])


async def decide_route(request: Request) -> Response:
    pid, action = request.path_params["pid"], request.path_params["action"]
    body = await request.json()
    reviewer, note = (body.get("reviewer") or "").strip(), body.get("note") or ""
    record = STORE.get_proposal(pid)
    if record is None:
        return error("Unknown proposal", 404)
    try:
        if action == "approve":
            result = approve(STORE, pid, reviewer, note)
        elif action == "reject":
            result = reject(STORE, pid, reviewer, note)
        else:
            return error("Unknown action", 404)
    except ApprovalError as exc:
        return error(str(exc))
    if record.get("trace_id"):
        TRACER.score(
            record["trace_id"],
            "human_decision",
            "approved" if action == "approve" else "rejected",
            "CATEGORICAL",
            note,
        )
        TRACER.flush()
    return ok({"proposal_id": pid, "status": STORE.status(pid) or result})


def read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def latest_evals():
    """The newest agent-experiment output (scripts/evals.py --out), if any."""
    files = sorted((ARTIFACTS / "evals").glob("*.json"), key=lambda f: f.stat().st_mtime)
    legacy = ARTIFACTS / "evals-latest.json"
    if legacy.exists():
        files.append(legacy)
    return read_json(files[-1]) if files else None


def evidence_route(request: Request) -> Response:
    holdout = None
    files = sorted((ARTIFACTS / "holdout").glob("forecast_issued_*.csv"))
    if files:
        issued = pd.read_csv(files[-1], parse_dates=["ts_utc"])
        rows, fr = [], []
        for zone, group in issued.groupby("zone", sort=False):
            actual = STORE.price_series(zone)
            idx = pd.DatetimeIndex(group["ts_utc"])
            idx = idx.tz_localize("UTC") if idx.tz is None else idx
            y = actual.reindex(idx).to_numpy()
            mask = ~np.isnan(y)
            if zone == "FR":
                fr = [
                    {
                        "t": t,
                        "p10": round1(a),
                        "p50": round1(b),
                        "p90": round1(c),
                        "naive": round1(d),
                        "actual": round1(e) if np.isfinite(e) else None,
                    }
                    for t, a, b, c, d, e in zip(
                        idx,
                        group["p10"],
                        group["p50"],
                        group["p90"],
                        group["naive"],
                        y,
                        strict=True,
                    )
                ]
            if not mask.any():
                rows.append(
                    {
                        "zone": zone,
                        "hours": 0,
                        "timestral_mae": None,
                        "naive_mae": None,
                        "coverage": None,
                    }
                )
                continue
            g = group[mask]
            yy = y[mask]
            rows.append(
                {
                    "zone": zone,
                    "hours": int(mask.sum()),
                    "timestral_mae": round(float(np.mean(np.abs(yy - g["p50"]))), 2),
                    "naive_mae": round(float(np.mean(np.abs(yy - g["naive"]))), 2),
                    "coverage": round(float(np.mean((yy >= g["p10"]) & (yy <= g["p90"]))), 3),
                }
            )
        holdout = {
            "issued_at": issued["issued_at_utc"].iloc[0],
            "model": issued["model"].iloc[0],
            "file": files[-1].name,
            "rows": rows,
            "fr": fr,
        }
    return ok(
        {
            "backtest": read_json(ARTIFACTS / "gridflex-backtest.json"),
            "backtest_28m": read_json(ARTIFACTS / "gridflex-backtest-28m.json"),
            "spring": read_json(ARTIFACTS / "gridflex-backtest-spring.json"),
            "holdout": holdout,
            "evals": latest_evals(),
        }
    )


def zones_route(request: Request) -> Response:
    hours = int(min(72, max(24, int(request.query_params.get("hours") or 48))))
    as_of = live_now()
    key = ("zones", as_of, hours)
    if key not in _CACHE:
        out = []
        for zone in STORE.zones():
            try:
                data = market(zone, as_of, hours)
            except ValueError:
                continue
            out.append(
                {
                    "zone": zone,
                    "published_until": data["published_until"],
                    "rows": [
                        {"t": r["t"], "kind": r["kind"], "p50": r["p50"]}
                        for r in data["rows"]
                        if r["kind"] != "past"
                    ],
                }
            )
        _CACHE[key] = {"as_of": as_of, "zones": out}
    return ok(_CACHE[key])


app = Starlette(
    routes=[
        Route("/api/status", status),
        Route("/api/market", market_route),
        Route("/api/plan", plan_route, methods=["POST"]),
        Route("/api/replan", replan_route, methods=["POST"]),
        Route("/api/session/{sid}", session_route),
        Route("/api/proposals", proposals_route),
        Route("/api/proposals/{pid}/events", events_route),
        Route("/api/proposals/{pid}/{action}", decide_route, methods=["POST"]),
        Route("/api/evidence", evidence_route),
        Route("/api/zones", zones_route),
        Mount("/", app=StaticFiles(directory=WEB, html=True), name="web"),
    ]
)
