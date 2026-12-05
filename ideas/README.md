# Research and project ideas for Ahead of Time

Research snapshot: **1 December 2026**, for the Paris event on **5 December**.
This is our working collection of evidence, candidate projects and experiments.
The rankings below are our assessment, not an organizer judging rubric.

**Recommended direction:** build a decision system that forecasts, compares
feasible actions under uncertainty, and presents an evidence-backed proposal for
human approval. Make its value measurable against a strong simple policy.

## Start with these files

**All ideas on one page: [shortlist](00-shortlist.md).**

| File | What it helps us decide |
| --- | --- |
| [Frontier systems](01-frontier-systems.md) | What existing research and deployed systems actually demonstrate |
| [Methods to borrow](02-methods.md) | Which forecasting, planning and agent techniques are worth implementing |
| [Project shortlist](03-project-shortlist.md) | Which user problem gives us the best combination of evidence, impact and feasibility |
| [Architecture](04-architecture.md) | How Timestral, Mistral, ClickHouse, Langfuse and an agent framework connect |
| [Evaluation protocol](05-evaluation.md) | How to establish forecast quality, decision value and agent reliability |
| [Dataset options](06-data.md) | Which data is accessible and what it can legitimately support |
| [Build and demo plan](07-build-and-demo.md) | What to prepare, build, cut and demonstrate |
| [Annotated sources](08-sources.md) | Primary papers, official documentation and producer datasets |
| [Decision intelligence and FutureTwin](09-decision-intelligence-and-futuretwin.md) | WhatIf-Bench, commercial precedents and a worked comparison of three actions |
| [Game plan for Saturday](10-game-plan.md) | The selected project, pitch, demo script, schedule, judge questions and fallbacks |
| [Candidate list, 4 December](11-candidate-list.md) | The reopened choice: trends, what labs need, nine candidates scored, and a price check |
| [Idea bank](12-idea-bank.md) | The wide list: six ways an agent can act on a forecast, about 20 ideas, with live data checked |
| [Worldwide trends](13-world-trends.md) | What all frontier labs and the wider field are doing, and five ideas or features it suggests |
| [Official brief, 5 December](14-event-brief.md) | The organizers' tracks, rules, judging rubric, schedule and submission requirements |
| [Local pilot findings](evidence/pilot-readout.md) | What we measured locally, including weaknesses |
| [Decision log](decision-log.md) | Choices we have made and the evidence that could change them |
| [Idea template](idea-template.md) | A consistent way to add future ideas |

## The strongest lessons

1. **A model leaderboard is not a decision leaderboard.** Choose the forecast
   and policy using the user's actual loss and constraints, alongside forecast
   metrics. See [methods](02-methods.md).
2. **The LLM needs a useful job.** Let it investigate relevant evidence, translate
   operational requirements, call bounded tools and propose a plan. Numerical
   tools should compute forecasts, feasibility and cost.
3. **Additional agents need evidence of value.** The newest benchmarks expose
   tool-use and decision failures; complexity alone supplies no advantage.
   [AutoVend](https://arxiv.org/abs/2610.36980),
   [CastWorld](https://arxiv.org/abs/2611.15262)
4. **Context must exist at the decision time.** Future weather observations,
   revised data and retrospectively written incident notes can leak the answer.
5. **Show one complete decision.** A proposal should identify the forecast,
   alternatives, assumptions, constraints, expected tradeoffs and exact action
   requiring approval.

## Current project preference

**Selected on 3 December: FlexWindow** on the live French grid, after its data gate
passed on real outcomes (−23.8% carbon intensity versus running now; it captures 66.9%
of the oracle's saving, against 49.5% for the 01:00 habit). Read the
[game plan](10-game-plan.md) first. The notes below record how we got there.


**First candidate: CapacityGuard**, a software operations agent that anticipates
resource pressure and proposes a budgeted capacity or workload-scheduling change.
It fits our tools and has a particularly relevant industrial precedent in
[Salesforce's November 2026 forecasting agent](https://www.salesforce.com/blog/self-evolving-data-science-agents/).
Proceed only after a small telemetry sample supports meaningful forecasts and
the action simulator has a defensible workload-to-capacity relationship.

**FutureTwin** is the proposed demo design for that candidate. Show the cost of
keeping the plan, adding capacity or shifting a job under shared forecasts and
explicit simulator assumptions. The same design also fits FlexWindow. [Design note](09-decision-intelligence-and-futuretwin.md)

**Alternatives:** StockDesk for inventory decisions; FlexWindow for scheduling a
declared flexible workload around electricity conditions. These remain proposals.
Their data requirements and failure conditions are in the [shortlist](03-project-shortlist.md).

The public [event page](https://luma.com/clickh-mistral-hack-paris) requires Timestral,
Mistral Large 4, ClickHouse, Langfuse traces, a backtest on unseen data, and human
approval for real-world actions. It lists hacking from 10:30 to finalist demos at
17:30, leaving seven hours. It does not publish scoring weights or clarify whether
“unseen” means held out from project development or excluded from pretraining.
Resolve those points with mentors before freezing the submission.

## An experiment already completed

We ran cached Timestral-5M against weekly baselines on **eight weekly windows**
of UCI bike-rental counts. Under an explicitly simulated asymmetric capacity loss,
using p80 instead of p50 lowered total cost by **6.25%**, despite worse MAE.
The p80 policy won only **four of eight windows**, and its empirical quantile
coverage was too high. This is exploratory numerical evidence, not an agent
evaluation or measured operating savings. See the [complete readout](evidence/pilot-readout.md).

## Keep collecting ideas without losing rigor

Give each idea an ID, a user, an observable forecast target, an actionable choice,
a dataset, a baseline, a metric and a failure condition. Distinguish **published
evidence**, **our local measurements**, and **our hypotheses**. Update the
decision log when results change our preference; preserve negative results.

The research and pilot live in this folder. The small downloaded dataset is
under ignored `data/`; no cloud credentials or paid model calls were used.
