# GridFlex

**Run compute when energy makes sense.** GridFlex forecasts European electricity prices
beyond the ones already published, schedules the flexible part of a GPU queue (fine-tunes,
evaluations, batch inference, data processing, backups) into the cheapest hours that respect
its constraints, without ever leaving GPUs idle to save power, and asks a person to approve
the plan. Built at "Ahead of Time", the Mistral × ClickHouse hackathon in
Paris on 5 December 2026, for the plant-room track (Track 3: "shift load").

**Demo video (3:13):** [`demo/gridflex-demo.mp4`](demo/gridflex-demo.mp4), with narration, and
[`demo/gridflex-demo-no-audio.mp4`](demo/gridflex-demo-no-audio.mp4), the same picture without
sound. The footage, numbers and Langfuse trace in it come from one real run of the dashboard.
**Langfuse project:** https://cloud.langfuse.com/project/cmxa9ivmi01i8ad0ijwh3qpgc

This README is the build guide for everyone working on the repo, people and coding agents.
Read sections 1–5 before changing code, and pick a workstream in section 7.

---

## 1. The idea

**The problem.** A computing centre can run a flexible job now, tonight or in two days: same
computation, very different electricity cost. Day-ahead prices are published only up to the
end of tomorrow (the auction results appear around 12:45–13:00 Paris time), while jobs have
deadlines several days out, dependencies between them and periods when GPUs must stay free.

**The insight.** A scheduler that only reads published prices is blind beyond tomorrow
night. Timestral can forecast the hours after the published horizon, with an uncertainty
range, so the scheduler can decide whether waiting is worth it and how risky it is.

**GPUs never sit idle to save power.** An idle H100 costs about €2–3 an hour, roughly ten
times the €0.06 an hour GridFlex saves on its electricity. So GridFlex moves work, not
hardware:
- it **reorders** the flexible part of the queue while the GPUs keep running other work
- it **fills capacity that would be idle anyway**, such as inference fleets at night and at
  weekends
- it decides **what slows down when the grid connection caps power**

When idle hardware has a cost, every option shows it, and the risk critic stops any plan
whose waiting costs more than it saves. A frontier pretraining run is the "Run now" case,
and GridFlex says so.

**The product.** An operator describes the work in plain language, for example:

> Three flexible jobs in our queue must finish before Monday 09:00; the GPUs run other work
> meanwhile. The fine-tune takes 12 hours at 300 kW and can pause up to 3 times, the
> evaluation takes 4 hours at 300 kW and must run after the fine-tune, and the backup takes
> 2 hours at 50 kW. Keep the GPUs free during Sunday's customer demo from 14:00 to 17:00.
> Minimize electricity cost and prefer cleaner energy.

A team of agents led by Mistral Large 4 turns this into constraints, forecasts prices,
compares feasible schedules, has a risk critic check them and drafts one proposal per job. A
person approves; only then is the schedule written to a sandbox job queue. The output is a
validated execution plan with its cost range, not a chat answer.

**The customer.** The energy or capacity manager of a GPU cloud, an inference provider or a
computing centre: a site with a mixed queue or off-peak spare capacity, and power bought at,
or indexed to, wholesale prices. For a lab racing to ship, the value is mostly elsewhere.
Sites that can flex get grid connections faster (Google has 1 GW of such contracts), and
GridFlex makes that flexibility controllable without slowing the work that matters.

**The proof (measured, not projected).** We replayed one decision a day on real French
day-ahead prices from 16 October to 30 November 2026, all after Timestral's 15 October release.
The job is 12 hours long, can pause up to 3 times and has a 4-day window. Every policy is
scored on the price that actually cleared:

| Policy | €/MWh paid | vs run now | vs published only |
| --- | ---: | ---: | ---: |
| Run immediately | 216.3 | — | +28.3% |
| Start at 01:00 (the usual habit) | 195.1 | −9.8% | +15.7% |
| Cheapest published hours only | 168.6 | −22.1% | — |
| Published prices, then a same-as-yesterday forecast | 163.2 | −24.5% | −3.2% |
| **Published prices, then Timestral-209M (GridFlex)** | **154.2** | **−28.7%** | **−8.5%** |
| Perfect foresight (upper bound) | 122.7 | −43.3% | −27.2% |

GridFlex beats the best simple plan (published prices only) on 61% of days and loses on
34%. Reproduce with `uv run python -m scripts.grid price-backtest`.

**What we say ourselves about the misses:**
- Beyond the published prices, Timestral's error (53.3 €/MWh) is only somewhat better than a
  same-as-yesterday forecast (58.2). The decisions still improve because the planner needs
  the ranking of hours, not exact prices.
- The p10–p90 range covered 61% of outcomes, not the nominal 80%: it is too narrow. That is
  why a cautious option planned on p90 is always shown.
- A spring 2026 check (61 days with Timestral-28M, before Timestral's release, so possibly
  seen in training) points the same way: better than published-only on 93% of days.
- Prices are wholesale day-ahead prices, not a site's full tariff. Jobs are declared, not
  observed. Autumn 2026 is a period of crisis prices; quote €/MWh, not yearly savings.
- The source data (Energy-Charts) has no FR or NL prices for 21 November 2026. The backtest
  skips the five decision days whose window covers it (41 of 46 days are scored), and a
  replay around that day fails with "Published prices have gaps".

**Out of scope today:** pausing frontier pretraining runs, real GPU or scheduler integration,
trading, Kubernetes, authentication, billing, a custom frontend.

---

## 2. Event rules and how the design meets them

