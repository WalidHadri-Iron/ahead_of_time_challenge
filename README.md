# GridFlex

**Run compute when energy makes sense.** GridFlex forecasts European electricity prices
beyond the ones already published, schedules flexible AI workloads (training, evaluation,
batch inference, backups) into the cheapest hours that respect their constraints, and asks a
person to approve the plan. Built at "Ahead of Time", the Mistral × ClickHouse hackathon in
Paris on 5 December 2026, for the plant-room track (Track 3: "shift load").

This README is the build guide for everyone working on the repo, people and coding agents.
Read sections 1–5 before changing code, and pick a workstream in section 7.

---

## 1. The idea

**The problem.** A data centre can run a training job now, tonight or in two days: same
computation, very different electricity cost. Day-ahead prices are published only up to the
end of tomorrow (the auction results appear around 12:45 Paris time), while jobs have
deadlines several days out, dependencies between them and periods when GPUs must stay free.

**The insight.** A scheduler that only reads published prices is blind beyond tomorrow
night. Timestral can forecast the hours after the published horizon, with an uncertainty
range, so the scheduler can decide whether waiting is worth it and how risky it is.

**The product.** An operator describes the work in plain language, for example:

> We have three jobs to finish before Monday 09:00. Training takes 12 hours at 300 kW and
> can pause up to 3 times, evaluation takes 4 hours at 300 kW and must run after training,
> and the backup takes 2 hours at 50 kW. Keep the GPUs free during Sunday's customer demo
> from 14:00 to 17:00. Minimize cost and prefer cleaner energy.

A team of agents led by Mistral Large 4 turns this into constraints, forecasts prices,
compares feasible schedules, has a risk critic check them and drafts one proposal per job. A
person approves; only then is the schedule written to a sandbox job queue. The output is a
validated execution plan with its cost range, not a chat answer.

**The customer.** The energy or infrastructure manager of an AI lab, GPU cloud or computing
centre with spare capacity and power bought at, or indexed to, wholesale prices.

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
| **Published prices, then Timestral (GridFlex)** | **153.9** | **−28.9%** | **−8.7%** |
| Perfect foresight (upper bound) | 122.7 | −43.3% | −27.2% |

GridFlex beats the best simple plan (published prices only) on 61% of days and loses on
34%. Reproduce with `uv run python -m scripts.grid price-backtest`.

**What we say ourselves about the misses:**
- Beyond the published prices, Timestral's error (57.5 €/MWh) is barely better than a
  same-as-yesterday forecast (58.2). The decisions still improve because the planner needs
  the ranking of hours, not exact prices.
- The p10–p90 range covered 60% of outcomes, not the nominal 80%: it is too narrow. That is
  why a cautious option planned on p90 is always shown.
