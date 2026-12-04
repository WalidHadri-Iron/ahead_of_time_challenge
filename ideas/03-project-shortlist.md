# Project shortlist and selection criteria

All concepts below are our proposals. No project has been selected and no end-to-end
agent has been evaluated. We should choose the idea that survives a data and
evaluation check, rather than committing to an attractive story first.

## Selection criteria

Use the following internal criteria, without treating them as official judging
weights: a specific user and decision; accessible historical data; an honest
evaluation of the action; meaningful use of all four required tools; a role for
the language model; implementation time; and a clear visual demonstration.

| ID | Idea | Strongest attraction | Main risk | Current position |
| --- | --- | --- | --- | --- |
| I01 | CapacityGuard | Software operations, clear capacity/budget tradeoff, relevant industrial precedent | Anonymous telemetry may not identify demand or action effects | First candidate, conditional on data and simulator |
| I02 | StockDesk | Intuitive inventory economics and constrained decisions | Sales censoring; simulated stock, lead times and costs | Strong alternative |
| I03 | FlexWindow | French electricity data and an easy-to-see scheduling decision | Forecast vintages, units and overstated carbon claims | Strong alternative |
| I04 | StationReady | Paris bike availability and an appealing map | Current feed does not supply historical station demand | Conditional on a real archive |
| I05 | ForecastRepair | Agent proposes a tested forecasting configuration change | Can become a model-selection tool without an operational decision | Extension to I01 |
| I06 | FreshBatch | Explainable perishable production with waste/shortage tradeoff | Retail transaction data does not label perishability or waste | Variant of I02 with declared assumptions |
| I07 | MaintenanceWindow | Forecast deterioration and propose a maintenance slot | Fault labels and intervention effects are difficult to establish | Defer without suitable data |
| I08 | EventCapacity | Forecast rentals/arrivals and propose service resources | Aggregate rentals are fulfilled activity, not total latent demand | Small, honest fallback demonstration |
| I09 | FutureTwin | Compare the expected consequences of three feasible actions | Results depend on validated action dynamics | Proposed workflow for I01 or I03 |

## I01 CapacityGuard

**User:** an engineer deciding how much capacity to reserve or when to run a
deferrable workload. **Pitch:** “See pressure before the threshold is crossed,
compare feasible responses, and approve a change with its cost and evidence.”

**Forecast:** a meaningful workload signal such as incoming work per interval.
Timestral predicts the horizon plus quantiles. Forecasting CPU percentage can be
a diagnostic, but scaling changes that percentage; it is not automatically an
exogenous load forecast.

**Decision:** choose among keeping the current capacity, adding a bounded number
of replicas, or deferring one eligible batch job. Define service rate, startup
delay, minimum replicas, budget and switching cost. A small simulator estimates
backlog or unserved work from each choice. The agent retrieves the runbook and
an operator note, resolves relevant constraints, invokes the planner, and
explains its selected proposal. The numerical planner supplies candidate scores.