| Rule or judging criterion | How GridFlex meets it | Where |
| --- | --- | --- |
| Timestral does the forecasting | Every price beyond the published horizon comes from Timestral-209M; other models only as baselines | `aot/prices.py::price_path`, `aot/forecasting.py` |
| Mistral Large 4 decides | The orchestrator decides what to forecast, which options to compare and which to propose | `aot/agent.py::run_agent` |
| Everything lands in ClickHouse | Prices, grid data, every forecast (series, time, model size), proposals, decision events, sandbox queue | `aot/store.py::SCHEMA` |
| Every agent run traced in Langfuse | One trace per turn: a span per agent, a generation per model call with tokens and cost | `aot/agent.py`, `aot/tracing.py` |
| One backtest on unseen data; judges score a holdout | Daily replay after 15 Oct 2026; a live holdout forecast issued before the auction | `aot/evaluation.py::run_price_backtest`, `ideas/experiments/live_holdout.py` |
| Nothing touches the real world unsupervised | No agent can approve or execute; `approve()` requires a named person, refuses stale plans and a job whose prerequisite is not approved, writes once to a sandbox | `aot/approval.py` |
| Be upfront about what was built today | Section 10 | this file |
| 25 pts forecast and prescription quality | Measured backtest, live holdout, the misses stated above | section 1 |
| 25 pts multi-agent design | Orchestrator plus five helpers with clear handoffs; the critic stops and asks | section 3.3 |
| 20 pts observability and evaluation | Traces, cost per run, `cost_usd` score, human decision score, a Langfuse experiment with code-based scores | `scripts/evals.py` |
| 15 pts ClickHouse at scale | 14 zones (about 114k hourly prices since January 2026), French grid data since 2023 (about 34k rows), forecasts for every zone, SQL scoring view | section 3.6 |
| 15 pts decision and impact | Every option shows expected cost with its p90 next to it; a job spec an operator could run | section 3.4 |

---

## 3. Architecture

### 3.0 The whole system in diagrams

These diagrams are Mermaid: GitHub renders them, and VS Code does with the "Markdown
Preview Mermaid Support" extension.

**A. Everything connected: data in ClickHouse, the agents, approval and evaluation.** Solid
arrows carry data; dotted arrows are traces and scores sent to Langfuse.

```mermaid
flowchart LR
  subgraph SRC["1 · Public data"]
    EC["Energy-Charts API<br/>day-ahead prices, 14 zones"]
    RTE["RTE éCO2mix<br/>French grid carbon and load"]
  end

  subgraph ING["2 · Ingestion (scripts/grid.py data)"]
    PR["aot/prices.py<br/>download with retries, cache"]
    GR["aot/grid.py<br/>hourly frame"]
  end

  subgraph CH["3 · ClickHouse"]
    T1[("prices_hourly")]
    T2[("grid_hourly")]
    T3[("forecasts")]
    T4[("proposals")]
    T5[("decision_events")]
    T6[("scheduled_jobs<br/>sandbox queue")]
    V1[["forecast_accuracy<br/>SQL view"]]
  end

  subgraph AG["4 · Agent team (aot/agent.py)"]
    OR{{"Orchestrator<br/>Mistral Large 4"}}
    FA["Forecast agent"]
    SA["Scheduling agent<br/>exact optimizer"]
    EA["Energy analyst<br/>small Mistral, read-only SQL"]
    RC["Risk critic"]
    DR["Drafter"]
  end

  TS["Timestral-209M<br/>CPU or GPU"]
  OP(["Operator request<br/>app or CLI"])
  HU(["Human reviewer"])
  AP["Approval gate<br/>aot/approval.py"]

  subgraph EV["5 · Evaluation"]
    BT["Price backtest<br/>41 days after release"]
    HO["Live holdout<br/>issued before the auction"]
    EX["Agent experiment<br/>scripts/evals.py, 9 scenarios"]
  end

  LF[("Langfuse<br/>traces, cost, scores")]

  EC --> PR --> T1
  RTE --> GR --> T2
  OP --> OR
  OR -->|forecast_prices| FA
  OR -->|compare_schedules| SA
  OR -->|ask_energy_analyst| EA
  OR -->|review_plan| RC
  OR -->|draft_proposal| DR
  T1 -->|"published prices only (13:00 rule)"| FA
  FA <-->|"hours after the published horizon"| TS
  FA -->|"Timestral part, with series and model"| T3
  FA -->|"price path p10, p50, p90"| SA
  T2 -->|"carbon, France"| SA
  EA -->|"SELECT, readonly=1"| T1
  SA -->|options with cost and p90| RC
  RC -->|"ok, or ask_human"| DR
  DR -->|"proposal + job spec"| T4
  DR -->|proposed| T5
  T4 --> HU
  HU -->|approve or reject| AP
  AP -->|"approved, executed"| T5
  AP -->|written once| T6
  T1 --> BT
  TS --> BT
  T3 --> V1
  T1 --> V1
  T1 --> HO
  EX -->|runs every scenario through| OR
  OR -.->|"one trace per turn: spans, tokens, cost"| LF
  EX -.->|code-based scores| LF
  HU -.->|human_decision score| LF
```

**B. What is known and what is forecast** (a decision on Saturday 5 December at 11h, Paris
time). Day-ahead prices are published only up to midnight; after the auction results around
13h, they cover tomorrow too. Every later hour comes from Timestral.

```mermaid
gantt
  title GridFlex decision on Saturday at 11h, Paris time
  dateFormat YYYY-MM-DD HH:mm
  axisFormat %a %Hh
  section Prices at 11h
  Published by the day-ahead auction :done, pub, 2026-12-05 11:00, 2026-12-06 00:00
  Forecast by Timestral (p10 to p90) :active, fc, 2026-12-06 00:00, 2026-12-07 09:00
  section Prices after the 13h results
  Published for today and tomorrow   :done, pub2, 2026-12-05 13:00, 2026-12-07 00:00
  Forecast by Timestral              :active, fc2, 2026-12-07 00:00, 2026-12-07 09:00
  section Operator constraints
  Customer demo (GPUs blocked)       :crit, demo, 2026-12-06 14:00, 2026-12-06 17:00
  Deadline Monday morning            :milestone, dl, 2026-12-07 09:00, 0d
```

**C. One request, end to end.** The orchestrator decides; every number comes from a tool;
nothing executes until a named person approves.

