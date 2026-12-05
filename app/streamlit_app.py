"""GridFlex app.  Run:  uv run streamlit run app/streamlit_app.py"""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aot import TIMEZONE, grid, prices  # noqa: E402
from aot.agent import Toolbox, plan_without_agent, run_agent  # noqa: E402
from aot.approval import ApprovalError, approve, reject  # noqa: E402
from aot.forecasting import TimestralModel  # noqa: E402
from aot.store import open_store  # noqa: E402
from aot.tracing import Tracer  # noqa: E402
from scripts.clients import ROOT, load_config  # noqa: E402

load_config()
st.set_page_config(page_title="GridFlex", page_icon="⚡", layout="wide")

DEMO_REQUEST = (
    "Three flexible jobs in our queue must finish before Monday 09:00; the GPUs run other work "
    "meanwhile. The fine-tune takes 12 hours at 300 kW and can pause up to 3 times, the evaluation "
    "takes 4 hours at 300 kW and must run after the fine-tune, and the backup takes 2 hours at "
    "50 kW. Keep the GPUs free during Sunday's customer demo from 14:00 to 17:00. Minimize "
    "electricity cost and prefer cleaner energy."
)
AGENT_NAMES = {
    "forecast_prices": "Forecast agent",
    "compare_schedules": "Scheduling agent",
    "ask_energy_analyst": "Energy analyst",
    "review_plan": "Risk critic",
    "draft_proposal": "Drafter",
}


@st.cache_resource
def get_store():
    store = open_store(grid.load_hourly, prices.load)
    store.ensure_schema()
    return store


@st.cache_resource
def get_model():
    return TimestralModel()


@st.cache_resource
def get_tracer():
    return Tracer()


store, model, tracer = get_store(), get_model(), get_tracer()
state = st.session_state
state.setdefault("session_id", f"ui-{uuid.uuid4().hex[:8]}")
state.setdefault("chat", [])
state.setdefault("turn", None)
state.setdefault("toolbox", None)
state.setdefault("prompt_prefill", "")

# ---------- sidebar ----------
now = pd.Timestamp.now(tz="UTC").floor("h")
with st.sidebar:
    st.header("Decision time")
    mode = st.radio(
        "Mode",
        ["Live", "Replay a past moment"],
        help="Replay hides every price published after the chosen time, then shows what "
        "actually happened.",
    )
    if mode == "Live":
        as_of = now
    else:
        local_now = now.tz_convert(TIMEZONE)
        day = st.date_input(
            "Day",
            value=(local_now - pd.Timedelta(days=7)).date(),
            max_value=(local_now - pd.Timedelta(days=4)).date(),
        )
        hour = st.slider("Hour (Paris)", 0, 23, 17)
        as_of = (pd.Timestamp(day).tz_localize(TIMEZONE) + pd.Timedelta(hours=hour)).tz_convert(
            "UTC"
        )
    zones = store.zones() or ["FR"]
    zone = st.selectbox("Bidding zone", zones, index=zones.index("FR") if "FR" in zones else 0)
    published = store.price_series(zone, published_by=as_of).last_valid_index()
    st.caption(
        f"Decision at **{as_of.tz_convert(TIMEZONE):%a %d %b %H:%M}** Paris. Prices published "
        f"up to **{published.tz_convert(TIMEZONE):%a %d %b %H:00}**; Timestral covers the rest."
        if published is not None
        else "No prices for this zone yet."
    )
    reviewer = st.text_input("Reviewer name", value=os.getenv("USER", "operator"))
    if store.backend == "memory" and st.button("Refresh prices and grid data"):
        prices.download(prices.ZONES, since="2026-11-01")
        grid.download(which=("tr",))
        st.cache_resource.clear()
        st.rerun()
    st.divider()
    st.caption(
        f"Forecast: {model.model_id}  \nStore: {store.backend} · {len(zones)} zones  \n"
        f"Langfuse: {'on' if tracer.enabled else 'off'}  \n"
        f"Mistral: {'on' if os.getenv('MISTRAL_API_KEY') else 'off (form mode)'}"
    )
    if st.button("New conversation"):
        state.chat, state.turn, state.toolbox = [], None, None
        st.rerun()

