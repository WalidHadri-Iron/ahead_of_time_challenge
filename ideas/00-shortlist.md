# Shortlist: every idea in one place

Updated 4 December 2026, the day before the event. This page merges our candidate list,
our idea bank, the worldwide trends and the
[separate research](evidence/external-research-2026-12-04.md), with each idea listed once. Details and sources are in
the linked files.

**Sources:** "Ours" = [candidate list](11-candidate-list.md) and
[idea bank](12-idea-bank.md); "Research" = the separate research; "Both" = both found it
independently.

**Real data:** ✓ a live public feed with data after Timestral's 15 October release,
which we checked ourselves · ~ only secondary confirmation, or only a stand-in ·
✗ none.

## The official tracks against our ideas (added 5 December)

The organizers announced five tracks plus an open one, the rules and a 100-point rubric
([full brief](14-event-brief.md)). How they line up with our ideas:

| Official track | Our closest ideas | What changes for us | Likely crowd (our guess) | What we have built |
| --- | --- | --- | --- | --- |
| 1. Inventory desk (Walmart M5) | StockDesk, EventCapacity | We rejected it for old data; the judges now score their own holdout, so that objection weakens | **Highest**: it is the example on almost every slide | Nothing for it |
| 2. On-call agent (store telemetry with a real failure) | CapacityGuard, InferenceAhead, SLO alert, anomaly triage | The telemetry CapacityGuard lacked is provided; the judges may inject a live incident | High: ClickHouse's core business and a natural multi-agent story | Nothing for it |
| 3. Plant room (Texas grid, solar, wind, weather) | **GridFlex**, FlexWindow, Peak guardian, PlantFlex, Renewable broker | "Shift load" is exactly GridFlex; their data is Texan, ours French | Medium | **Most of it**: forecast, planner, backtest, approval gate, agent, UI |
| 4. Breakout detector (ClickPy, 3.7 trillion rows, live) | Dev demand, AttentionRadar | Best for the "ClickHouse at scale" points and live data; hard to score a prescription as right or wrong | Medium | Nothing for it |
| 5. Agents watching agents (your own Langfuse traces) | TokenPilot | The missing data problem goes away, but there are only hours of history today | Medium to high | Our traces, once keys work |
| Open (bike-share, taxi and exchange-rate data provided) | ParisFlow, LeaveNow, bike repositioning, crew staffing | Data ready to go for mobility ideas | Low to medium, spread out | Little |

**Recommendation: build GridFlex in the plant-room spirit (Track 3), or as an open-track
project if the mentors say Track 3 must use the Texas data.** Four reasons:
1. It is the only idea with a **measured, leak-free decision backtest**: the 25 points
   for forecast and prescription quality.
2. The kit is built, so our five hours go to the points we don't have yet: multi-agent
   design (25), a scored evaluation and cost per run (20), and ClickHouse at scale (15).
3. It avoids the likely crowds in Tracks 1, 2 and 5.
4. It allows **a live holdout during the event.** We forecast tomorrow's prices before
   today's noon auction, the results come out around 12:45, and we score our forecast
   in front of the judges.

**What to build today, by rubric points:**

| Points at stake | Gap | Build |
| --- | --- | --- |
| 25 multi-agent | One agent today | A Mistral Large 4 orchestrator handing work to a data agent (SQL), a forecast agent (Timestral, picks series and horizon), a critic (checks the range, stops and asks when risky) and a drafter (proposal awaiting approval). Sub-agents can run on a smaller Mistral model |
| 20 observability | No scored evaluation, no cost | One Langfuse dataset with code-based scores; cost per run on every trace |
| 15 ClickHouse at scale | One or two series | Load 10+ European price zones and the RTE series. Compute baselines and backtest scores in SQL. Store every forecast with its series, time and model size |
| 25 forecast quality | Mostly done | Re-run the backtest on 1–4 December (untouched days); add the live auction holdout |
| Rules | Disclosure | A README section listing what existed before today and what we built today |

**If the team prefers an official track:** Track 2 is the best alternative. It has
provided data, a strong multi-agent story and live incident demos, but we would start
from zero.

## Top pick

| Idea | What it does | Source | Real data | How value is measured | Main weakness |
| --- | --- | --- | --- | --- | --- |
| **GridFlex** (research calls it FutureOps) | An agent schedules flexible computing jobs (AI training, batch work) into the hours where electricity is cheapest and cleanest. It respects deadlines and the site's power limit, and a person approves | **Both, ranked #1 by both** | ✓ French prices and carbon, already loaded | Euros and gCO₂ on prices that actually cleared. **Measured:** a 12-hour job costs €154/MWh with Timestral, against €169 using published prices only, €195 for the 01:00 habit and €216 for running immediately | Jobs are declared, not observed; an autumn of crisis prices is not a normal year |