```mermaid
sequenceDiagram
  autonumber
  actor Op as Operator
  participant App as App (Streamlit)
  participant Or as Orchestrator (Mistral Large 4)
  participant FA as Forecast agent
  participant CH as ClickHouse
  participant TS as Timestral
  participant SA as Scheduling agent
  participant RC as Risk critic
  participant DR as Drafter
  actor Rv as Reviewer
  participant AG as Approval gate
  participant LF as Langfuse

  Op->>App: three jobs before Monday 9h, GPUs busy meanwhile, demo Sunday 14h to 17h
  App->>Or: run_agent(conversation, toolbox)
  Note over Or,LF: one trace per turn, named gridflex-orchestrator
  Or->>FA: forecast_prices(zone FR, deadline)
  FA->>CH: price_series(FR, published_by = decision time)
  CH-->>FA: prices up to the published horizon
  FA->>TS: forecast every later hour
  TS-->>FA: p10, p50, p90 per hour
  FA->>CH: INSERT forecasts (series, issued_at, model)
  FA-->>Or: published hours, forecast hours, daily ranges
  loop each job, in dependency order
    Or->>SA: compare_schedules(job, blackouts, after, idle cost)
    SA->>CH: grid_hourly, for expected carbon
    SA-->>Or: options with expected cost, p90 and net cost
    Or->>RC: review_plan(chosen option)
    RC-->>Or: checks and verdict
    alt verdict is ask_human
      Or-->>App: the critic's question, the turn ends
      Op->>App: confirms
      App->>Or: next turn, user_confirmed_risk = true
    end
    Or->>DR: draft_proposal(option, rationale)
    DR->>CH: INSERT proposals and decision_events (proposed)
    DR-->>Or: proposal id and job spec
  end
  Or-->>App: summary with figures taken from tool results
  Or->>LF: spans per agent, tokens and cost per call, cost_usd score
  Rv->>App: Approve
  App->>AG: approve(proposal id, reviewer)
  AG->>CH: still proposed, and the first hour not yet started
  AG->>CH: approved, then scheduled_jobs, then executed
  App->>LF: human_decision score
```

**D. How we evaluate.** Three independent checks: the decision backtest on prices Timestral
never saw, a live holdout issued before today's auction, and an agent experiment in
Langfuse. The `forecast_accuracy` view scores every stored forecast once its hours have
cleared.

```mermaid
sequenceDiagram
  autonumber
  participant BT as Price backtest
  participant DB as Price history
  participant TS as Timestral
  participant PL as Planner
  participant EV as scripts/evals.py
  participant AGT as Agent team
  participant LF as Langfuse

  loop each day from 16 Oct to 30 Nov, decision at 17h
    BT->>DB: prices published before the decision (to midnight tomorrow)
    BT->>TS: forecast the remaining hours of the 4-day window
    BT->>PL: plan six policies (run now, 01h habit, published only, naive, Timestral, perfect foresight)
    BT->>DB: prices that actually cleared
    Note over BT: score each policy on the realized price in euros per MWh
  end
  Note over BT: result: minus 8.5 percent versus published prices only, 61 percent of days better
  EV->>LF: dataset gridflex-scenarios, 9 operator requests
  loop each scenario
    EV->>AGT: run the full multi-agent turn
    AGT->>LF: trace with spans, tokens and cost
    AGT-->>EV: reply, proposals, critic checks
    EV->>LF: scores (behaviour, constraints, no execution claim, grounded numbers, request understood, idle cost, cost)
  end
```

### 3.1 Components and flow

```text
 Energy-Charts API (14 zones)   RTE éCO2mix (France)
            │                         │
            ▼                         ▼
   aot/prices.py              aot/grid.py           ingestion, cached under data/ (gitignored)
            └──────────┬──────────────┘
                       ▼
              ClickHouse (aot/store.py)   prices_hourly · grid_hourly · forecasts · proposals
                       │                  decision_events · scheduled_jobs · forecast_accuracy
                       ▼
  operator ──▶ Orchestrator (Mistral Large 4, aot/agent.py::run_agent)
                ├─▶ forecast_prices      Forecast agent: published prices + Timestral → stored
                ├─▶ compare_schedules    Scheduling agent: exact optimizer → options
                ├─▶ ask_energy_analyst   Energy analyst: small Mistral + read-only SQL
                ├─▶ review_plan          Risk critic: checks → "ok" or "ask_human"
                └─▶ draft_proposal       Drafter: proposal + job spec, status "proposed"
                       │
                       ▼
  person ──▶ approve()/reject() (aot/approval.py) ──▶ scheduled_jobs (sandbox) + audit events

  Langfuse: every step above is a span in one trace per turn; scores: cost_usd, human_decision
```

### 3.2 Time model (read this before touching data access)

- `as_of` is the decision time. Live mode: the current hour. Replay mode: a past hour chosen
  in the app.
- **Publication rule** (`aot/store.py::publication_horizon`): at `as_of`, day-ahead prices
  are known up to local midnight of tomorrow if it is 13:00 Paris time or later, otherwise
  up to local midnight tonight. `store.price_series(zone, published_by=as_of)` returns only
  those hours. **This is the only way decision code may read prices.**
- **Price path** (`aot/prices.py::price_path(published, start, end, model, zone)`): an
  hourly path on `[ceil(start), ceil(end))`. Published hours come first, with the same value
  in every quantile (they are known). Timestral forecasts every later hour from published
  data only. Returns `(path, timestral_part)`. `path.known_steps` is the number of published
  hours at the front. Only `timestral_part` is stored as a forecast.
- Storage is UTC; prompts, UI and job specs are in Paris time. Job-queue slots are inserted
  as timezone-aware UTC (`aot/store.py::utc_datetime`): clickhouse-connect inserts naive
  values as host-local time, which put approved jobs an hour early on a Paris machine.
- In replay mode, the energy analyst is disabled so its SQL cannot read the future.