- A spring 2026 check (61 days, before Timestral's release, so possibly seen in training)
  points the same way: better than published-only on 93% of days.
- Prices are wholesale day-ahead prices, not a site's full tariff. Jobs are declared, not
  observed. Autumn 2026 is a period of crisis prices; quote €/MWh, not yearly savings.

**Out of scope today:** real GPU or scheduler integration, trading, Kubernetes,
authentication, billing, a custom frontend.

---

## 2. Event rules and how the design meets them

| Rule or judging criterion | How GridFlex meets it | Where |
| --- | --- | --- |
| Timestral does the forecasting | Every price beyond the published horizon comes from Timestral-28M; other models only as baselines | `aot/prices.py::price_path`, `aot/forecasting.py` |
| Mistral Large 4 decides | The orchestrator decides what to forecast, which options to compare and which to propose | `aot/agent.py::run_agent` |
| Everything lands in ClickHouse | Prices, grid data, every forecast (series, time, model size), proposals, decision events, sandbox queue | `aot/store.py::SCHEMA` |
| Every agent run traced in Langfuse | One trace per turn: a span per agent, a generation per model call with tokens and cost | `aot/agent.py`, `aot/tracing.py` |
| One backtest on unseen data; judges score a holdout | Daily replay after 15 Oct 2026; a live holdout forecast issued before the auction | `aot/evaluation.py::run_price_backtest`, `ideas/experiments/live_holdout.py` |
| Nothing touches the real world unsupervised | No agent can approve or execute; `approve()` requires a named person, refuses stale plans, writes once to a sandbox | `aot/approval.py` |
| Be upfront about what was built today | Section 10 | this file |
| 25 pts forecast and prescription quality | Measured backtest, live holdout, the misses stated above | section 1 |
| 25 pts multi-agent design | Orchestrator plus five helpers with clear handoffs; the critic stops and asks | section 3.3 |
| 20 pts observability and evaluation | Traces, cost per run, `cost_usd` score, human decision score, a Langfuse experiment with code-based scores | `scripts/evals.py` |
| 15 pts ClickHouse at scale | 14 zones (about 114k hourly prices), forecasts for every zone, SQL scoring view | section 3.6 |
| 15 pts decision and impact | Every option shows expected cost with its p90 next to it; a job spec an operator could run | section 3.4 |

---

## 3. Architecture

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
- Storage is UTC; prompts, UI and job specs are in Paris time.
- In replay mode, the energy analyst is disabled so its SQL cannot read the future.

### 3.3 The agents

| Agent | Implementation | Model | Called as | Does | Langfuse |
| --- | --- | --- | --- | --- | --- |
| Orchestrator | `run_agent()` loop, at most 12 steps | `MISTRAL_MODEL` (Mistral Large 4) | — | Reads the request, asks for missing facts, calls the helpers, chooses, replies in ≤ 8 lines | root span `gridflex-orchestrator`, generations `orchestrator-chat` |
| Forecast agent | `Toolbox.forecast_prices` | Timestral-28M | `forecast_prices` | Builds the price path to the deadline (default 72 h, at most 96 h) and stores the Timestral part | span `forecast-agent`, tool `timestral-forecast` |
| Scheduling agent | `Toolbox.compare_schedules` → `aot/planning.py::compare_plans` | exact optimizer, no LLM | `compare_schedules` | Feasible options for one job (section 3.4); can chain jobs with `after` | span `scheduling-agent` |
| Energy analyst | `Toolbox.ask_energy_analyst` | `MISTRAL_SUB_MODEL` (small) | `ask_energy_analyst` | Up to 4 steps of read-only SQL, answer in ≤ 4 lines | span `energy-analyst`, tool `tool:query_clickhouse` |
| Risk critic | `Toolbox.review_plan` | rules + optional small-model note | `review_plan` | Checks one option (section 3.5) and returns `ok` or `ask_human` | span `risk-critic`, generation `critic-chat` |
| Drafter | `Toolbox.draft_proposal` | none | `draft_proposal` | Saves the proposal (status `proposed`) and a Slurm-style job spec; never executes | span `drafter` |

**How the orchestrator works** (`ORCHESTRATOR_PROMPT`): it needs each job's duration, power
and deadline (it asks if missing; it assumes 100 kW if power is absent and says so). It calls
`forecast_prices` once, then handles jobs one at a time in dependency order:
`compare_schedules` → `review_plan` → `draft_proposal`. A job that must follow another passes
`after=<name>`, and the earlier job gets a deadline that leaves room for the later one. Its
default choice is Cheapest. It prefers Safest when that costs under 2% more, prefers Balanced
when that costs under 1% more or the user stresses the deadline, and chooses Run now when
nothing saves at least 2%. If the critic says `ask_human`, it asks the user and stops.

**Tool contracts** (orchestrator tools, `aot/agent.py::TOOLS`; names and arguments are frozen):

| Tool | Arguments | Returns (main keys) |
| --- | --- | --- |
| `forecast_prices` | `zone` (default `FR`), `deadline` (ISO, Paris time) | `forecast_id`, `model`, `published_until_paris`, `published_hours`, `forecast_hours`, `forecast_daily_mean_p10_p50_p90` |
| `compare_schedules` | `duration_hours` (1–72), `power_kw`, `deadline` required; `earliest_start` ("now"), `name`, `max_chunks` (1–8; 1 = no interruption), `blackouts` [{start, end}], `zone`, `after` | `options` (one row per option: `option`, `when (Paris)`, `expected €/MWh`, `p90 €/MWh`, `expected €`, `vs run now`, `expected gCO2/kWh` for France, `note`), `published_hours`, `forecast_hours`, `notes` |
| `ask_energy_analyst` | `question` | `answer`, `sql` (the queries it ran) |
| `review_plan` | `option` (exact label) | the checks of section 3.5, `verdict`, `concerns`, `question` when it asks |
| `draft_proposal` | `option`, `rationale`; `user_confirmed_risk` (bool) | `job`, `proposal_id`, `status`, `job_spec`, `critic_verdict` |

Tool errors are returned to the orchestrator as `{"error": ...}` so it can recover. The
`Toolbox` keeps state across turns of one conversation (forecast, drafted jobs, reviews), so
the app keeps one `Toolbox` per session.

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
| Balanced | `forecast_buffer` | Cheapest on p50 that finishes at least max(2, ¼ of the slack) hours before the deadline (when the slack is ≥ 4 h) |
| Safest (p90) | `forecast_p90` | Minimum cost on the p90 path, robust to price spikes |

Cheapest, Balanced and Safest always appear. If two of them pick the same hours they are
merged into one row with a note, and a match with a baseline is noted as "same hours as …".
Expected € = power (kW) × hours × mean price (€/MWh) / 1000. For France, each option also
gets the expected grid carbon intensity from a Timestral forecast of RTE data (secondary).

### 3.5 Risk critic rules (`Toolbox.review_plan`)

Checks on the option's hours:
- `share_of_hours_forecast`
- `expected_price_eur_mwh`, and `p10_p90_eur_mwh`
- `relative_spread` = (p90 − p10) / |p50|
- `hours_left_before_deadline`
- `p90_worse_than_run_now`
- `deadline_respected` and `blackouts_respected`
- `dependency_respected`, when the job has `after`

The verdict is **`ask_human`** when any of these holds:
- a hard constraint fails
- more than half the hours are forecast and the relative spread is above 0.6
- the option's p90 is worse than running now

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

Agent SQL goes through `run_readonly_sql`. It accepts a single SELECT/WITH/DESCRIBE/SHOW/EXPLAIN
statement, and the server enforces `readonly=1`, a 10 s limit and 200 rows. Without
`CLICKHOUSE_HOST`, `MemoryStore` offers the same interface in pandas, except ad-hoc SQL.

---

## 4. Codebase map

```text
aot/prices.py       Energy-Charts download (14 zones, retries on rate limits), cache, price_path
aot/grid.py         RTE éCO2mix download and hourly frame (carbon, load)
aot/forecasting.py  TimestralModel (FLEXWINDOW_MODEL, default Timestral-28M), ForecastResult,
                    seasonal_naive, metrics (mae, weighted quantile loss, interval coverage)
aot/planning.py     Job, Blackout, Plan, best_slots, compare_plans, SIGNALS (units)
aot/store.py        SCHEMA, publication_horizon, MemoryStore, ClickHouseStore, open_store
aot/agent.py        prompts, TOOLS, Toolbox (the helpers), run_agent (orchestrator),
                    plan_without_agent (no-key fallback), job_spec, token_cost
aot/approval.py     approve / reject: the only path to the sandbox queue
aot/evaluation.py   run_price_backtest (GridFlex), run_backtest (carbon, FlexWindow origin)
aot/tracing.py      Tracer: Langfuse wrapper that does nothing without keys
app/streamlit_app.py  Plan · Review queue · Live holdout · Backtest · Audit log
scripts/grid.py     CLI: data, price-backtest, forecast-all, backtest, ask
scripts/evals.py    Langfuse experiment: 8 scenarios, code-based evaluators
scripts/doctor.py   environment and credential checks
tests/              planner, leakage, approval gate, agents, read-only SQL, price path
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
7. **Quality gate before handing back:** `uv run pytest -q` (17 tests) and `uv run ruff check .`
   both pass; `uv run ruff format .` is applied (line length 100).

---

## 6. Running it

```bash
cp .env.example .env            # then fill in the keys below
uv run python -m scripts.doctor --online                     # Mistral, ClickHouse, Langfuse
uv run python -m scripts.grid data --prices --to-clickhouse  # 14 zones + RTE grid → ClickHouse
uv run python -m scripts.grid forecast-all                   # forecast every zone, store it
uv run python -m scripts.grid ask "<request>"                # one orchestrator turn in the terminal
uv run streamlit run app/streamlit_app.py                    # the app
uv run python -m scripts.grid price-backtest                 # artifacts/gridflex-backtest.{json,csv}
uv run python -m scripts.grid price-backtest --start 2026-04-01 --end 2026-05-31 --tag spring
uv run python -m scripts.evals                               # Langfuse experiment
uv run python ideas/experiments/live_holdout.py score        # score the live holdout
uv run pytest -q
```

| Variable | Meaning |
| --- | --- |
| `MISTRAL_API_KEY`, `MISTRAL_MODEL` | Mistral credentials; orchestrator model, default `mistral-large-4-0` |
| `MISTRAL_SUB_MODEL` | Model for the energy analyst and critic notes, default `mistral-small-latest`; check the IDs `doctor --online` lists |
| `MISTRAL_PRICES` | Optional JSON, USD per million tokens by model prefix, e.g. `{"mistral-large": [2, 6]}`; the defaults are assumptions |
| `CLICKHOUSE_HOST` (hostname only), `CLICKHOUSE_PASSWORD`, `CLICKHOUSE_PORT` (8443), `CLICKHOUSE_USER`, `CLICKHOUSE_DATABASE`, `CLICKHOUSE_SECURE` | ClickHouse Cloud; without a host the in-memory store is used |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Langfuse project; without keys tracing is off |
| `FLEXWINDOW_MODEL` | Timestral checkpoint used by GridFlex, default `mistralai/Timestral-28M` (cached locally) |

Without keys everything still runs offline: in-memory store, no tracing, and the app falls
back to a form that uses the same forecast, scheduler, critic and approval gate.

---

## 7. Work plan for parallel builders

Status: the core runs offline and is tested. The live services have not been connected yet.
Each workstream owns its files; touch another workstream's files only to fix a bug, and say so.

| # | Workstream | Owns | Steps | Done when |
| --- | --- | --- | --- | --- |
| W1 | Connect and load | `aot/store.py`, `scripts/grid.py` (data, forecast-all) | Fill `.env`; `doctor --online`; `data --prices --to-clickhouse`; `forecast-all`; fix any SQL error (this SQL has never run on a real server) | `SELECT zone, count() FROM prices_hourly FINAL GROUP BY zone` shows 14 zones of about 8,100 rows; `forecasts` holds 14 new series; `SELECT * FROM forecast_accuracy` runs |
| W2 | Live agents | `aot/agent.py` (prompts, tools) | Confirm `MISTRAL_MODEL` and `MISTRAL_SUB_MODEL` exist; run `scripts.grid ask` with the request in section 1; tune the prompt, not the contracts | Three proposals: training, evaluation starting after training, backup. Demo slot free, critic verdicts present, reply ≤ 8 lines with tool numbers. The trace in Langfuse shows the agent spans, tokens and cost |
| W3 | Evaluation | `scripts/evals.py` | Run it; fix evaluator bugs; add scenarios if a failure mode appears | A `gridflex-agent` experiment on dataset `gridflex-scenarios` with scores for all 8 items; mean scores copied into section 9 |
| W4 | App | `app/streamlit_app.py` | Run the demo request in the chat; check every panel; keep the plain look | The chat request ends in approval cards showing their checks; chart, options, Langfuse link and cost per run show; Live holdout tab shows scores after the 13:00 refresh |
| W5 | Evidence | `aot/evaluation.py`, `ideas/experiments/` | After 13:00: `data --prices`, then `live_holdout.py score`; re-run `price-backtest`; optionally another zone (`--zone DE-LU --tag de`) | Holdout scores for 8 countries recorded in section 9; section 1 numbers match the latest artifacts |
| W6 | Demo and submission | `README.md`, video | Follow section 8; record the video by 15:30 | Repo, video and Langfuse project link submitted before **16:00** |
| W7 | Optional: Timestral from SQL | new code behind a flag | Only if mentors provide the starter kit's SQL function: call it from the forecast agent and store results with their own `model` tag | Same tables, same tests pass |

---

## 8. Demo (five-minute slot) and submission

1. **Problem (20 s).** Same compute, different hour, very different price; published prices
   stop at tomorrow night.
2. **Live request (60 s).** Paste the request from section 1. Show the agent-team line: the
   orchestrator → forecast agent → scheduling agent → risk critic → drafter, for each job.
3. **The numbers' origin (40 s).** The forecast id stored in ClickHouse; the published hours
   versus Timestral hours on the chart; one SQL query (`forecast_accuracy` or `prices_hourly`).
4. **The decision with its range (40 s).** For example, "Cheapest €729, p90 €887, versus
   €1,022 if run now", and the critic's verdict and checks.
5. **Approve (20 s).** The audit log goes proposed → approved → executed; the sandbox queue.
6. **Trust (40 s).** The Langfuse trace for that run: spans, latency, cost. The evaluation
   experiment's scores.
7. **Evidence (40 s).** Backtest: −8.7% versus published prices only, on 41 unseen days. The
   live holdout: forecast at 11:01, before the auction, scored against its results.
8. **Close (20 s).** The misses we measured, and "same compute, smarter timing".

**Submission checklist (16:00 hard stop):** the repo with this README; a short demo video; the
Langfuse project link. Do not commit `.env`, `data/`, `artifacts/` or the organizers' slides PDF
(all gitignored).

---

## 9. Results log

| Item | Result | Source |
| --- | --- | --- |
| Price backtest, France, 16 Oct – 30 Nov | −8.7% vs published only, −28.9% vs run now, better on 61% of days | `artifacts/gridflex-backtest.json` |
| Forecast beyond published prices | MAE 57.5 vs 58.2 (same-as-yesterday); p10–p90 coverage 60% | same |
| Spring robustness check | Timestral plan −20.3 €/MWh vs +9.1 for published only; better on 93% of days | `artifacts/gridflex-backtest-spring.json` |
| Carbon backtest (FlexWindow origin) | −23.8% carbon intensity vs run now, 47 days | `artifacts/flexwindow-backtest.json` |
| Live holdout, 8 countries | *to fill after 13:00* | `artifacts/holdout/` |
| Langfuse evaluation | *to fill* | Langfuse project |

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
  Balanced and Safest options
- the multi-agent design: orchestrator, forecast agent, scheduling agent, energy analyst, risk
  critic and drafter, each traced, with cost per run
- several jobs with an order between them, and blocked periods
- the price backtest in the product, and the spring robustness check
- ClickHouse: `prices_hourly`, a `series` column on forecasts, the `forecast_accuracy` view,
  and `forecast-all`
- the Langfuse evaluation experiment, and the rebuilt app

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