st.title("⚡ GridFlex")
st.caption(
    "Run compute when energy makes sense. Timestral forecasts power prices beyond the ones "
    "already published, a team of Mistral agents schedules the flexible part of your queue "
    "without leaving GPUs idle, and you approve."
)


def toolbox_for_session() -> Toolbox:
    """One toolbox per conversation, so a follow-up turn sees what earlier turns drafted. In
    Live mode the decision hour moves on; a conversation that crosses the hour keeps its
    toolbox (up to an hour behind) instead of starting over and re-planning."""
    tb = state.toolbox
    crossed_hour = (
        tb is not None
        and mode == "Live"
        and bool(state.chat)
        and pd.Timedelta(0) < as_of - tb.as_of <= pd.Timedelta(hours=1)
    )
    if tb is None or tb.zone != zone or (tb.as_of != as_of and not crossed_hour):
        tb = Toolbox(store=store, model=model, as_of=as_of, tracer=tracer, zone=zone)
        state.toolbox = tb
    return tb


def to_local(index):
    return index.tz_convert(TIMEZONE)


def price_chart(tb: Toolbox, replay: bool):
    path = tb.forecast
    known = path.known_steps
    history = store.price_series(tb.zone, published_by=tb.as_of)
    history = history[(history.index >= tb.as_of - pd.Timedelta(hours=48))].dropna()
    fig = go.Figure()
    fig.add_scatter(
        x=to_local(history.index),
        y=history,
        name="Published day-ahead price",
        line={"color": "#15202B"},
    )
    tail = path.quantiles.iloc[known:]
    if len(tail):
        fig.add_scatter(
            x=to_local(tail.index),
            y=tail[0.9],
            line={"width": 0},
            showlegend=False,
            hoverinfo="skip",
        )
        fig.add_scatter(
            x=to_local(tail.index),
            y=tail[0.1],
            fill="tonexty",
            line={"width": 0},
            fillcolor="rgba(29,110,120,0.22)",
            name="Timestral p10–p90",
        )
        fig.add_scatter(
            x=to_local(tail.index), y=tail[0.5], name="Timestral p50", line={"color": "#1D6E78"}
        )
        fig.add_vline(x=to_local(tail.index)[0], line_dash="dot", line_color="#1D6E78")
    if replay:
        actual = store.price_series(tb.zone).reindex(path.index)
        fig.add_scatter(
            x=to_local(path.index),
            y=actual,
            name="What actually cleared",
            line={"color": "#B8571F", "dash": "dot"},
        )
    for proposal in tb.proposals:
        for a, b in proposal.plan.chunks():
            fig.add_vrect(
                x0=a.tz_convert(TIMEZONE),
                x1=b.tz_convert(TIMEZONE),
                line_width=0,
                fillcolor="rgba(184,87,31,0.22)",
                annotation_text=proposal.job.name,
                annotation_position="top left",
            )
    if tb.job is not None:
        for blackout in tb.job.blackouts:
            fig.add_vrect(
                x0=pd.Timestamp(blackout.start).tz_convert(TIMEZONE),
                x1=pd.Timestamp(blackout.end).tz_convert(TIMEZONE),
                fillcolor="rgba(90,101,115,0.25)",
                line_width=0,
                annotation_text="blocked",
                annotation_position="bottom left",
            )
    fig.add_vline(x=to_local(pd.DatetimeIndex([tb.as_of]))[0], line_dash="dash", line_color="#999")
    fig.update_layout(
        height=400,
        margin={"t": 30, "b": 10},
        yaxis_title="€/MWh",
        legend={"orientation": "h", "y": -0.15},
    )
    return fig