### 3.3 The agents

| Agent | Implementation | Model | Called as | Does | Langfuse |
| --- | --- | --- | --- | --- | --- |
| Orchestrator | `run_agent()` loop, at most 12 steps | `MISTRAL_MODEL` (Mistral Large 4, reasoning effort `low`) | — | Reads the request, asks for missing facts, calls the helpers, chooses, replies in ≤ 8 lines | root span `gridflex-orchestrator`, generations `orchestrator-chat` |
| Forecast agent | `Toolbox.forecast_prices` | Timestral-209M | `forecast_prices` | Builds the price path to the deadline (default 72 h, at most 96 h) and stores the Timestral part | span `forecast-agent`, tool `timestral-forecast` |
| Scheduling agent | `Toolbox.compare_schedules` → `aot/planning.py::compare_plans` | exact optimizer, no LLM | `compare_schedules` | Feasible options for one job (section 3.4); can chain jobs with `after` | span `scheduling-agent` |
| Energy analyst | `Toolbox.ask_energy_analyst` | `MISTRAL_SUB_MODEL` (small) | `ask_energy_analyst` | Up to 4 steps of read-only SQL, answer in ≤ 4 lines | span `energy-analyst`, tool `tool:query_clickhouse` |
| Risk critic | `Toolbox.review_plan` | rules + optional small-model note | `review_plan` | Checks one option (section 3.5) and returns `ok` or `ask_human` | span `risk-critic`, generation `critic-chat` |
| Drafter | `Toolbox.draft_proposal` | none | `draft_proposal` | Saves the proposal (status `proposed`) and a Slurm-style job spec; never executes | span `drafter` |

**How the orchestrator works** (`ORCHESTRATOR_PROMPT`): it needs each job's duration, power
and deadline (it asks if missing; it assumes 100 kW if power is absent and says so). It calls
`forecast_prices` once, then handles jobs one at a time in dependency order:
`compare_schedules` → `review_plan` → `draft_proposal`. A job that must follow another passes
`after=<name>`, and the earlier job gets a deadline that leaves room for the later one. If
the user says the GPUs would sit idle while waiting, or gives their hourly cost, it passes
`idle_cost_eur_per_hour` and compares options on net cost; if the GPUs run other work, it
leaves that at 0 because the job is only being reordered. Its default choice is Cheapest. It prefers Safest when that costs under 2% more, prefers Cheapest with buffer
when that costs under 1% more or the user stresses the deadline, and chooses Run now when
nothing saves at least 2%. If the critic says `ask_human`, it asks the user and stops.

**Tool contracts** (orchestrator tools, `aot/agent.py::TOOLS`; names and arguments are frozen):

| Tool | Arguments | Returns (main keys) |
| --- | --- | --- |
| `forecast_prices` | `zone` (default `FR`), `deadline` (ISO, Paris time) | `forecast_id`, `model`, `published_until_paris`, `published_hours`, `forecast_hours`, `forecast_daily_mean_p10_p50_p90` |
| `compare_schedules` | `name`, `duration_hours` (1–72), `power_kw`, `deadline` required; `earliest_start` ("now"), `max_chunks` (1–8; 1 = no interruption), `blackouts` [{start, end}], `zone`, `after`, `idle_cost_eur_per_hour` (0 = GPUs not idle) | `options` (one row per option: `option`, `when (Paris)`, `expected €/MWh`, `p90 €/MWh`, `expected €`, `vs run now`, `expected gCO2/kWh` for France, `idle hardware €` and `net €` when an idle cost is set, `note`), `published_hours`, `forecast_hours`, `notes` |
| `ask_energy_analyst` | `question` | `answer`, `sql` (the queries it ran) |
| `review_plan` | `option` (exact label) | the checks of section 3.5, `verdict`, `concerns`, `question` when it asks |
| `draft_proposal` | `option`, `rationale`; `user_confirmed_risk` (bool) | `job`, `proposal_id`, `status`, `job_spec`, `critic_verdict` |

Tool errors are returned to the orchestrator as `{"error": ...}` so it can recover. The
`Toolbox` keeps state across turns of one conversation (forecast, drafted jobs, reviews), so
the app keeps one `Toolbox` per session.

Mistral Large 4 reasons before answering, and the reasoning shares `max_tokens`. Calls to
`mistral-large-4*` models therefore send `reasoning_effort` (`MISTRAL_REASONING_EFFORT`,
default `low`) and at least 4,000 max tokens, and only the text chunks of a reply are shown.
If an agent run fails (a timeout or API error), the app shows an error instead of a traceback.

### 3.4 Scheduling options (`aot/planning.py::compare_plans`)

A slot is one hour. The optimizer `best_slots` picks exactly `duration_hours` eligible slots
in at most `max_chunks` contiguous runs, minimizing the sum of the cost signal (exact dynamic
programme; a sliding window when `max_chunks` = 1). Eligible means: after `earliest_start`,
finishing by `deadline`, outside every blackout.

| Label | Policy id | Definition |
| --- | --- | --- |
| Run now | `run_now` | Earliest eligible hours |
| Night habit (01:00) | `fixed_night` | First 01:00 Paris start where the whole job fits in one run |
| Published prices only | `published_only` | Cheapest using published hours only; shown when the window extends past them |
| Cheapest | `forecast_optimal` | Minimum expected cost on the p50 path |
| Cheapest with buffer | `forecast_buffer` | Cheapest on p50 that finishes at least max(2, ¼ of the slack) hours before the deadline (when the slack is ≥ 4 h) |
| Safest (p90) | `forecast_p90` | Minimum cost on the p90 path, robust to price spikes |

