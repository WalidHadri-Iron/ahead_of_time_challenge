# Game plan for Saturday 5 December: FlexWindow

Written 3 December 2026 for the team. It turns the research in this folder into one
project, one demo and one schedule. Decision record: [D07](decision-log.md).

## The pitch (say it in 20 seconds)

> Data centres, EV depots and batch pipelines all have work that can wait a few hours.
> **FlexWindow** forecasts the French grid with **Timestral**, and a **Mistral Large 4**
> agent moves that work to the cleanest hours. On seven weeks of grid data that did not
> exist when Timestral was trained, it cut the carbon intensity of a standard job by
> **24% versus running it immediately**. It beat the "just run it at night" habit
> outright on **2 days in 3** and lost on fewer than 1 in 4. Nothing runs until a person approves it, and every agent step is
> traced in **Langfuse** and logged in **ClickHouse**.

## Why this project

A gate run on real outcomes, not on a simulator. A 4-hour, 100 kW job is released at
17:00 each day and must finish within 40 hours. We ran 47 decision days, 16 Oct to
1 Dec 2026, all after Timestral's 15 Oct release. Every policy is scored on the carbon
intensity that actually occurred ([full result](../artifacts/flexwindow-backtest.json),
reproduce with `uv run python -m scripts.grid backtest`):

| Policy | Realized gCO₂/kWh | vs run now | Share of the oracle's saving |
| --- | ---: | ---: | ---: |
| Run now | 41.36 | — | 0% |
| Night habit (01:00) | 34.07 | −17.6% | 49.5% |
| Seasonal-naive planner | 33.70 | −18.5% | 52.0% |
| **Timestral-28M planner** | **31.52** | **−23.8%** | **66.9%** |
| Oracle (perfect foresight) | 26.65 | −35.6% | 100% |

Forecast MAE is 9.31 for Timestral versus 10.41 for seasonal naive. The p10–p90
interval covers **71%** of outcomes against a nominal 80%, so it is somewhat too narrow.
We say that ourselves before a judge does.

It beats CapacityGuard, our earlier first choice, on the criterion our own notes set:
its decision value is measured on real data. CapacityGuard needed an invented
workload-to-capacity simulator, and its data gate never passed.

| Event rule | How FlexWindow meets it | What to show |
| --- | --- | --- |
| Timestral forecasts | Timestral-28M with local-hour and day-of-week categorical covariates; 21 quantiles drive the plans | Forecast fan in the Plan tab |
| Agents decide what to do | Mistral Large 4 turns a plain-language request into a constrained job, compares options, picks expected-value vs. cautious, explains | Chat and tool-call expander |
| Every agent run traced in Langfuse | One trace per run: one generation per model call, one span per tool call, session per conversation, human decision recorded as a score | "Open Langfuse trace" button |
| One backtest on data the model never saw | Rolling decisions after the 15 Oct release; replay mode overlays what actually happened | Backtest tab, then Replay mode |
| Human says yes before real-world action | The agent has no execute tool. `approve()` checks status and staleness and executes once | Approve, then Audit log |
| ClickHouse | Grid history, forecasts, proposals, append-only `decision_events`, `scheduled_jobs`, plus a read-only SQL tool for the agent | Audit log; agent SQL in the trace |

## What is already built

The prep kit is tested (19 tests) and runs offline with no API keys.

```text
aot/grid.py         RTE éCO2mix download (history since 2023 + live feed) → hourly frame
aot/forecasting.py  Timestral wrapper (quantiles, calendar covariates), baseline, metrics
aot/planning.py     Job model + exact planner (n hours, ≤k chunks, deadline, blackouts)
aot/evaluation.py   Rolling decision backtest on realized outcomes, with an oracle bound
aot/store.py        ClickHouse schema and store; an in-memory twin for tests and offline demos
aot/approval.py     The only path to execution: status, staleness, run-once
aot/agent.py        Mistral tool-calling loop, 4 bounded tools, Langfuse tracing
app/streamlit_app.py  Plan (chat, or a form without a key) · Review queue · Backtest · Audit log
scripts/grid.py     data --download/--refresh/--to-clickhouse · backtest · ask "…"
```