def decide_buttons(proposal_id: str, trace_id: str, as_of_for_check, where: str):
    c1, c2, c3 = st.columns([1, 1, 3])
    note = c3.text_input(
        "Note",
        key=f"note-{where}-{proposal_id}",
        label_visibility="collapsed",
        placeholder="Optional note for the audit log",
    )
    if c1.button("Approve", key=f"ok-{where}-{proposal_id}", type="primary"):
        try:
            approve(store, proposal_id, reviewer, note, now=as_of_for_check)
            tracer.score(trace_id, "human_decision", "approved", "CATEGORICAL", note)
            st.success("Approved and written to the sandbox job queue.")
        except ApprovalError as exc:
            st.error(str(exc))
    if c2.button("Reject", key=f"no-{where}-{proposal_id}"):
        try:
            reject(store, proposal_id, reviewer, note)
            tracer.score(trace_id, "human_decision", "rejected", "CATEGORICAL", note)
            st.warning("Rejected. Ask for another plan or change the constraints.")
        except ApprovalError as exc:
            st.error(str(exc))
    tracer.flush()


plan_tab, queue_tab, holdout_tab, backtest_tab, audit_tab = st.tabs(
    ["Plan", "Review queue", "Live holdout", "Backtest", "Audit log"]
)

with plan_tab:
    replay = mode != "Live"
    if os.getenv("MISTRAL_API_KEY"):
        if st.button("Use the demo request"):
            state.prompt_prefill = DEMO_REQUEST
        for message in state.chat:
            st.chat_message(message["role"]).write(message["content"])
        prompt = st.chat_input("Describe the jobs, their deadlines and any constraints")
        if state.prompt_prefill and not prompt:
            st.info(f"Demo request ready, paste it in the chat: {state.prompt_prefill}")
        if prompt:
            state.chat.append({"role": "user", "content": prompt})
            toolbox = toolbox_for_session()
            try:
                with st.spinner(
                    "The orchestrator is working with the forecast, scheduling and risk agents…"
                ):
                    turn = run_agent(state.chat, toolbox, session_id=state.session_id)
            except Exception as exc:  # a timeout or API error must not take the page down
                state.chat.pop()
                st.error(
                    f"The agents could not finish ({type(exc).__name__}). Send the message again."
                )
            else:
                state.chat.append({"role": "assistant", "content": turn.reply})
                state.turn = turn
                st.rerun()
    else:
        st.info(
            "No MISTRAL_API_KEY: form mode uses the same forecast, scheduler, critic and "
            "approval gate."
        )
        with st.form("job"):
            c = st.columns(6)
            name = c[0].text_input("Job", "fine-tune")
            hours = c[1].number_input("Duration (h)", 1, 72, 12)
            power = c[2].number_input("Power (kW)", 1.0, 100000.0, 300.0)
            deadline_h = c[3].number_input("Finish within (h)", 2, 96, 66)
            chunks = c[4].number_input("Max runs", 1, 8, 3)
            idle_cost = c[5].number_input(
                "Idle GPU cost (€/h)",
                0.0,
                100000.0,
                0.0,
                help="Hourly cost of the hardware this job reserves if it would sit idle while "
                "waiting. Leave 0 when the GPUs run other work meanwhile.",
            )
            submitted = st.form_submit_button("Plan it")
        if submitted:
            toolbox = toolbox_for_session()
            deadline = (
                (as_of + pd.Timedelta(hours=int(deadline_h))).tz_convert(TIMEZONE).isoformat()
            )
            try:
                plan_without_agent(
                    toolbox,
                    {
                        "name": name,
                        "duration_hours": int(hours),
                        "power_kw": float(power),
                        "deadline": deadline,
                        "max_chunks": int(chunks),
                        "idle_cost_eur_per_hour": float(idle_cost),
                    },
                )
            except Exception as exc:
                st.error(str(exc))
            state.turn = type(
                "Turn",
                (),
                {
                    "toolbox": toolbox,
                    "reply": "",
                    "tool_log": [],
                    "trace_id": "",
                    "trace_url": "",
                    "cost_usd": 0.0,
                },
            )()

    turn = state.turn
    if turn is not None and turn.toolbox.forecast is not None:
        tb = turn.toolbox
        if turn.tool_log:
            st.subheader("What the agent team did")
            steps = [
                f"{'✓' if e['ok'] else '✗'} **{AGENT_NAMES.get(e['tool'], e['tool'])}** "
                f"`{e['tool']}`"
                + (f": {e['arguments'].get('name', '')}" if e["arguments"].get("name") else "")
                for e in turn.tool_log
            ]
            st.markdown("Orchestrator (Mistral Large 4) → " + " → ".join(steps))
        st.plotly_chart(price_chart(tb, replay), width="stretch")
        known, total = tb.forecast.known_steps, len(tb.forecast.index)
        st.caption(
            f"{known} published hours, then {total - known} hours forecast by {tb.model.model_id} "
            f"(forecast {tb.forecast_id or 'not needed'}, stored in {store.backend})."
        )
        if tb.plans:
            run_now = next(p.expected_total for p in tb.plans if p.policy == "run_now")
            rows = pd.DataFrame([p.as_row(run_now) for p in tb.plans])
            if replay:
                actual = store.price_series(tb.zone)
                rows["actual €/MWh"] = [
                    round(float(actual.reindex(p.slots).mean()), 1) for p in tb.plans
                ]
            st.markdown(f"**Options for the last job planned: {tb.job.name}**")
            st.dataframe(rows, hide_index=True, width="stretch")
        for proposal in tb.proposals:
            review = tb.reviews.get(proposal.chosen, {}) if proposal is tb.proposal else {}
            with st.container(border=True):
                plan = proposal.plan
                p90_total = (plan.cautious_intensity or 0) * plan.power_kw * len(plan.slots) / 1000
                st.markdown(
                    f"**{proposal.job.name}** · {proposal.chosen} · {plan.describe()} · expected "
                    f"€{plan.expected_total:,.0f} (p90 €{p90_total:,.0f}) "
                    f"vs €{proposal.run_now_total:,.0f} if run now"
                )
                if review:
                    checks = [
                        ("deadline", review.get("deadline_respected")),
                        ("blocked periods", review.get("blackouts_respected")),
                        ("job order", review.get("dependency_respected")),
                    ]
                    st.caption(
                        "Risk critic: **"
                        + review.get("verdict", "")
                        + "** · "
                        + " · ".join(
                            f"{'✓' if ok else '✗'} {n}" for n, ok in checks if ok is not None
                        )
                        + " · approval required"
                        + (f"  \n{review['critique']}" if review.get("critique") else "")
                    )
                st.caption(proposal.rationale)
                st.caption(f"Status: **{store.status(proposal.proposal_id)}**")
                decide_buttons(
                    proposal.proposal_id, turn.trace_id, as_of if replay else None, "plan"
                )
        if tb.job_spec:
            with st.expander("Drafted job spec (not submitted)"):
                st.code(tb.job_spec, language="bash")
        c1, c2 = st.columns(2)
        if getattr(turn, "cost_usd", 0):
            c1.metric(
                "Cost of this agent run",
                f"${turn.cost_usd:.4f}",
                help=f"{len(tb.usage)} model calls so far",
            )
        if turn.trace_url:
            c2.link_button("Open the Langfuse trace", turn.trace_url)
        if turn.tool_log:
            with st.expander(f"Every handoff and its result ({len(turn.tool_log)})"):
                for entry in turn.tool_log:
                    st.code(
                        f"{entry['tool']}({json.dumps(entry['arguments'], default=str)})\n→ "
                        f"{json.dumps(entry['result'], default=str)[:1500]}"
                    )