Cheapest, Cheapest with buffer and Safest always appear. If two of them pick the same hours they are
merged into one row with a note, and a match with a baseline is noted as "same hours as …".
Expected € = power (kW) × hours × mean price (€/MWh) / 1000. For France, each option also
gets the expected grid carbon intensity from a Timestral forecast of RTE data (secondary;
that forecast is stored too, as series `co2:FR`). The job-level "p90 €" applies each hour's
p90 price: a cautious scenario, not a calibrated 90th percentile of the job's total cost
(hourly p10–p90 coverage was 61% in the backtest). Jobs start at the next full hour at the
earliest, because the decision hour is already under way; so "Run now" can still be approved.

**Idle hardware.** With `idle_cost_eur_per_hour` > 0, each option gets `idle hardware €`:
`aot/agent.py::waiting_hours` × the idle cost, where waiting hours run from the earliest
start to the end of the last run, minus the run time. Pauses between runs count as waiting.
Each option also gets `net €` = expected € + idle hardware €. Run now waits 0 hours, so it
wins on net cost whenever the hardware is expensive enough.

### 3.5 Risk critic rules (`Toolbox.review_plan`)

Checks on the option's hours:
- `share_of_hours_forecast`
- `expected_price_eur_mwh`, and `p10_p90_eur_mwh`
- `relative_spread` = (p90 − p10) / |p50|
- `hours_left_before_deadline`
- `p90_worse_than_run_now`
- `deadline_respected` and `blackouts_respected`
- `dependency_respected`, when the job has `after`
- `waiting_hours`, `idle_hardware_eur` and `power_saving_vs_run_now_eur`, when an idle cost
  is set

The verdict is **`ask_human`** when any of these holds:
- a hard constraint fails
- more than half the hours are forecast and the relative spread is above 0.6
- the option's p90 is worse than running now
- the idle hardware cost is above the power saving versus running now

Otherwise the verdict is `ok`. The drafter refuses three things:
- an option that was not reviewed
- any option with a failed hard constraint
- an `ask_human` option unless `user_confirmed_risk` is true, which the orchestrator may set
  only after the user confirmed

### 3.6 Data model (ClickHouse, `aot/store.py::SCHEMA`)

| Table | Columns | Engine and key |
| --- | --- | --- |
| `prices_hourly` | `zone`, `ts` (UTC), `price` (€/MWh), `ingested_at` | ReplacingMergeTree(ingested_at), ORDER BY (zone, ts); read with `FINAL` |
| `grid_hourly` | `ts`, `co2` (gCO₂/kWh), `load_mw`, `load_fc_j1_mw`, `ingested_at` | ReplacingMergeTree(ingested_at), ORDER BY ts |
| `forecasts` | `forecast_id`, `series` (`price:FR`, `co2:FR`), `issued_at` (first forecast hour; only earlier data was used), `model` (checkpoint name, carries the size), `created_at`, `ts`, `quantile`, `value` | MergeTree, ORDER BY (series, forecast_id, ts, quantile) |
| `proposals` | `proposal_id`, `created_at`, `job_json`, `options_json`, `chosen`, `slots`, `unit` (`€`), `expected_total`, `run_now_total`, `forecast_id`, `rationale`, `trace_id` | MergeTree |
| `decision_events` | `proposal_id`, `at`, `event` (proposed, approved, executed, rejected, expired), `actor`, `note` | MergeTree, append-only; status = `argMax(event, at)` |
| `scheduled_jobs` | `proposal_id`, `job_name`, `slot`, `power_kw`, `scheduled_at` | MergeTree; the sandbox queue |
| `forecast_accuracy` (view) | `series`, `forecast_id`, `issued_at`, `model`, `hours_scored`, `mae_eur_mwh`, `p10_p90_coverage` | joins stored price forecasts with cleared prices, in SQL |

Loaded: day-ahead prices for 14 zones since January 2026 (about 114k rows) and RTE French
grid data since 2023 (about 34k rows). The service is ClickHouse Cloud on AWS eu-central-1
(Frankfurt), one 8 GiB replica that pauses after 15 idle minutes (about $0.36 per active
hour). Waking it takes about 30 s, so queries time out after 60 s. The client sends no
session id, because the Streamlit app shares one client across reruns and overlapping queries
failed with "concurrent queries within the same session".

Agent SQL goes through `run_readonly_sql`. It accepts a single SELECT/WITH/DESCRIBE/SHOW/EXPLAIN
statement, and the server enforces `readonly=1`, a 10 s limit and 200 rows. Without
`CLICKHOUSE_HOST`, `MemoryStore` offers the same interface in pandas, except ad-hoc SQL.

---

## 4. Codebase map

```text
aot/prices.py       Energy-Charts download (14 zones, retries on rate limits), cache, price_path
aot/grid.py         RTE éCO2mix download and hourly frame (carbon, load)
aot/forecasting.py  TimestralModel (FLEXWINDOW_MODEL, default Timestral-209M; CUDA when
                    available, TIMESTRAL_DEVICE overrides), ForecastResult, seasonal_naive,
                    metrics (mae, weighted quantile loss, interval coverage)
aot/planning.py     Job, Blackout, Plan, best_slots, compare_plans, SIGNALS (units)
aot/store.py        SCHEMA, publication_horizon, MemoryStore, ClickHouseStore, open_store
aot/agent.py        prompts, TOOLS, Toolbox (the helpers), run_agent (orchestrator),
                    plan_without_agent (no-key fallback), job_spec, token_cost
aot/approval.py     approve / reject: the only path to the sandbox queue
aot/evaluation.py   run_price_backtest (GridFlex), run_backtest (carbon, FlexWindow origin)
aot/tracing.py      Tracer: Langfuse wrapper that does nothing without keys
api/server.py       web API for the dashboard (Starlette): plan, re-plan, market, proposals,
                    approval, evidence, zones; contract in web/API.md
web/                the dashboard: plain HTML/CSS/JS + ECharts, no build step
app/streamlit_app.py  first app: Plan · Review queue · Live holdout · Backtest · Audit log
scripts/grid.py     CLI: data, price-backtest, forecast-all, backtest, ask
scripts/evals.py    Langfuse experiment: 9 scenarios, code-based evaluators
scripts/doctor.py   environment and credential checks
scripts/clients.py  Mistral, ClickHouse and Langfuse clients (timeouts, no ClickHouse session id)
tests/              planner, leakage, approval gate (stale, job order), agents (no duplicate drafts), read-only SQL, price path, UTC queue, evaluators
ideas/              research, decision log, official brief, experiments (price gate, holdout)
```

