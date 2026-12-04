"""FlexWindow demo UI.  Run:  uv run streamlit run app/streamlit_app.py"""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aot import TIMEZONE, grid  # noqa: E402
from aot.agent import Toolbox, plan_without_agent, run_agent  # noqa: E402
from aot.approval import ApprovalError, approve, reject  # noqa: E402
from aot.forecasting import TimestralModel  # noqa: E402
from aot.store import open_store  # noqa: E402
from aot.tracing import Tracer  # noqa: E402
from scripts.clients import ROOT, load_config  # noqa: E402

load_config()
st.set_page_config(page_title="FlexWindow", page_icon="⚡", layout="wide")


@st.cache_resource
def get_store():
    store = open_store(grid.load_hourly)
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

# ---------- sidebar: decision time and status ----------
frame = store.grid_frame()
last_obs = grid.last_observed(frame)
with st.sidebar:
    st.header("Decision time")
    mode = st.radio(
        "Mode",
        ["Live", "Replay a past moment"],
        help="Replay hides everything after "
        "the chosen time from the agent and then shows what actually happened.",
    )
    if mode == "Live":
        as_of = last_obs + pd.Timedelta(hours=1)
    else:
        local_last = last_obs.tz_convert(TIMEZONE)
        day = st.date_input(
            "Day",
            value=(local_last - pd.Timedelta(days=3)).date(),
            max_value=(local_last - pd.Timedelta(days=2)).date(),
        )
        hour = st.slider("Hour (Paris)", 0, 23, 17)
        as_of = pd.Timestamp(day).tz_localize(TIMEZONE) + pd.Timedelta(hours=hour)
        as_of = as_of.tz_convert("UTC")
    st.caption(f"Agent sees data before **{as_of.tz_convert(TIMEZONE):%a %d %b %H:%M}** Paris")
    if store.backend == "memory" and st.button("Refresh live grid data"):
        grid.download(which=("tr",))
        st.cache_resource.clear()
        st.rerun()
    reviewer = st.text_input("Reviewer name", value=os.getenv("USER", "operator"))
    st.divider()
    st.caption(
        f"Data: RTE éCO2mix, latest {last_obs.tz_convert(TIMEZONE):%d %b %H:00}  \n"
        f"Forecast: {model.model_id}  \nStore: {store.backend}  \n"
        f"Langfuse: {'on' if tracer.enabled else 'off'}  \n"
        f"Mistral: {'on' if os.getenv('MISTRAL_API_KEY') else 'off (form mode)'}"
    )
    if st.button("New conversation"):
        state.chat, state.turn = [], None
        st.rerun()

st.title("⚡ FlexWindow")
st.caption(
    "Forecast the French grid with Timestral, let the agent compare schedules, "
    "and approve the one that runs your flexible load on the cleanest hours."
)