Tests cover the following: the planner matches brute force; corrupting future data
cannot change a past decision; approval executes once and refuses stale proposals; the
agent has no execute tool and recovers from its own tool errors; agent SQL is read-only.

**Not yet verified:** live calls to Mistral, ClickHouse and Langfuse. They wait for
credentials (see Thursday/Friday below). The ClickHouse SQL in `aot/store.py` has never
run against a server.

## What we build on Saturday: the differentiators

Ranked by value per hour. Stop after any item; each leaves a working demo.

1. **Credentials and the first real trace** (must-have). Run `data --to-clickhouse`,
   then one `ask` call, then open the trace in Langfuse.
2. **Agent evaluation in Langfuse** (high value; few teams will do it). Build a dataset
   of about 10 scenario prompts: a missing deadline, a blackout, "it's only 1 hour", an
   impossible window, and a case where running now is best. Add code-based scores:
   - asked a question when information was missing
   - chose an option that exists
   - quoted the same kg and % as the tool
   - never claimed execution

   Show the experiment run in Langfuse. This proves we *evaluate* the agent, not only trace it.
3. **Starter kit "forecast from SQL"** (good with ClickHouse judges). If the kit provides
   `aiForecast`, add a ClickHouse view that forecasts from SQL with Timestral and compare
   it against our in-process forecast in one query. Do not depend on it for the demo.
4. **Grid-stress objective.** Plan on `load_mw` (avoid the 18:00–20:00 winter peak), or
   on a weighted carbon + load cost. The planner is signal-agnostic. This answers
   "France is already clean".
5. **RTE's day-ahead load forecast as a known covariate.** `load_fc_j1_mw` is published
   for tomorrow. Keep it only if the decision backtest improves, and check its
   publication time first (risk of leakage).
6. **Several jobs under a site power cap.** The agent schedules three jobs that compete
   for the same cheap hours.

Do not spend time on authentication, deployment, a custom frontend or more domains.

## Demo script (3 minutes, adjust to the announced slot)

1. **Problem (20 s).** "Lots of compute can wait. This autumn the French grid ranged from
   10 to 88 gCO₂/kWh, and on a typical day the dirtiest hour is 1.65× the cleanest. Nobody plans around it, beyond the
   habit of running things at night."
2. **Live ask (60 s).** Type: *"Fine-tune our model: 6 hours at 80 kW, must finish by
   Monday 08:00, not Saturday 14:00–17:00."* The agent forecasts, compares four options
   and proposes. Point at the fan chart, the green window, and the p50 versus p90 choice.
3. **Approve (20 s).** Click Approve. The audit log shows proposed → approved → executed.
   Mention that the agent has no tool that could do this.
4. **Trust (40 s).** Open the Langfuse trace: tool calls, tokens, the human decision
   score. Then the Backtest tab: −23.8% versus run now, 66.9% of the oracle's saving,
   beats the habit outright on 66% of days, ties on 11%. Every day postdates Timestral's release.
5. **Replay (30 s).** Set the decision time to a past evening. The red dotted line is
   what actually happened, and the chosen window sits in the trough.
6. **Close (10 s).** "Same engine for any 'when should we do this' decision: EV
   charging, batch ETL, heat pumps. Swap the signal for price or grid stress."

Fallback: a recorded run of the same script. Label it a recording on stage.

## Questions judges are likely to ask

- **"Average or marginal emissions?"** Average (location-based) intensity from RTE. We
  call it modeled exposure, not verified emissions avoided. A marginal signal can be
  swapped in.
- **"Isn't running at night good enough?"** The night habit gets 49.5% of the possible
  saving; we get 66.9%. Windy afternoons and solar middays are cleaner than the
  01:00 slot, and the forecast finds them. The habit still wins on 23% of days, and we say so.