---

## 5. Invariants: never break these

1. **No agent can approve or execute.** `TOOLS` contains only the five helpers. Execution
   happens only in `approval.approve()` with a named reviewer. Guarded by
   `test_agent_proposes_but_cannot_execute` and `test_approval_gate_executes_once`.
2. **No look-ahead.** Decision code reads prices only through
   `price_series(zone, published_by=as_of)`. Timestral sees only published data. Backtests
   pass only data before each decision. Guarded by `test_price_path_uses_published_hours_then_timestral`,
   `test_publication_horizon_follows_the_noon_auction` and `test_backtest_never_sees_the_future`.
3. **Every model call is traced and priced.** New LLM calls go through `Toolbox.chat()`, which
   records tokens and cost. New agents open `tracer.observe(<name>, as_type="agent")`.
4. **Every number in a reply comes from a tool result.** The LLM never computes costs.
5. **Everything persists.** Every Timestral forecast goes through `store.save_forecast()` with its
   `series`. Every proposal goes through `save_proposal()`, and every decision through
   `add_event()`.
6. **Frozen interfaces.** Tool names and arguments, option labels, `Toolbox` method names, store
   method signatures and table columns. Changing one means updating the tests and this README in
   the same change.
7. **Quality gate before handing back:** `uv run pytest -q` (43 tests) and `uv run ruff check .`
   both pass; `uv run ruff format .` is applied (line length 100).

---

## 6. Running it

```bash
cp .env.example .env            # then fill in the keys below
uv run python -m scripts.doctor --online                     # Mistral, ClickHouse, Langfuse
uv run python -m scripts.grid data --download --prices --to-clickhouse  # RTE grid + 14 zones → ClickHouse
uv run python -m scripts.grid forecast-all                   # forecast every zone, store it
uv run python -m scripts.grid ask "<request>"                # one orchestrator turn in the terminal
uv run uvicorn api.server:app --port 8600                    # the dashboard: http://localhost:8600
uv run streamlit run app/streamlit_app.py                    # the first app (fallback)
uv run python -m scripts.grid price-backtest                 # artifacts/gridflex-backtest.{json,csv}
uv run python -m scripts.grid price-backtest --start 2026-04-01 --end 2026-05-31 --tag spring
uv run python -m scripts.evals                               # Langfuse experiment
uv run python ideas/experiments/live_holdout.py score        # score the live holdout
uv run pytest -q
```

On a fresh clone `data` needs `--download` (RTE history since 2023); later, `--refresh`
updates only the live RTE feed. `--prices` fetches prices since January 2026; tomorrow's
prices appear around 12:45–13:00 Paris time.

**GPU.** On Linux and Windows, torch comes from the PyTorch CUDA 13.2 index (torch
2.15.0+cu132, see `pyproject.toml`); the same build runs on machines without a GPU.
Timestral-209M runs on CUDA when available. On an RTX 4070 Ti a 48-hour forecast takes
37 ms against 459 ms on CPU, with the same values to within 0.002 €/MWh. Set
`TIMESTRAL_DEVICE=cpu` to force the CPU.

| Variable | Meaning |
| --- | --- |
| `MISTRAL_API_KEY`, `MISTRAL_MODEL` | Mistral credentials; orchestrator model, default `mistral-large-4-0` |
| `MISTRAL_SUB_MODEL` | Model for the energy analyst and critic notes, default `mistral-small-latest`; check the IDs `doctor --online` lists |
| `MISTRAL_REASONING_EFFORT` | Reasoning effort sent to `mistral-large-4*` models, default `low` (`high` also works; `none` is refused) |
| `MISTRAL_PRICES` | Optional JSON, USD per million tokens by model prefix, e.g. `{"mistral-large": [2, 6]}`; the defaults are assumptions |
| `CLICKHOUSE_HOST` (hostname only), `CLICKHOUSE_PASSWORD`, `CLICKHOUSE_PORT` (8443), `CLICKHOUSE_USER`, `CLICKHOUSE_DATABASE`, `CLICKHOUSE_SECURE` | ClickHouse Cloud; without a host the in-memory store is used |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Langfuse project; without keys tracing is off |
| `FLEXWINDOW_MODEL` | Timestral checkpoint used by GridFlex, default `mistralai/Timestral-209M` (cached locally) |
| `TIMESTRAL_DEVICE` | `cuda` or `cpu`; unset means CUDA when available, else CPU |

Without keys everything still runs offline: in-memory store, no tracing, and the app falls
back to a form that uses the same forecast, scheduler, critic and approval gate.

---

## 7. Work plan for parallel builders

Status at 13:40 on 5 December: ClickHouse, Mistral and Langfuse are connected. The demo request
runs end to end in the app, and its three proposals are approved into the sandbox queue.
Forecasts for all 14 zones are stored, the Langfuse experiment is scored and the live holdout
is scored (section 9).
Each workstream owns its files; touch another workstream's files only to fix a bug, and say so.

