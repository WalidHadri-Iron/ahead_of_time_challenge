# Methods worth implementing

These are proposed methods for our project. Each needs validation on the selected
task. Implementation priority follows the value of the experiment, not the
recency of a paper.

## 1 Define the action and its loss before choosing the model

Write down the user, decision time, observable history, available actions,
constraints and outcome. For example, reserve tomorrow's service capacity subject
to a budget; undercapacity loses service and excess capacity costs money.

For action `a`, future demand `Y` and observed history `H`, a useful planning
objective is:

```text
choose a in the feasible action set A
to minimize E[loss(a, Y) | H] + action_cost(a)
```

The predictor estimates future outcomes. A deterministic planner scores feasible
actions. The agent determines what evidence is missing, translates requirements
into candidate constraints, invokes tools and explains the proposal. This borrows
the objective alignment of [Smart Predict then Optimize](https://arxiv.org/abs/1710.08005);
we are not claiming to implement its training algorithm.

## 2 Use quantiles when costs are asymmetric

For one period of unconstrained capacity, let `cu` be the cost per unit short and
`co` the cost per unused unit. Suppose demand is not changed by the action and
there is no carryover, lead time or fixed order cost:

```text
loss(q, y) = cu * max(y - q, 0) + co * max(q - y, 0)
optimal quantile level = cu / (cu + co)
```

The formula follows by differentiating expected loss: its derivative is
`(cu + co) * F(q) - cu`, so the optimum crosses zero at that quantile. For
discrete demand, choose a smallest feasible quantity whose cumulative probability
reaches the ratio; integer and other constraints can require explicit search.

With `cu = 4` and `co = 1`, the target is p80. The median is appropriate for
equal absolute-error costs, not automatically for this decision. Our
[local pilot](evidence/pilot-readout.md) demonstrates why those objectives differ.

Treat the cost ratio as a domain assumption unless we have evidence for it.
Show sensitivity across several ratios chosen before final evaluation. Do not
select the ratio because it makes our method look good.

## 3 Keep marginal uncertainty separate from scenario paths

Timestral returns quantiles at each forecast step. Those are marginal predictions,
not a ready-made set of correlated demand trajectories. The sum of hourly p90
values is generally not the p90 of total daily demand.
[Forecast output contract](https://github.com/mistralai/timestral)

For a one-period decision, use the relevant quantile directly. For multistep
inventory or scheduling, start with a small scenario set from historical
forecast-residual blocks, available entirely before the cutoff. Preserve temporal
and cross-series dependence when it matters. Explicitly document any stationarity
assumption and stress-test a regime shift.

If the history is too short to justify scenarios, present low/central/high stress
cases as sensitivity analysis. Do not assign them invented probabilities or call
their weighted average an estimated expected cost.

## 4 Replan as observations arrive

For a multi-period workflow, plan across a horizon, carry out only the approved
next action, observe the updated state and plan again. Include lead times,
outstanding commitments, switching costs and minimum dwell times.

Use a transparent transition model, for example:

```text
next_inventory = current_inventory + arrivals - served_demand - spoilage
served_demand = min(available_inventory, requested_demand)
```

The simulator must define the timing of arrivals and demand, shortages versus
backlogs, expiration and terminal inventory value. A forecasting model alone
does not supply these dynamics. [gym-invmgmt](https://arxiv.org/abs/2605.11355)
shows why the evaluation contract can change controller rankings.

## 5 Measure and calibrate uncertainty

Track quantile loss and empirical coverage by horizon and operating regime.
Measure interval width alongside coverage. Our pilot's p80 capacity covers about
94.6% of observed outcomes; that is evidence of overconservatism on that slice,
not proof that p80 provides an appropriate 80% service target.

First compare raw Timestral quantiles with a simple recent-residual correction.
Reserve past development/calibration windows for choosing it, then freeze it
before the final evaluation. If adding conformal methods, distinguish ordinary
exchangeability assumptions from sequential methods for changing distributions.
[Adaptive online conformal inference](https://www.jmlr.org/papers/v25/22-1218.html)
does not justify claiming exact conditional coverage for every future time step
from an arbitrary rolling-residual heuristic.

**Experiment:** raw p80 versus calibrated p80, with equal information and the same
decision policy. Report cost, coverage and width, including cases where
calibration worsens performance.

## 6 Make external context testable

Represent an event with its source, publication time, effective interval,
affected entities and machine-readable facts. Filter by what was available at
the decision cutoff. Retrieve only evidence relevant to a specific uncertainty.

Use the language model to extract a fact such as “batch jobs cannot run between
14:00 and 15:00.” Validate the extracted constraint, then let the solver recompute
the plan. For a numerical forecast adjustment, test its rule on development
windows and retain the original forecast as a comparison.

[Nexus](https://arxiv.org/html/2605.14389v2) calibrates contextual streams against
historical errors; [FACTS-MAS](https://arxiv.org/abs/2610.38225) tests and downweights
unhelpful evidence channels. We can borrow that empirical discipline without
implementing their complete systems.

**Experiment:** numbers only; numbers plus valid context; numbers plus irrelevant
context; and numbers plus a contradictory note. Determine whether the agent
asks for clarification, rejects unsupported changes or proposes a measurable
improvement. Injected context must be labeled synthetic.

## 7 Use a bounded investigation loop

Start with one coordinating agent and a small set of typed tools. Give it a fixed
budget, such as a proposed maximum of three information-gathering calls, two
candidate forecasts and one corrective pass. These are initial engineering
limits to tune on development examples.

Every extra call should address a concrete unknown that might change the action.
An operational approximation to value of information is: could resolving this
unknown change which feasible action wins by more than the call's cost or delay?
Stop when the decision is stable, the budget is exhausted or missing evidence
requires human input.

The fast/slow split resembles [CastFSR](https://arxiv.org/abs/2608.03031).
[CastWorld](https://arxiv.org/html/2611.15262v3) motivates measuring tool use and
revision quality rather than rewarding a long reasoning trace.

## 8 Version forecasts and keep a fallback

Store input snapshot, cutoff, model revision, context length, covariates, output
quantiles and development score for every candidate. Treat any context-driven
revision as a new version. Select with held-out development evidence or a fixed
rule; do not let an agent inspect the final target and revise its choice.

Candidate experiments should initially stay within Timestral: one versus several
related variates, different context lengths, and with/without genuinely
known-future covariates. Keep a seasonal baseline. Try a larger model only after
this comparison is reproducible and CPU latency is acceptable.

## 9 Use an optimizer that fits the action space

Enumerating a few feasible actions is often sufficient. For an inventory
quantity with one constraint, search a bounded integer range. For shared budgets,
assignment, scheduling or routing, consider
[OR-Tools](https://developers.google.com/optimization/introduction).
Set a time limit and report feasible versus proven optimal solutions accurately.

For risk-sensitive planning, a tail-loss objective such as CVaR can be useful,
but it needs a defensible joint scenario distribution and enough samples.
In a small demo, show an explicit severe stress case before introducing a
poorly estimated tail statistic.

## 10 Evaluate the agent separately from the numerical core

Freeze forecasts and simulator inputs, then compare a fixed policy with the
agent-assisted policy. If the agent adds no measurable improvement, identify a
more useful responsibility: requirement extraction, exception diagnosis,
candidate investigation or operator explanation.

Code validates constraints, cost and facts. Human review evaluates whether the
proposal is understandable and useful. An LLM judge may help assess explanation
quality; it must not be the authority for forecast accuracy or financial return.
[Langfuse evaluation concepts](https://langfuse.com/docs/evaluation/core-concepts)
support combining code-based scores with qualitative review.