- **"Why do you need an LLM?"** It turns messy requests into constraints, asks for
  missing facts, weighs expected value against risk, explains, and investigates with
  SQL. Every number comes from a tool; the model never computes savings itself.
- **"Did Timestral see this data?"** No. Every decision day postdates its public release.
- **"What is the real-world action?"** A write to the job queue, simulated here. In
  production it would be Slurm `--begin`, a Kubernetes CronJob or an OCPP charger
  schedule. Approval stays the only path.
- **"France is already low-carbon. Why bother?"** A 100 kW, 4-hour job saves about 3.9 kg
  per run here. On a coal-heavy grid the same relative saving is about 10× larger in
  absolute terms. Peak avoidance and price are the same planner with a different signal.
- **"Is it calibrated?"** Not fully: 71% coverage against a nominal 80%. That is why we
  show a cautious p90 option. Conformal calibration is the next step.

## Saturday schedule (hacking 10:30–17:30)

| Time | Outcome |
| --- | --- |
| 09:00–10:30 | Doors, team matching: pitch the project, recruit for the roles below. Ask the organizer questions. |
| 10:30–11:30 | `data --refresh`, `--to-clickhouse`, first traced `ask`; fix whatever breaks against the real services |
| 11:30–13:00 | Differentiator 2 (Langfuse evaluation dataset); in parallel, 3 (starter kit SQL) |
| 13:00–14:00 | Lunch; re-run the backtest on the newest days (strict holdout) |
| 14:00–15:30 | Differentiator 4 or 5, whichever the mentors find more convincing |
| 15:30–16:15 | **Freeze code.** Only demo polish and bug fixes after this |
| 16:15–17:00 | Two full rehearsals with a timer; record the fallback video |
| 17:00–17:30 | Buffer; refresh live data just before the demo |

**Roles for 3–4 people:**
- agent and Langfuse evaluation
- ClickHouse and the starter kit
- forecasting and backtest
- UI, pitch and timekeeping

## Before Saturday (Thursday and Friday)

1. **Accounts and keys.** You need:
   - a [Mistral](https://console.mistral.ai/) API key
   - a [ClickHouse Cloud](https://console.clickhouse.cloud/) trial service
   - a [Langfuse Cloud](https://cloud.langfuse.com/) project

   Put them in `.env` (the organizers' credits may replace them on the day), then run
   `uv run python -m scripts.doctor --online`.
2. **The real loop.** Run `uv run python -m scripts.grid data --to-clickhouse` and
   `uv run python -m scripts.grid ask "Run a 4 h, 100 kW batch job before Saturday 18:00"`,
   then open the trace. Then `uv run streamlit run app/streamlit_app.py` and do the demo
   script once with the chat.
3. **Fix what breaks.** This is the first time the ClickHouse SQL and the Mistral tool
   loop meet real servers.
4. **Rehearse** the 3-minute script twice and time it.
5. **Logistics:** charger, phone hotspot, and the models and data already cached on the
   laptop (they are).

## Ask the organizers at kickoff

1. **May we bring code written before the event?** If not, treat this kit as a
   reference and rebuild live, or declare it as pre-built tooling. Ask first; the
   kit's architecture will make a live rebuild fast.
2. What are the judging criteria, the demo length and the format (live or slides)?
3. Is the starter kit's `aiForecast` hosted somewhere we can call?
4. Which model ID and quota come with the hackathon credits?
5. Does "data the model never saw" include pretraining? (Ours is post-release, either way.)

## If we must pivot

- **Organizer data is mandatory.** The engine is generic (series → quantile forecast →
  constrained plan → realized backtest). For a "when" decision, swap the series. For a
  "how much" decision on retail data such as M5, add a newsvendor planner: the order
  quantity is the forecast quantile at the cost ratio. That is about 1–2 hours.
- **Venue wifi fails.** The in-memory store, cached data and cached models run fully
  offline. Form mode works without Mistral. The recorded video is the last resort.