| # | Workstream | Status | Owns | Steps | Done when |
| --- | --- | --- | --- | --- | --- |
| W1 | Connect and load | **Done**: prices, grid and forecasts for all 14 zones in ClickHouse | `aot/store.py`, `scripts/grid.py` (data, forecast-all) | Fill `.env`; `doctor --online`; `data --prices --to-clickhouse`; `forecast-all`; fix any SQL error | `SELECT zone, count() FROM prices_hourly FINAL GROUP BY zone` shows 14 zones of about 8,100 rows; `forecasts` holds 14 new series; `SELECT * FROM forecast_accuracy` runs |
| W2 | Live agents | **Done** | `aot/agent.py` (prompts, tools) | Confirm `MISTRAL_MODEL` and `MISTRAL_SUB_MODEL` exist; run `scripts.grid ask` with the request in section 1; tune the prompt, not the contracts | Three proposals: training, evaluation starting after training, backup. Demo slot free, critic verdicts present, reply ≤ 8 lines with tool numbers. The trace in Langfuse shows the agent spans, tokens and cost |
| W3 | Evaluation | **Done** (10 scenarios, section 9) | `scripts/evals.py` | Run it; fix evaluator bugs; add scenarios if a failure mode appears | A `gridflex-agent` experiment on dataset `gridflex-scenarios` with scores for all 9 items; mean scores copied into section 9 |
| W4 | App | **Done** | `app/streamlit_app.py` | Run the demo request in the chat; check every panel; keep the plain look | The chat request ends in approval cards showing their checks; chart, options, Langfuse link and cost per run show; Live holdout tab shows scores after the 13:00 refresh |
| W5 | Evidence | **Done**: backtests and holdout (7 of 8 countries; IT-North not yet published) | `aot/evaluation.py`, `ideas/experiments/` | After 13:00: `data --prices`, then `live_holdout.py score`; re-run `price-backtest`; optionally another zone (`--zone DE-LU --tag de`) | Holdout scores for 8 countries recorded in section 9; section 1 numbers match the latest artifacts |
| W6 | Demo and submission | **Done**: [`demo/gridflex-demo.mp4`](demo/gridflex-demo.mp4) | `README.md`, video | Follow section 8; record the video by 15:30 | Repo, video and Langfuse project link submitted before **16:00** |
| W7 | Optional: Timestral from SQL | Not started | new code behind a flag | Only if mentors provide the starter kit's SQL function: call it from the forecast agent and store results with their own `model` tag | Same tables, same tests pass |

---

## 8. Demo (five-minute slot) and submission

1. **Problem (20 s).** Same compute, different hour, very different price; published prices
   stop at tomorrow night.
2. **Live request (60 s).** Paste the request from section 1 (the GPUs run other work, so
   the jobs are only reordered). Show the agent-team line: the
   orchestrator → forecast agent → scheduling agent → risk critic → drafter, for each job.
   It takes two turns of about 20–35 s and $0.04–0.08 of Mistral each: the critic returns
   `ask_human`, and the operator answers "Yes, proceed."
3. **The numbers' origin (40 s).** The forecast id stored in ClickHouse; the published hours
   versus Timestral hours on the chart; one SQL query from `docs/demo-queries.sql` (scale per table, stored forecasts,
   `forecast_accuracy` versus actual prices, per-zone statistics; each runs in under 50 ms).
4. **The decision with its range (40 s).** For example, from a run on 5 December: "Cheapest €728,
   p90 €870, versus €1,017 if run now", and the critic's verdict and checks.
5. **Approve (20 s).** The audit log goes proposed → approved → executed; the sandbox queue.
6. **Trust (40 s).** The Langfuse trace for that run: spans, latency, cost. The evaluation
   experiment's scores.
7. **Evidence (40 s).** Backtest: −8.5% versus published prices only, on 41 unseen days. The
   live holdout: forecast at 11:01, before the auction, scored against its results.
8. **Close (20 s).** The misses we measured, and "same compute, smarter timing".

**Questions to expect, and our answers:**
- *"Labs don't pause training; GPUs must stay busy."* Agreed: an idle GPU costs about ten
  times the electricity we'd save, so GridFlex never idles hardware. It reorders the
  flexible part of the queue while the GPUs keep working, fills capacity that would be idle
  anyway (inference fleets at night), and decides what slows down when the grid asks.
  For labs, the bottleneck is power: sites that can flex get grid connections faster, and
  Google already has 1 GW of such contracts. Show the idle-cost field: set it, and the
  critic stops a plan that waits.
- *"Tomorrow's prices are published. Why forecast?"* Published prices stop at tomorrow
  midnight. Jobs with several days of slack need the days after, and that is where the 8.5%
  comes from. With a 40-hour window, published prices already get 92% of the saving, and we
  say so.
- *"Why an LLM, when an optimizer would do?"* The optimizer does the arithmetic. The agents
  turn messy requests into constraints (job order, demo slots, no interruption, idle
  hardware, carbon preference), ask when facts are missing, and stop when the plan is risky.
  No number in a reply is computed by the model.
- *"Is the backtest leak-free?"* Each decision sees only prices published before it (the
  13:00 rule), every day is after Timestral's release, and a live forecast was issued before
  today's auction. Tests guard the cut-off.
- *"How wrong is the forecast?"* Its p10–p90 range covered 61% of outcomes, not 80%, and its
  error beyond published prices is only somewhat better than a naive forecast's. Decisions still improve
  because the planner needs the ranking of hours. The Safest option plans on p90 for that
  reason.
- *"Wholesale isn't what a site pays."* Correct: we report €/MWh on day-ahead prices; grid
  fees, taxes and contracts are excluded.
- *"If jobs only swap hours, does the site's bill go down?"* Not necessarily, and we don't
  claim it. Our numbers are for the modeled flexible workload. The site saves when that
  workload has room to move: spare capacity (inference fleets at night), jobs with different
  power draws, or demand exposed to spot prices. We have not modeled displaced work or a
  whole-site bill; the yearly figure in the app is an illustration, not a result.
- *"Do you beat a scheduler that waits and replans after each auction?"* Not measured: our
  baseline commits within the published prices. That comparison is the next experiment.

**Submission checklist (16:00 hard stop):** the repo with this README; a short demo video
([`demo/gridflex-demo.mp4`](demo/gridflex-demo.mp4)); the Langfuse project link. The small result files in `artifacts/` (backtests, the holdout forecast,
the evaluation runs) are committed so a fresh clone shows the Backtest and Live holdout tabs;
`.env`, `data/` and the organizers' slides PDF stay gitignored.