def chart(toolbox: Toolbox, chosen_label: str | None, replay: bool):
    fc = toolbox.forecast
    history = toolbox.frame()["co2"].iloc[-48:]
    to_local = lambda idx: idx.tz_convert(TIMEZONE)  # noqa: E731
    fig = go.Figure()
    fig.add_scatter(x=to_local(history.index), y=history, name="Observed", line={"color": "#444"})
    fig.add_scatter(
        x=to_local(fc.index), y=fc.q(0.9), line={"width": 0}, showlegend=False, hoverinfo="skip"
    )
    fig.add_scatter(
        x=to_local(fc.index),
        y=fc.q(0.1),
        fill="tonexty",
        line={"width": 0},
        fillcolor="rgba(70,130,180,0.2)",
        name="p10–p90",
    )
    fig.add_scatter(
        x=to_local(fc.index), y=fc.median, name="Timestral p50", line={"color": "steelblue"}
    )
    if replay:
        actual = frame["co2"].reindex(fc.index)
        fig.add_scatter(
            x=to_local(fc.index),
            y=actual,
            name="What actually happened",
            line={"color": "#d62728", "dash": "dot"},
        )
    colors = {"Run now": "rgba(150,150,150,0.25)", "Night habit (01:00)": "rgba(255,165,0,0.18)"}
    for plan in toolbox.plans:
        if plan.label != chosen_label and plan.label not in colors:
            continue
        color = "rgba(46,160,67,0.30)" if plan.label == chosen_label else colors[plan.label]
        for a, b in plan.chunks():
            fig.add_vrect(
                x0=a.tz_convert(TIMEZONE),
                x1=b.tz_convert(TIMEZONE),
                fillcolor=color,
                line_width=0,
                annotation_text=plan.label,
                annotation_position="top left",
            )
    fig.add_vline(x=toolbox.as_of.tz_convert(TIMEZONE), line_dash="dash", line_color="#999")
    fig.update_layout(
        height=380,
        margin={"t": 30, "b": 10},
        yaxis_title="gCO₂/kWh",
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
            st.success("Approved and written to the (simulated) job queue.")
        except ApprovalError as exc:
            st.error(str(exc))
    if c2.button("Reject", key=f"no-{where}-{proposal_id}"):
        try:
            reject(store, proposal_id, reviewer, note)
            tracer.score(trace_id, "human_decision", "rejected", "CATEGORICAL", note)
            st.warning("Rejected. Ask the agent for another plan or change the constraints.")
        except ApprovalError as exc:
            st.error(str(exc))
    tracer.flush()


plan_tab, queue_tab, backtest_tab, audit_tab = st.tabs(
    ["Plan", "Review queue", "Backtest", "Audit log"]
)

with plan_tab:
    replay = mode != "Live"
    if os.getenv("MISTRAL_API_KEY"):
        for message in state.chat:
            st.chat_message(message["role"]).write(message["content"])
        prompt = st.chat_input(
            "e.g. Fine-tune a model: 6 h at 80 kW, must finish by Monday 08:00, "
            "not during Saturday 14:00–17:00"
        )
        if prompt:
            state.chat.append({"role": "user", "content": prompt})
            toolbox = Toolbox(store=store, model=model, as_of=as_of, tracer=tracer)
            with st.spinner("Agent is forecasting and comparing schedules…"):
                turn = run_agent(state.chat, toolbox, session_id=state.session_id)
            state.chat.append({"role": "assistant", "content": turn.reply})
            state.turn = turn
            st.rerun()
    else:
        st.info("No MISTRAL_API_KEY: form mode uses the same forecast, planner and approval gate.")
        with st.form("job"):
            c = st.columns(4)
            hours = c[0].number_input("Duration (h)", 1, 72, 4)
            power = c[1].number_input("Power (kW)", 1.0, 100000.0, 80.0)
            deadline_h = c[2].number_input("Finish within (h)", 2, 96, 40)
            chunks = c[3].number_input("Max chunks", 1, 8, 1)
            submitted = st.form_submit_button("Compare schedules")
        if submitted:
            toolbox = Toolbox(store=store, model=model, as_of=as_of, tracer=tracer)
            deadline = (
                (as_of + pd.Timedelta(hours=int(deadline_h))).tz_convert(TIMEZONE).isoformat()
            )
            plan_without_agent(
                toolbox,
                {
                    "duration_hours": int(hours),
                    "power_kw": float(power),
                    "deadline": deadline,
                    "max_chunks": int(chunks),
                },
            )
            state.turn = type(
                "Turn",
                (),
                {"toolbox": toolbox, "reply": "", "tool_log": [], "trace_id": "", "trace_url": ""},
            )()

    turn = state.turn
    if turn is not None and turn.toolbox.forecast is not None:
        tb = turn.toolbox
        chosen = tb.proposal.chosen if tb.proposal else None
        st.plotly_chart(chart(tb, chosen, replay), width="stretch")
        run_now = next(p.expected_kg for p in tb.plans if p.policy == "run_now")
        rows = pd.DataFrame([p.as_row(run_now) for p in tb.plans])
        if replay:
            actual = frame["co2"]
            rows["actual gCO2/kWh"] = [
                round(float(actual.reindex(p.slots).mean()), 1) for p in tb.plans
            ]
        st.dataframe(rows, hide_index=True, width="stretch")
        if tb.proposal:
            st.subheader(f"Proposal {tb.proposal.proposal_id}: {chosen}")
            st.write(tb.proposal.rationale)
            st.caption(f"Status: **{store.status(tb.proposal.proposal_id)}**")
            decide_buttons(
                tb.proposal.proposal_id, turn.trace_id, as_of if replay else None, "plan"
            )
        if turn.trace_url:
            st.link_button("Open Langfuse trace", turn.trace_url)
        if turn.tool_log:
            with st.expander(f"Agent tool calls ({len(turn.tool_log)})"):
                for entry in turn.tool_log:
                    st.code(
                        f"{entry['tool']}({json.dumps(entry['arguments'], default=str)})\n→ "
                        f"{json.dumps(entry['result'], default=str)[:1200]}"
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
                f"{row['expected_kg']:.1f} kg vs {row['run_now_kg']:.1f} kg if run now"
            )
            st.caption(row["rationale"])
            decide_buttons(
                row["proposal_id"],
                row.get("trace_id", ""),
                as_of if mode != "Live" else None,
                "queue",
            )

with backtest_tab:
    path = ROOT / "artifacts" / "flexwindow-backtest.json"
    if not path.exists():
        st.info("Run: uv run python -m scripts.grid backtest")
    else:
        summary = json.loads(path.read_text())
        days = pd.read_csv(
            ROOT / "artifacts" / "flexwindow-backtest.csv", parse_dates=["decision_time_utc"]
        )
        p = summary["policies"]
        st.markdown(f"**{summary['question']}**  \n{summary['unseen_data_note']}")
        gap = (
            p["timestral_planner"]["oracle_saving_captured_pct"]
            - p["fixed_night"]["oracle_saving_captured_pct"]
        )
        m = st.columns(4)
        m[0].metric(
            "Timestral planner vs run now", f"{p['timestral_planner']['vs_run_now_pct']:+.1f}%"
        )
        m[1].metric("Fixed 01:00 habit vs run now", f"{p['fixed_night']['vs_run_now_pct']:+.1f}%")
        m[2].metric(
            "Oracle saving captured",
            f"{p['timestral_planner']['oracle_saving_captured_pct']}%",
            delta=f"{gap:+.1f} pts vs habit",
        )
        m[3].metric("Decision days", summary["period"]["decision_days"])
        fig = go.Figure()
        for policy, color in [
            ("run_now", "#999"),
            ("fixed_night", "orange"),
            ("timestral_planner", "#2ea043"),
            ("oracle", "#1f77b4"),
        ]:
            fig.add_scatter(
                x=days["decision_time_utc"],
                y=days[f"{policy}_g_per_kwh"],
                name=policy,
                line={"color": color},
                mode="lines+markers",
            )
        fig.update_layout(height=340, yaxis_title="realized gCO₂/kWh", margin={"t": 20})
        st.plotly_chart(fig, width="stretch")
        st.dataframe(pd.DataFrame(p).T, width="stretch")
        st.json(
            {
                "forecast": summary["forecast"],
                "job": summary["job"],
                "model": summary["model"],
                "limitations": summary["limitations"],
            },
            expanded=False,
        )

with audit_tab:
    proposals = store.list_proposals()
    st.dataframe(proposals, hide_index=True, width="stretch")
    if len(proposals):
        pid = st.selectbox("Events for", proposals["proposal_id"])
        st.dataframe(store.events_for(pid), hide_index=True, width="stretch")