with queue_tab:
    proposals = store.list_proposals()
    pending = proposals[proposals["status"] == "proposed"] if len(proposals) else proposals
    if not len(pending):
        st.write("Nothing waiting for review.")
    for _, row in pending.iterrows():
        with st.container(border=True):
            st.markdown(
                f"**{row['proposal_id']}** · {row['chosen']} · expected "
                f"{row['expected_total']:,.1f} {row['unit']} vs {row['run_now_total']:,.1f} "
                f"{row['unit']} if run now"
            )
            st.caption(row["rationale"])
            decide_buttons(
                row["proposal_id"],
                row.get("trace_id", ""),
                as_of if mode != "Live" else None,
                "queue",
            )

with holdout_tab:
    files = sorted((ROOT / "artifacts" / "holdout").glob("forecast_issued_*.csv"))
    if not files:
        st.info(
            "Run: uv run python ideas/experiments/live_holdout.py issue (before the noon auction)"
        )
    else:
        issued = pd.read_csv(files[-1], parse_dates=["ts_utc"])
        issued_local = pd.Timestamp(issued["issued_at_utc"].iloc[0]).tz_convert(TIMEZONE)
        st.markdown(
            f"Forecast for 8 countries issued at **{issued_local:%a %d %b %H:%M}** "
            "Paris time, before the day-ahead auction closed at noon. Scored here against the "
            "prices "
            "the auction published afterwards."
        )
        rows = []
        for z, group in issued.groupby("zone", sort=False):
            actual = store.price_series(z).reindex(group["ts_utc"]).to_numpy()
            mask = ~np.isnan(actual)
            if not mask.any():
                continue
            g = group[mask]
            y = actual[mask]
            rows.append(
                {
                    "zone": z,
                    "hours scored": int(mask.sum()),
                    "Timestral MAE €/MWh": round(float(np.mean(np.abs(y - g["p50"]))), 1),
                    "same-as-yesterday MAE": round(float(np.mean(np.abs(y - g["naive"]))), 1),
                    "p10–p90 coverage": f"{np.mean((y >= g['p10']) & (y <= g['p90'])):.0%}",
                }
            )
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
            fr = issued[issued["zone"] == "FR"]
            actual = store.price_series("FR").reindex(fr["ts_utc"])
            fig = go.Figure()
            fig.add_scatter(
                x=to_local(pd.DatetimeIndex(fr["ts_utc"])),
                y=fr["p90"],
                line={"width": 0},
                showlegend=False,
            )
            fig.add_scatter(
                x=to_local(pd.DatetimeIndex(fr["ts_utc"])),
                y=fr["p10"],
                fill="tonexty",
                line={"width": 0},
                fillcolor="rgba(29,110,120,0.22)",
                name="p10–p90",
            )
            fig.add_scatter(
                x=to_local(pd.DatetimeIndex(fr["ts_utc"])),
                y=fr["p50"],
                name="Timestral p50 (issued before the auction)",
                line={"color": "#1D6E78"},
            )
            fig.add_scatter(
                x=to_local(pd.DatetimeIndex(fr["ts_utc"])),
                y=actual.to_numpy(),
                name="Auction result",
                line={"color": "#B8571F"},
            )
            fig.update_layout(height=340, yaxis_title="€/MWh (France)", margin={"t": 20})
            st.plotly_chart(fig, width="stretch")
        else:
            st.info(
                "The auction results are not in the store yet. Refresh prices after about 13:00."
            )

