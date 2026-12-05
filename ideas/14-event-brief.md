# Official brief: tracks, rules and judging (5 December 2026)

Taken from the organizers' kickoff slides (the PDF in the repo root, kept out of git
because it holds the venue Wi-Fi passwords and pages marked confidential). The resource
pack PDF with the track data links is in the Mistral Discord.

## Schedule (Albert School, 18 rue de Paradis)

| Time | What |
| --- | --- |
| 10:30 | Kick-off and briefing |
| 10:45 | Team formation, **4 to 5 people per team** |
| **12:30** | **Register team name and members** (lunch) to get a team number |
| **16:00** | **Hard stop: submit** the repo, a short demo video and the Langfuse project link |
| 17:00 | Round one: five-minute demos in numbered judging rooms |
| 19:30 | Finalists announced; final round at 20:00 |
| 20:30 | Awards (top three) |

That leaves about **five hours of building** (10:45–16:00), not the seven we planned for.

## The stack and the expected architecture

- **Timestral** does every forecast and anomaly score, on CPU, "called from SQL".
- **Mistral Large 4** orchestrates (1M-token context): it decides what to forecast and
  what to do. Smaller Mistral models are fine for sub-agents. Other forecasting models
  are allowed only as a baseline to beat.
- **ClickHouse** holds the raw data, every forecast (when it was made, which model size)
  and every agent output. "Forecasting runs inside SQL."
- **Langfuse** traces every prompt, tool call and query, and scores evaluations.
- Optional: LibreChat, already connected to ClickHouse and Langfuse.

Suggested design: Mistral Large 4 orchestrator → **data agent** (history with SQL) →
**forecast agent** (Timestral from SQL) → **critic** (checks the range before anyone
acts) → **drafter** (drafts the action; a human approves).

## Ground rules

1. Timestral does the forecasting; Mistral Large 4 decides what to forecast and what to
   do with the answer.
2. Everything lands in ClickHouse: raw data, every forecast with its time and model
   size, every agent output.
3. Everything shows up in Langfuse: if an agent ran, there is a trace.
4. Show one backtest: forecast a window the model never saw and say how far off it was.
   **The judges also score a holdout.**
5. Nothing touches the real world unsupervised: tickets, orders and messages go to a
   sandbox or wait for human approval.
6. **"Bring whatever code you like, and be upfront about what you built during the
   event."** Code written before the event is allowed, so our kit is fine if we
   disclose it.

Every demo is checked for two things: the forecasts come from Timestral, and every agent
run shows up in Langfuse.

## Judging: 100 points ("evidence beats polish")

| Points | Criterion | What earns it |
| ---: | --- | --- |
| 25 | Forecast and prescription quality | A held-out backtest, calls an expert would approve, honesty about the misses |
| 25 | Multi-agent design | Clear roles and handoffs; agents that stop and ask before anything risky |
| 20 | Observability and evaluation | Every run traced, **at least one scored evaluation**, and the **cost per run** |
| 15 | Using ClickHouse at scale | SQL doing the heavy lifting, **plenty of series**, forecasts stored for later |
| 15 | Decision and impact | An action a real operator would take, with the uncertainty right next to it |

"A plain UI with a measured backtest beats a slick demo with no numbers."

## The demo they want (three minutes in the slides; five-minute slots in round one)

1. A question, or a live trigger such as an incident the judges inject.
2. The orchestrator's plan, and which agent takes each step.
3. The SQL and the forecast call that produced the numbers.
4. The decision with its range: "order 420 units to cover the q90, or 310 at the median".
5. The Langfuse trace for that exact run, with its latency and cost.

## The tracks

| Track | Problem | Forecast | Prescribe | Data provided |
| --- | --- | --- | --- | --- |
| 1. The inventory desk | 10 stores, 3,049 products, weekly restock | Daily demand per product and store, four weeks out | What to reorder, how much, at what service level | Five years of Walmart sales (M5) |
| 2. The on-call agent | "3 a.m. page? Hand over a fix, not a bare alert" | Request rate, latency and errors per service, around deploys | Roll back, scale up or leave it, and who needs to know | Demo store telemetry with a real checkout failure |
| 3. The plant room | Plan the week around weather and schedules | Related sensors or grid zones, using weather and schedules | Schedule maintenance, shift load or add capacity | Texas grid load, solar and wind output, and weather |
| 4. The breakout detector | Which packages are about to break out? | Daily downloads for thousands of packages | Integrate, write docs, sponsor, or ignore the spike | ClickPy: 3.7 trillion rows, live public endpoint |
| 5. Agents watching agents | Your own agents are a time series too | Tokens, cost and latency per agent and per tool | Switch models, cap a budget, cache more or roll back a prompt | Your own Langfuse traces from the event |
| Open | Bring your own idea (mobility, finance ops, hospital capacity, farming) | Whatever the problem needs, with Timestral | An action a real operator would take | Bike-share, taxi and exchange-rate data, ready to go |

## Prizes and credits

- Top three teams: $1,000 in ClickHouse Cloud credits each. Winners also get Fulham vs
  Tottenham tickets and a Fulham kit.
- $400 in ClickHouse Cloud credits per hacker for new accounts:
  [clickhou.se/mistral-hack-2026](https://clickhou.se/mistral-hack-2026).
- Mistral API credits and the resource pack: Mistral Discord, `#hackathon-access`.
- ClickPy live endpoint (user `demo`, no password): sql-clickhouse.clickhouse.com.