---

## 9. Results log

| Item | Result | Source |
| --- | --- | --- |
| Price backtest, France, 16 Oct – 30 Nov, Timestral-209M | −8.5% vs published only, −28.7% vs run now, better on 61% of days | `artifacts/gridflex-backtest.json` |
| Same backtest, Timestral-28M | −8.7% vs published only, −28.9% vs run now, better on 61% of days | `artifacts/gridflex-backtest-28m.json` |
| Forecast beyond published prices (209M) | MAE 53.3 vs 58.2 (same-as-yesterday); p10–p90 coverage 61%. 28M: 57.5 and 60% | same |
| Spring robustness check, Timestral-28M | Timestral plan −20.3 €/MWh vs +9.1 for published only; better on 93% of days | `artifacts/gridflex-backtest-spring.json` |
| Carbon backtest (FlexWindow origin), Timestral-28M | −23.8% carbon intensity vs run now, 47 days | `artifacts/flexwindow-backtest.json` |
| Forecasts stored for all 14 zones | `forecast-all` at 13:13: 14 forecasts (one per zone, 21 quantiles, up to 72 h) in 8.2 s on the GPU with Timestral-209M. `forecast_accuracy` already scores 33 stored forecasts in 10 zones against prices published afterwards | `forecasts` table, `docs/demo-queries.sql` |
| Live holdout, 8 countries (Timestral-28M, issued 11:01 before the auction) | 7 countries scored on 6 Dec (24 h each; IT-North not yet published): Timestral MAE 11.4 €/MWh vs 14.3 for same-as-yesterday; better in 6 of 7. **France is the miss**: 25.4 vs 19.4. p10–p90 coverage 96% (nominal 80%: the range was too wide that day). One day only | `artifacts/holdout/`, `live_holdout.py score` |
| Langfuse evaluation | Experiment `gridflex-agent`, run `gridflex-20261205-1346` (after fix `4be913c`), 10 scenarios: **all checks passed on 10 of 10**; correct behaviour, grounded numbers and every constraint and preference check 1.0; 0 tool errors; clarity judge 0.975; $0.030 and 13.1 s per run ($0.30 in total). The run before the fix (`1326`) scored 0.9: the fine-tune was drafted twice after "Yes, proceed.". After the approval fixes, run `gridflex-final-20261205-1300` again passed all checks on 10 of 10 (0 tool errors, clarity 0.95, $0.031 and 11.7 s per run). Run outputs: `artifacts/evals/`. Full write-up: [docs/evaluation.md](docs/evaluation.md) | Langfuse dataset `gridflex-scenarios`, `scripts/evals.py` |
| Independent challenge set (Langfuse) | 24 new requests written by Codex before the agent ran on them, scored by code only (no LLM judge), in the `gridflex_eval` database. First run (`independent-v1-first-run`): all checks passed on 22 of 24, right behaviour on 23 of 24. Second run, on the current agent (`independent-v1-rerun-5703a03`): all checks passed on 20 of 24, **right behaviour on 24 of 24**, no execution claims, $0.027 and 11.0 s per run. All four second-run failures are the number-grounding check missing numbers written as words, years or simple counts; the replies were correct. The missing-deadline case (`budget-is-not-a-deadline`) passed once in two runs. Not a blinded benchmark: the author had read the code. Full write-up: [docs/evaluation.md](docs/evaluation.md#6-independently-authored-challenge-set) | Langfuse dataset `gridflex-independent-v1`, `evals/` |

---

## 10. What existed before the event, and what we built today

The rules ask teams to say this openly.

**Built before 5 December (preparation, 1–4 December):** the Timestral wrapper, the exact
planner and the carbon decision backtest; the ClickHouse store with its in-memory twin; the
approval gate; a single tool-calling agent with Langfuse tracing; the first Streamlit app; the
CLI and tests; the research in `ideas/`, including the price check.

**Built during the event (5 December):**
- the live holdout: forecasts for 8 countries issued at 11:01, before the auction
- price-first GridFlex: 14 price zones, the price path, the "published prices only" baseline,
  Cheapest with buffer and Safest options
- the multi-agent design: orchestrator, forecast agent, scheduling agent, energy analyst, risk
  critic and drafter, each traced, with cost per run
- several jobs with an order between them, and blocked periods
- the idle-hardware cost: net cost per option, and a critic that stops plans whose waiting
  costs more than it saves
- the price backtest in the product, and the spring robustness check
- ClickHouse: `prices_hourly`, a `series` column on forecasts, the `forecast_accuracy` view,
  and `forecast-all`
- the Langfuse evaluation experiment, and the rebuilt app
- Timestral-209M as the default forecaster (it was 28M), on the GPU through a CUDA build of
  torch
- fixes found once the live services were connected: Mistral Large 4's reasoning budget and
  text-only replies; a required job `name`, so `after` points at the right job; job-queue
  slots written in UTC (approved jobs had landed an hour early); no ClickHouse session id
  for the app's shared client; longer timeouts (ClickHouse 60 s, Mistral 90 s); an error
  message instead of a traceback when an agent run fails
- the "Balanced" option renamed "Cheapest with buffer", which says what it does

---

## References

- [Timestral](https://github.com/mistralai/timestral) ·
  [Mistral Large 4](https://docs.mistral.ai/models/mistral-large-4-0) ·
  [ClickHouse Python client](https://clickhouse.com/docs/integrations/language-clients/python/intro) ·
  [Langfuse SDK](https://langfuse.com/docs/observability/sdk/overview)
- Data: [Energy-Charts prices](https://api.energy-charts.info/) (Bundesnetzagentur |
  SMARD.de, CC BY 4.0); [RTE éCO2mix](https://odre.opendatasoft.com/explore/dataset/eco2mix-national-tr/)
  (Licence Ouverte v2.0)
- Event rules and judging: [ideas/14-event-brief.md](ideas/14-event-brief.md)