with backtest_tab:
    path = ROOT / "artifacts" / "gridflex-backtest.json"
    if not path.exists():
        st.info("Run: uv run python -m scripts.grid price-backtest")
    else:
        summary = json.loads(path.read_text())
        days = pd.read_csv(
            ROOT / "artifacts" / "gridflex-backtest.csv", parse_dates=["decision_time_utc"]
        )
        p = summary["policies"]
        st.markdown(f"**{summary['question']}**  \n{summary['unseen_data_note']}")
        job = summary["job"]
        st.caption(
            f"Job: {job['duration_hours']} h, up to {job['max_runs']} runs, "
            f"{job['window_hours']} h window, released at {job['released_at_local_hour']}:00. "
            f"Zone {summary.get('zone', 'FR')}, "
            f"{summary['period']['decision_days']} decision days."
        )
        m = st.columns(4)
        m[0].metric(
            "Timestral vs published prices only",
            f"{p['published_plus_timestral']['vs_published_only_pct']:+.1f}%",
        )
        m[1].metric(
            "Timestral vs run now", f"{p['published_plus_timestral']['vs_run_now_pct']:+.1f}%"
        )
        m[2].metric(
            "Days better / worse than published only",
            f"{summary['timestral_vs_published_only']['better_days_pct']:.0f}% / "
            f"{summary['timestral_vs_published_only']['worse_days_pct']:.0f}%",
        )
        m[3].metric(
            "p10–p90 coverage (nominal 80%)", f"{summary['forecast_tail']['p10_p90_coverage']:.0%}"
        )
        fig = go.Figure()
        for policy, color in [
            ("run_now", "#9DB9BC"),
            ("night_habit", "#5A6573"),
            ("published_only", "#15202B"),
            ("published_plus_timestral", "#B8571F"),
            ("oracle", "#1D6E78"),
        ]:
            fig.add_scatter(
                x=days["decision_time_utc"],
                y=days[f"{policy}_eur_mwh"],
                name=policy,
                mode="lines+markers",
                line={"color": color},
            )
        fig.update_layout(height=340, yaxis_title="€/MWh actually paid", margin={"t": 20})
        st.plotly_chart(fig, width="stretch")
        st.dataframe(pd.DataFrame(p).T, width="stretch")
        st.markdown(
            f"**What we got wrong, too.** Beyond the published prices, Timestral's error is "
            f"{summary['forecast_tail']['timestral_mae']} €/MWh against "
            f"{summary['forecast_tail']['seasonal_naive_mae']} for a same-as-yesterday forecast, "
            f"and its p10–p90 range covered {summary['forecast_tail']['p10_p90_coverage']:.0%} of "
            "outcomes, not 80%. The decision still improves because the planner only needs the "
            "ranking of hours, not exact prices."
        )
        spring = ROOT / "artifacts" / "gridflex-backtest-spring.json"
        if spring.exists():
            s = json.loads(spring.read_text())
            st.caption(
                f"Robustness check, spring 2026 ({s['period']['decision_days']} days, before "
                f"Timestral's release, so possibly seen in training): Timestral plan "
                f"{s['policies']['published_plus_timestral']['eur_mwh']} €/MWh vs published only "
                f"{s['policies']['published_only']['eur_mwh']}, better on "
                f"{s['timestral_vs_published_only']['better_days_pct']:.0f}% of days."
            )
        st.subheader("What this could mean for a site")
        c = st.columns(4)
        mw = c[0].number_input("Average demand (MW)", 0.1, 1000.0, 10.0)
        share = c[1].slider("Flexible share", 0.05, 1.0, 0.30)
        base_price = c[2].number_input(
            "Price paid today (€/MWh)", 10.0, 1000.0, float(p["published_only"]["eur_mwh"])
        )
        saving = c[3].number_input(
            "Saving (%)", 0.0, 50.0, float(-p["published_plus_timestral"]["vs_published_only_pct"])
        )
        flexible_mwh = mw * share * 8760
        st.metric(
            "Illustrative yearly saving",
            f"€{flexible_mwh * base_price * saving / 100:,.0f}",
            help="Assumes spot-indexed power, spare GPU capacity and the same benefit all year. "
            "Excludes GPU opportunity cost, grid fees and taxes.",
        )
        st.caption(
            f"{flexible_mwh:,.0f} MWh of flexible consumption a year. "
            "An illustration, not a result."
        )

with audit_tab:
    proposals = store.list_proposals()
    st.dataframe(proposals, hide_index=True, width="stretch")
    if len(proposals):
        pid = st.selectbox("Events for", proposals["proposal_id"])
        st.dataframe(store.events_for(pid), hide_index=True, width="stretch")