**Data:** start by inspecting a small [BOOM](https://huggingface.co/datasets/Datadog/BOOM)
subset. Access to an approximately 11.4 MB Arrow shard was checked, but its series
semantics have not been established. Prefer organizer data with explicit units
and operational context if available. The [Azure trace](https://github.com/Azure/AzurePublicDataset/blob/master/AzurePublicDatasetV2.md)
is another option, but the full compressed dataset is 156 GB and should not be
downloaded as a first step.

**Evaluation:** fixed capacity; a reactive threshold policy including startup
delay; Timestral plus a fixed planner; and agent-assisted planning under the same
simulator. Report shortage/backlog, capacity cost, interventions and violations.
Any currency conversion or service-capacity coefficient is an explicit assumption.

**Demo moment:** a scheduled promotion or a batch deadline changes which response
is feasible. The agent obtains the relevant fact and proposes a different plan.
The operator can reject it or modify the budget and recompute it.

**Why this is credible:** [Salesforce's recent agent](https://www.salesforce.com/blog/self-evolving-data-science-agents/)
investigates forecasts and proposes reviewed changes for infrastructure planning.
Our implementation would be a much smaller independently evaluated prototype.

**Stop condition:** if we cannot identify a meaningful forecast signal and
defensible action dynamics quickly, switch concepts. An arbitrary anonymous
chart is insufficient evidence of avoided incidents.

## I02 StockDesk

**User:** a small retailer deciding replenishment quantities under a cash limit.
**Pitch:** “Turn a forecast into a purchase proposal that respects stock,
delivery time and a real budget.”

**Forecast:** daily observed sales for a small fixed set of products. Use
Timestral quantiles and quantify the consequences of shortages versus overstock.
**Decision:** a constrained order quantity, incorporating stock already held,
outstanding orders, pack sizes and lead times. The agent extracts supplier
constraints from a short source document, checks item-level availability and
requests a recomputation when a supplier cannot deliver.

**Data:** [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii)
contains transaction history, not stockouts, true unmet demand or purchasing costs.
Select products using development data only. Treat cancellations and returns
explicitly. Purchasing state, lead times and costs must be supplied or simulated.

**Evaluation:** a reorder-point policy; a seasonal forecast with the same planner;
Timestral with the planner; and the agent's complete workflow. Compare total
simulated cost, fill rate and final inventory under identical state transitions.
The simulator must never give one policy a better starting inventory or hidden
future demand.

**Demo moment:** after receiving a forecast, the agent discovers that a supplier
delivery is delayed. It proposes a smaller substitute order and explains the
tradeoff, with a precise approval step. Supplier events may be synthetic but
must be labeled and provided to comparison policies fairly.

**Stop condition:** no interpretable dense series, no meaningful constrained
choice, or no incremental value beyond a fixed planner.

## I03 FlexWindow

**User:** someone scheduling a declared flexible workload, such as charging or a
batch job, within a completion deadline. **Pitch:** “Choose a feasible execution
window before the peak, with the forecast and deadline visible.”

**Forecast:** electricity consumption or a documented grid signal. **Decision:**
choose execution intervals for a fixed energy requirement while respecting
availability and power limits. The LLM extracts the deadline and exceptions from
an operator request, retrieves evidence and presents the solver's proposal.

**Data:** [RTE éCO2mix](https://odre.opendatasoft.com/explore/dataset/eco2mix-national-cons-def/information/)
offers historical consumption and other grid series. The API was checked. Its
source explains different intervals for forecast and measured data and later
consolidation. Align timestamps and units before modeling. Use the official J-1
forecast as an additional comparator only after confirming its vintage and coverage.

**Evaluation:** immediate execution, a fixed off-peak schedule and our forecast-based
schedule with the same workload and limits. Score completion and the declared
objective. A national grid forecast does not establish a site's tariff, its
available flexibility or the causal effect on carbon emissions.

**Demo moment:** a tighter deadline removes the lowest-load slot; the agent shows
the next-best feasible plan and asks for approval. Report a “modeled grid-intensity
exposure” only with correct units and assumptions; do not call it verified
emissions avoided.

**Stop condition:** if we lack a defensible decision objective, cannot align the
series, or have no reason to beat a fixed off-peak schedule.

## I04 StationReady

**User:** a bike-system operator choosing a small relocation plan. Predict
departures/arrivals, constrain transfer quantities by source bikes, destination
docks and vehicle capacity, and propose the plan for review.

The [Paris feed](https://opendata.paris.fr/explore/dataset/velib-disponibilite-en-temps-reel/information/)
was checked and supplies current station availability. It does not by itself
provide the long historical station-level archive we would need. A short new
collection would not establish broad seasonal performance.
[Citi Bike](https://citibikenyc-marketing.lyft.net/system-data) has trip histories,
but these do not reconstruct exact inventory or the unmet demand at empty
stations. The [UCI aggregate dataset](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset)
used in our pilot has no station relocation problem.

**Decision gate:** select this only if we secure a suitable archive and can
evaluate transfers. A live map alone does not solve the backtesting requirement.

## Ideas to keep in reserve

**I05 ForecastRepair:** investigate a detected miss, compare a short/long Timestral
context or known covariates, and propose a reviewed configuration change. Evaluate
future windows after selecting the change on development data. Pair it with
I01's actual capacity decision so that “prescribe” has operational meaning.

**I06 FreshBatch:** choose tomorrow's production quantity with a clear expiration
rule. This exposes the quantile/cost tradeoff particularly well. Use bakery data
if supplied; otherwise do not describe gift-retail transactions as perishable
food observations. Waste would be a simulated outcome.

**I07 MaintenanceWindow:** forecast a sensor state or failure risk and schedule a
maintenance slot. Without labeled failures and an intervention model, demonstrate
only predictive alerts and planning under assumptions, not faults prevented.

**I08 EventCapacity:** use daily bike counts for an aggregate resource-allocation
exercise. Our numerical pilot validates the mechanics. Daily rentals cannot
justify a claim about exact fleet availability, queues, staffing productivity
or causal service improvements without additional evidence.

## I09 FutureTwin

Compare keeping the current plan, adding capacity and shifting work using the
same forecast and starting state. Treat FutureTwin as the decision interface and
simulation workflow. CapacityGuard supplies the first proposed use case, with
FlexWindow as an alternative. Compare familiar and stress cases and show how the
preferred action changes. [Research, design and worked example](09-decision-intelligence-and-futuretwin.md)

## A selection experiment before committing

Spend at most a short, agreed exploration window on each serious candidate:
inspect a sample, define the action and unit cost, run a seasonal baseline and
Timestral on development cutoffs, and sketch one informative exception. Prefer
the candidate with usable data, measurable choices and a believable agent role.
Record the decision and failed alternatives in [decision-log.md](decision-log.md).
