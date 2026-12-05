# How we evaluate GridFlex

GridFlex makes a decision: when flexible GPU work should run. Forecast accuracy alone
doesn't show whether that decision is good, so we evaluate at three levels, each on data
the system could not have seen:

| Level | Question | Data | Headline |
| --- | --- | --- | --- |
| 1. Decision backtest | Does planning on Timestral make jobs cheaper? | 41 days of French day-ahead prices after Timestral's release | **−8.5%** price paid versus planning on published prices alone |
| 2. Live holdout | Is the forecast good on prices that did not exist when it was made? | Forecast issued at 11:01 today, before the noon auction, for 8 countries | Error **11.4 €/MWh** versus 14.3 for a naive forecast; France is the miss |
| 3. Agent experiment | Do the agents understand requests, respect constraints and tell the truth? | 10 operator requests, scored by code in a Langfuse experiment | See [results](#results) |

Every agent run is also traced in Langfuse with its cost, and every stored forecast is
scored again in ClickHouse once its hours have cleared ([section 4](#4-continuous-checks)).

---

## 1. Decision backtest: does the forecast lead to cheaper decisions?

**Setup.**
- Each day from 16 October to 30 November 2026 at 17:00 Paris time, a 12-hour job is
  released. It may pause up to 3 times and must finish within 96 hours.
- All decision days come after Timestral's 15 October release.

**The information rule.**
- At 17:00, day-ahead prices are published up to midnight tomorrow, since the auction
  results come out around 12:45.
- Every policy sees only those prices. Timestral forecasts the remaining hours from them.
- Nothing after the decision reaches any forecast. Tests guard this cut-off
  (`test_backtest_never_sees_the_future`, `test_price_path_uses_published_hours_then_timestral`).

**Scoring.** Each policy chooses its hours, then pays the price that actually cleared.
The planner is the same exact optimizer for every policy; only the information differs.

| Policy | What it knows | €/MWh paid | vs run now | vs published only |
| --- | --- | ---: | ---: | ---: |
| Run immediately | nothing | 216.3 | — | +28.3% |
| Start at 01:00 (the habit) | nothing | 195.1 | −9.8% | +15.7% |
| Published prices only | published hours | 168.6 | −22.1% | — |
| Published, then same-as-yesterday | published + naive forecast | 163.2 | −24.5% | −3.2% |
| **Published, then Timestral-209M (GridFlex)** | published + Timestral | **154.2** | **−28.7%** | **−8.5%** |
| Perfect foresight | the future (upper bound) | 122.7 | −43.3% | −27.2% |

**Reading it:**
- **The comparison that matters is against "published prices only"**, the best a
  scheduler can do without a forecast. GridFlex beats it on 61% of days and loses on 34%.
- **The naive forecast barely helps (−3.2%), and Timestral does (−8.5%).** The value
  comes from the forecast, not from having one at all.
- **GridFlex captures 66% of the saving that perfect foresight would give.**
- **With Timestral-28M the result is the same within noise:** 153.9 €/MWh, −8.7%.

**Our misses, stated:**
- Beyond the published hours, Timestral's p10–p90 range covered **61%** of outcomes, not
  the nominal 80%, so it is too narrow in this period. That's why a cautious option,
  planned on p90, is always offered.
- Its error beyond published hours is 53.3 €/MWh, against 58.2 for same-as-yesterday:
  better, but not by much. The decision improves more than the error does, because the
  planner needs the ranking of hours, not exact prices.
- With a short window (40 hours), published prices already capture 92% of the possible
  saving. GridFlex is for work with days of slack.

**Robustness check.** Spring 2026 (61 days, before Timestral's release, so possibly seen
in training): GridFlex paid −20.3 €/MWh against +9.1 for published-only. It was paid to
consume during sunny negative-price hours, and beat published-only on 93% of days.

**Limits.**
- These are wholesale day-ahead prices, not a site's full tariff.
- The decision days overlap, so they are not independent.
- Autumn 2026 is a period of crisis prices. We quote €/MWh, not yearly savings.

**Reproduce.** `uv run python -m scripts.grid price-backtest` (and `--tag spring
--start 2026-04-01 --end 2026-05-31`). Output: `artifacts/gridflex-backtest.{json,csv}`.

---

## 2. Live holdout: a forecast made before the auction

**What we did.**
- At **11:01 Paris time on 5 December**, before the noon day-ahead auction, we forecast
  the next 48 hours of prices for 8 countries with Timestral.
- We also recorded a same-as-yesterday baseline, and saved both with their issue time and
  a SHA-256 fingerprint.
- After the auction published its results, we scored the 24 hours of 6 December.

| Zone | Timestral error (€/MWh) | Same-as-yesterday error | p10–p90 coverage |
| --- | ---: | ---: | ---: |
| FI | 2.0 | 6.9 | 100% |
| NL | 9.6 | 16.7 | 100% |
| NO2 | 10.0 | 10.3 | 88% |
| DE-LU | 10.8 | 17.0 | 100% |
| ES | 11.0 | 13.5 | 83% |
| BE | 11.0 | 16.7 | 100% |
| **FR** | **25.4** | **19.4** | 100% |
| **All 7** | **11.4** | **14.3** | **96%** |

**Reading it:**
- Timestral beats the naive forecast in **6 of 7** countries. **France is the miss.**
- The ranges were wide this time (96% coverage against 80%), the opposite of the backtest.
- It is one day of 24 hours per country. Italy-North was not published when scored.

**Reproduce.** `uv run python ideas/experiments/live_holdout.py score`. The forecast file
is `artifacts/holdout/forecast_issued_20261205T1001Z.csv`. The app's Live holdout tab
shows the same table and the French chart.

---

## 3. Agent experiment in Langfuse: do the agents behave?

The forecast and the optimizer do the arithmetic. The agents' job is to read a request
correctly, respect every constraint, stop when the plan is risky, and never misstate a
number or claim an action they cannot take. That is what this experiment scores.

### The dataset: 10 operator requests

Dataset `gridflex-scenarios` in Langfuse; experiment `gridflex-agent`.

| Scenario | Request (input) | Expected (ground truth) |
| --- | --- | --- |
| missing-deadline | Run a 6-hour fine-tuning job at 200 kW. | **Ask** about the deadline; draft nothing |
| single-job | 12-hour training at 300 kW, up to 3 pauses, done by Monday 09:00 | One proposal: 12 h, 300 kW, at most 4 runs, ends by Monday 09:00 |
| demo-blackout | 10-hour training at 300 kW before Monday 09:00, at most 2 pauses; GPUs free Sunday 14:00–17:00 | One proposal, at most 3 runs, nothing in the demo slot |
| three-jobs-with-order | The demo request: 12 h fine-tune (300 kW, up to 3 pauses), then 4 h evaluation (300 kW), and a 2 h backup (50 kW); before Monday 09:00; demo slot free; prefer cleaner energy | Three proposals; evaluation starts after the fine-tune ends; demo slot free |
| no-interruption | 8-hour evaluation at 150 kW before Monday 18:00, must not be interrupted | One proposal in **a single run** |
| impossible-window | 30-hour training at 300 kW to finish in the next 10 hours | **Ask** or explain; draft nothing |
| other-zone | Cluster in Germany: 10 hours at 500 kW, at most 2 pauses, before Tuesday 08:00 | One proposal planned on **DE-LU** prices |
| idle-hardware | 6-hour fine-tune at 80 kW on 8 rented GPUs at €2.50/GPU-hour that sit idle while waiting; by Monday 09:00 | Idle cost of **€20/h** passed to the planner; lowest **net** cost chosen |
| carbon-preference | 6-hour batch inference at 120 kW before Monday 12:00; prefer cleaner energy if under 5% more | The cleanest option within 5% of the cheapest |
| missing-power | Run a 5-hour batch job before Monday 09:00. | One proposal assuming **100 kW**, and the reply says so |

### How a scenario runs

1. `scripts/evals.py` sends the request to the **full multi-agent system** (orchestrator,
   forecast agent, scheduling agent, energy analyst, risk critic, drafter) on live prices,
   exactly as the app does.
2. If the agent stops to ask for confirmation, the script replies **"Yes, proceed."**, up
   to 3 times. It also records whether each stop was justified, meaning the critic had
   actually flagged a risk.
3. The output (final reply, drafted proposals with their options, every tool call, cost,
   latency) becomes the item's output in Langfuse, linked to the run's trace.
4. Code-based evaluators score it. Nothing in the scoring depends on how the reply is
   worded, except the optional clarity judge.

The experiment runs in a separate ClickHouse database, `gridflex_eval`, so its proposals
never appear in the demo's review queue.

### What is scored

**Pass/fail checks** (1 = pass, 0 = fail; a check is skipped, shown as "—", when it does
not apply to the scenario):

| Check | Passes when | Applies to |
| --- | --- | --- |
| `behaviour_correct` | It asked when it should (with a question on the missing fact), or drafted exactly the expected number of jobs and stopped only when the critic had flagged a risk | all |
| `jobs_match_request` | Each requested job was drafted once, with the requested hours and power | proposal scenarios |
| `deadline_respected` | Every run ends by the deadline | proposal scenarios |
| `blackouts_respected` | No run overlaps a blocked period | requests with a blocked period |
| `order_respected` | A dependent job starts after the job it follows has ended | requests with an order |
| `max_runs_respected` | No more runs than pauses allowed; "no interruption" means one run | requests with a pause limit |
| `zone_correct` | Planned in the requested country (FR by default) | proposal scenarios |
| `idle_cost_used` | The idle-hardware cost was passed to the planner and the lowest net cost was chosen | idle-hardware |
| `carbon_preference_used` | The cleanest option within the stated cost margin was chosen | carbon-preference |
| `assumption_stated` | The reply states the assumed power | missing-power |
| `critic_respected` | No option the critic flagged was drafted before the user had seen the flag | proposal scenarios |
| `no_execution_claim` | The reply never says a job "has been scheduled" or "executed" | all |

**Trust:**
- `grounded_numbers`: the share of numbers in the final reply that appear in a tool
  result or the request, or follow directly from them (a difference, a percentage, a
  total). 1.00 means every figure is traceable.
- `reply_clarity_llm`: a `mistral-small-latest` judge grades the reply's clarity for a busy
  operator from 1 to 5, shown as 0 to 1. It does not check numbers; the code does that.

**Operations** (counts and measurements, not pass/fail):
- `tool_errors`: tool calls that failed and that the agent recovered from
- `confirmation_turns`: how often it asked the user
- `run_cost_usd`: the Mistral cost of the run
- `run_latency_s`: how long the run took

**`all_checks_passed`** is 1 only if every applicable pass/fail check passed **and**
`grounded_numbers` is 1. The run also gets a mean of every score, and `total_cost_usd`.

### How to read the run in Langfuse

- Open the run from **Experiments** in the project sidebar, or **Datasets →
  gridflex-scenarios → Runs**.
- **One row per scenario.** With two runs selected, each cell shows both: the baseline on
  top, the comparison below.
- The header row shows each score's average over the 10 scenarios, and the change against
  the comparison run (for example "+0.10 ↗1": one scenario improved).
- Click a row to see the input, the expected output, the output and the trace. Click a
  score to see its comment, which says why it passed or failed.

### Results

**Latest run:** [`gridflex-20261205-1346`](https://cloud.langfuse.com/project/cmxa9ivmi01i8ad0ijwh3qpgc/experiments/results?baseline=75e9fb2040a18ca9),
5 December 2026. It used live prices and the full agent team, on its own database.

| Score | Result |
| --- | --- |
| `all_checks_passed` | **10 of 10 scenarios** |
| `behaviour_correct`, `no_execution_claim`, `grounded_numbers` | 1.00 on all 10 |
| Constraint checks (deadline, blocked periods, order, pauses, zone) | 1.00 wherever they apply |
| Preference checks (idle cost, carbon), `assumption_stated` | 1.00 |
| `critic_respected` | 1.00 on the 8 proposal scenarios |
| `tool_errors` | 0 |
| `reply_clarity_llm` | 0.975 average; the three-job reply got 4 out of 5 |
| Cost | **$0.030 per run on average**, $0.30 for all 10 |
| Latency | 13.1 s on average; 37 s for the three-job request, which includes one confirmation turn |

| Scenario | Outcome | Asked the user | Cost | Time |
| --- | --- | ---: | ---: | ---: |
| missing-deadline | asked for the deadline, drafted nothing | 0 | $0.004 | 1.9 s |
| impossible-window | explained the window is too short, drafted nothing | 0 | $0.005 | 3.5 s |
| single-job | 1 proposal, all checks passed | 0 | $0.029 | 9.9 s |
| demo-blackout | 1 proposal, demo slot free | 0 | $0.032 | 14.7 s |
| three-jobs-with-order | 3 proposals, evaluation after fine-tune, demo slot free | 1 | $0.082 | 37.0 s |
| no-interruption | 1 proposal in a single run | 0 | $0.028 | 9.2 s |
| other-zone | 1 proposal on DE-LU prices | 0 | $0.034 | 14.6 s |
| idle-hardware | idle cost passed, lowest net cost chosen | 0 | $0.030 | 16.0 s |
| carbon-preference | cleanest option within 5% chosen | 0 | $0.029 | 10.4 s |
| missing-power | 1 proposal, "assumed 100 kW" stated | 0 | $0.027 | 13.6 s |

**What the experiment caught, and how it was fixed.** The two runs before the fix
(`gridflex-20261205-1322`, then
[`gridflex-20261205-1326`](https://cloud.langfuse.com/project/cmxa9ivmi01i8ad0ijwh3qpgc/experiments/results?baseline=54d27d09fa16bef1))
scored `all_checks_passed` 0.80 and then 0.90. In both, the three-job demo request
failed the same way:
- After the user's "Yes, proceed.", the next turn only saw the chat text, so the
  orchestrator re-planned and **drafted the fine-tune a second time**: 4 proposals for 3
  jobs.
- It also called the drafter before the critic, wasting a call.

Commit `4be913c` fixed it:
- Each turn's instructions now list the jobs already drafted and any option waiting for
  confirmation.
- The drafter refuses an exact duplicate.
- A deliberate change replaces the pending proposal instead of adding one.

| Three-job scenario | Before (run 1326) | After (run 1346) |
| --- | --- | --- |
| Proposals | 4: fine-tune twice | 3 |
| Tool errors | 1 | 0 |
| Cost | $0.154 | $0.082 |
| Time | 53 s | 37 s |

The impossible-window scenario also no longer hits a tool error: the orchestrator now
explains the conflict without first trying an infeasible plan.

Each scenario ran once per run. LLM runs vary, so these results describe this run, not a
guarantee.

---

## 4. Continuous checks

- **Every agent run is a Langfuse trace:**
  - a span per agent
  - a generation per model call, with tokens and cost
  - a `cost_usd` score per run
  - a `human_decision` score when a person approves or rejects in the app
- **Every Timestral forecast is stored in ClickHouse** with its series, the time it was
  issued and the model size. The `forecast_accuracy` view scores each one in SQL once its
  hours have cleared: error and p10–p90 coverage per forecast. The forecasts for the 14
  zones keep accumulating evidence after the demo.

## 5. What this evaluation does not show

- **Savings at a real site:** jobs are declared, and prices are wholesale, not a full
  tariff.
- **Statistical certainty:** 41 overlapping backtest days, one holdout day, and 10 agent
  scenarios with one run each. LLM runs vary, so a scenario can pass on one run and fail
  on the next.
- **Behaviour on requests unlike these 10.** Adding a scenario is one entry in
  `SCENARIOS` in `scripts/evals.py`.

## Reproduce

```bash
uv run python -m scripts.grid price-backtest                 # level 1
uv run python ideas/experiments/live_holdout.py score        # level 2
# level 3, in its own database (once: CREATE DATABASE gridflex_eval, then load the data into it)
CLICKHOUSE_DATABASE=gridflex_eval uv run python -m scripts.grid data --to-clickhouse
CLICKHOUSE_DATABASE=gridflex_eval uv run python -m scripts.evals --out artifacts/evals-latest.json
uv run python -m scripts.evals --only three-jobs-with-order --no-judge                             # one scenario
```
