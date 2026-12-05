# Research decisions and open experiments

## 1 December 2026

**D01 Scope:** collect research and project proposals under `ideas/`. No domain
or additional orchestration framework is committed. The initial local setup is
unchanged.

**D02 Architecture preference:** investigate one bounded coordinator plus
numerical forecasting/planning tools. LangGraph is the provisional choice for
persisted human approval; PydanticAI remains a simpler alternative. This is a
design preference, not the result of a framework benchmark.

**D03 First domain candidate:** CapacityGuard, conditional on meaningful telemetry
and a defensible workload simulator. Alternatives are StockDesk and FlexWindow.
Reject a domain if its data cannot support the proposed decision evaluation.

**D04 Local evidence:** eight weekly UCI daily-rental windows were used in an
exploratory forecast/capacity experiment. P80 lowered the selected cost proxy
versus p50 in aggregate and won four windows. It had worse MAE and overcoverage.
No agent, actual business savings or pretraining exclusion was established.

**D05 Fair comparisons:** retain seasonal and decision-policy baselines. Context
and computational budgets must be shared fairly. The agent's added value is a
separate hypothesis from Timestral's forecasting quality.

**D06 FutureTwin proposal:** use an explicit simulator to compare action effects
on shared forecast inputs. Keep the cost of inaction visible. Test familiar
actions and larger changes separately. The withdrawn or approved candidate and
its assumptions belong in the decision record. [Research note](09-decision-intelligence-and-futuretwin.md)

## 3 December 2026

**D07 Project selected: FlexWindow (I03) on the live French grid.** Evidence: a
decision backtest on 47 days after Timestral's 15 October release (16 Oct – 1 Dec 2026).
A 4 h job, released at 17:00, must finish within 40 h, scored on the RTE carbon
intensity that actually occurred. Timestral-28M with calendar covariates: −23.8% versus
running now and 66.9% of the oracle's saving. The 01:00 habit: −17.6% and 49.5%.
Seasonal-naive planning: −18.5% and 52.0%. Timestral is strictly better than the habit
on 66% of days, ties on 11% and loses on 23%.

The p10–p90 coverage is 71% (nominal 80%). A first gate compared Timestral 5M, 28M and
209M, with and without calendar and load covariates. All variants beat both baselines,
and their differences were within noise; 28M was chosen for speed. That makes this
period development data: re-run on days after 3 December for a strictly untouched test.

**Why not CapacityGuard (D03):** its data gate never passed, and its decision value
would rest on an invented capacity simulator. FlexWindow's decision value is measured
on observed outcomes. **What would change this:** organizer data with a clearer
decision, or a rule requiring the supplied datasets. Pivot notes:
[game plan](10-game-plan.md#if-we-must-pivot).

**D08 Prep kit built** (`aot/`, `app/`, `scripts/grid.py`, 19 tests). It covers the
forecast, planner, backtest, store, approval gate, agent and UI. Mistral, ClickHouse
and Langfuse calls are untested against live services until credentials exist. Policy
on pre-built code is an open question for the organizers.

## 5 December 2026

**D09 Official tracks and rules received.** The kickoff slides give five tracks plus an
open one, a 100-point rubric and a 16:00 hard stop ([brief](14-event-brief.md)). Code
written before the event is allowed with disclosure, which resolves D08's open question.
**Proposed (team to confirm):** keep GridFlex, in the plant-room spirit (Track 3) or as
an open-track project. The kit already covers forecast quality and decision. The day
goes to the points it lacks: multi-agent design, a scored evaluation with cost per run,
and ClickHouse at scale (10+ European price zones, SQL baselines, stored forecasts).
Add a live holdout by forecasting tomorrow's prices before the noon auction.
**What would change this:** a mentor ruling that the Texas data is required for
Track 3 and that an open-track energy project is out of scope, or a team that prefers
Track 2 (the best official alternative). [Comparison](00-shortlist.md#the-official-tracks-against-our-ideas-added-5-december)

## Next experiments in priority order

| ID | Hypothesis | Smallest useful test | Decision it informs |
| --- | --- | --- | --- |
| E01 | Candidate telemetry has a useful forecast target and interpretable units | Inspect one small shard and establish its semantics | Keep or reject I01 |
| E02 | A frozen numerical forecast-to-action policy improves the declared objective | Compare seasonal and Timestral forecasts with the same simulator | Choose domain and objective |
| E03 | Context changes feasible actions in a useful way | One dated constraint and an equal-information fixed-policy comparison | Define the agent's real responsibility |
| E04 | Quantile calibration improves decision value | Separate historical calibration and evaluation windows | Use raw or corrected uncertainty |
| E05 | The chosen framework resumes a proposal correctly | Approval, rejection, restart and duplicate-request cases | Commit the workflow implementation |
| E06 | The added reasoning pays for its overhead | Repeated fixed cases with timing, token use and code-based scores | Keep or simplify agent behavior |

New decisions should record the date, evidence, chosen option, alternatives and
the result that would change the choice. Keep exploratory and final-test results
distinct.