Add these to the top pick (both research passes suggest them):

| Addition | Why |
| --- | --- |
| A backtest policy "Timestral + agent" next to "Timestral + planner" | Shows honestly what the agent adds. It will likely tie on numbers; its value is reading messy requests correctly |
| Deadline and constraint violations shown next to cost | A cheaper plan that misses a deadline is not a win |
| Langfuse evaluation set of about 10 scenario requests | Measures whether the agent extracts the right constraints, asks when information is missing, and never claims to have acted |
| Context-aware forecasting | The agent adds known future events (holidays, cold spells, weather forecasts as published) to the forecast |
| Tiered approval | Small, reversible actions run alone; large ones wait for a person |
| Several jobs sharing the power limit, with dependencies (job B after job A) | A realistic job queue |
| Grid-stress alert | Cut load before France's evening peak |
| Judge changes a constraint live in plain language | The demo moment that shows the agent is not just "pick the cheapest hour" |

## Backups

| Idea | What it does | Source | Real data | How value is measured | Main weakness |
| --- | --- | --- | --- | --- | --- |
| **FlexWindow** (carbon only) | The top pick without prices: schedule jobs in the lowest-carbon hours | Ours, already built | ✓ | gCO₂: −23.8% versus running immediately | Carbon alone is worth little money in France; many teams may do it |
| **ParisFlow** | A dispatcher's agent picks delivery windows on Paris streets with the least traffic, within customers' opening hours | Research #3 | ✓ Paris traffic counters, hourly to 3 Dec | Traffic congestion during the chosen windows, versus earliest delivery | Congestion is a stand-in for travel time; delivery constraints are declared |
| **BatteryDesk** | An agent bids a battery's charge and discharge into tomorrow's power auction, before the prices are known | Ours | ✓ | Euros on cleared prices | Can read as a trading bot; needs a new planner (2–3 h) |

## Considered, weaker for Saturday

| Idea | What it does | Source | Why it ranks lower |
| --- | --- | --- | --- |
| LeaveNow | When a commuter should leave to catch the subway (New York) | Research #2 | Timetables and live arrival times already answer this; the approved action (a reminder) is small |
| AccessAhead | Routes avoiding broken lift stations for wheelchair users (New York) | Research #5 | Strong human story, but too few outages to measure |
| InferenceAhead | How many GPUs to prepare for serving an AI model | Ours | Savings rest on a simulator we would write; no real post-release AI traffic data |
| PlantFlex | Water pumping and cold storage scheduled on electricity prices | Ours | Same engine as the top pick, but storage-tank behaviour is assumed |
| Renewable broker | Run industrial processes when wind and solar output is high | Research | Only a stand-in measure; doesn't prove the energy would have been wasted |
| Crew staffing | Staff per shift for incoming requests | Ours | Real data (New York 311 ✓), but the cost of too many or too few staff is assumed |
| RiverWatch / river-flow alert | Early warning before rivers cross a threshold | Both | Real data (✓ French and US gauges), but too few floods in six weeks to test |
| AttentionRadar | Pick which Wikipedia pages to update before interest peaks | Research | Real data (✓), but page views only stand in for value |
| WorksWindow / roadworks | Close a lane in the hours with least traffic | Both | Real data (✓), but measures exposure, not real delay |
| Peak-demand guardian | Defer a site's usage at grid peaks | Research | Becomes the grid-stress alert in the top pick |
| TokenPilot | Forecast AI spend and propose caps or cheaper models | Ours | No real spend history to backtest on |
| ForecastDesk | Ask any database table what comes next | Ours | Where the starter kit points every team; no decision of its own |
| Subway inspection, bus triage | Which track sections or routes need attention first | Research | Stand-in measures; large data |
| Bike repositioning | Move bikes between stations before demand peaks | Both | Needs an inventory simulator; no Paris archive |
| Airport disruption staffing | Where to send passenger-assistance staff | Research | Data unverified; no count of total flights |
| WindWindow | Plan outdoor work around wind | Research | A weather service's forecast would beat Timestral |
| Space weather | Reschedule GPS-sensitive survey work | Research | Niche; needs specialist inputs |
| GitHub maintainers, npm demand | Staff repositories or pre-cache packages | Research | Stand-in measures; data unverified |
| StockDesk, EventCapacity | Inventory, bike demand | Ours | Old datasets (2009–2016); fallback only if organizer data is required |
| Dropped | StationReady, FreshBatch, MaintenanceWindow, CapacityGuard | Ours | No suitable data; CapacityGuard replaced by InferenceAhead |

## Decision

**Recommended: GridFlex**, with the additions above and the rubric-driven build list at
the top of this page. Backup: ParisFlow, if the team prefers a Paris project outside
energy; Track 2 if it prefers an official track. Code written before the event is
allowed, as long as we say what we built during it.
