# Evaluation protocol for a credible submission

The central question is whether the whole system makes a better feasible decision
under the same information and costs as its comparators. A forecast chart and an
agent narrative do not answer that question by themselves.

## Freeze what each stage may see

Separate chronological development, calibration and final test periods. During
development we may explore targets, models, context lengths, prompts and cost
assumptions. Freeze those choices before the final test and log any later changes.

At each test origin, provide only observations and documents available then.
The evaluation runner reveals later outcomes after the policy has committed to
its forecast/action. Model selection and prompt refinement must use older folds,
not the final test targets. Use
[time-series cross-validation](https://otexts.com/fpp3/toolbox.html#time-series-cross-validation)
for development comparisons.

Record dataset revision, feature availability, timestamps, code and model
revisions, horizon, random seeds, simulator parameters and tool budgets. Adjacent
observations and horizons are dependent; do not treat them as independent
replicates when presenting uncertainty.

## Clarify unseen data

There are at least three different claims:

1. The target horizon is hidden from the forecasting invocation.
2. The final test was not used for our development or selection.
3. The dataset was excluded from the pretrained model's training data.

These are not interchangeable. The local UCI pilot supports the first claim for
its numerical invocation, not the second or third. Public historical data may
have appeared in pretraining. Ask the organizers which interpretation satisfies
the event, and obtain an approved fresh/private test source if needed. If using
new synthetic data, disclose the generator and test the policies under varied
processes instead of presenting it as real operations.

## Minimum comparison matrix

| Variant | Forecast | Decision | What it establishes |
| --- | --- | --- | --- |
| A | No lookahead | Current or reactive policy | The operational reference, including its response delay |
| B | Seasonal naive plus past-residual uncertainty | Fixed numerical planner | A strong simple forecast-to-action baseline |
| C | Timestral | Same fixed numerical planner | Incremental value of the forecasting model |
| D | Same Timestral forecast as C | Agent-assisted investigation and planning | Incremental value or cost of the agent |
| E | Timestral with a validated context extension | Same decision setup | Whether added evidence improves the result |
| Oracle | Actual future in a diagnostic-only run | Same feasible action set and timing | A hindsight bound, never a deployable policy |

Treat the oracle as a bound only if the optimization really solves the same
objective and restrictions. For one-period capacity, actual demand can define a
simple perfect-information reference. For multistep problems a greedy hindsight
choice may not be a valid optimum.

Use identical histories, initial inventory/capacity, demand paths, lead times,
actuation delays, budget, approvals, terminal accounting and inference charges.
Do not charge approval delay to one policy and grant instant action to another.
Where the scenario simulator is stochastic, use matched scenario seeds.

The agent comparison must remain fair: if D receives a supplier cancellation,
the fixed-policy comparator must receive the corresponding structured constraint
or be clearly identified as a separate information-access experiment. Otherwise
we are measuring access to facts, not reasoning quality.

## Metrics

| Layer | Measurements | Interpretation |
| --- | --- | --- |
| Forecast point quality | MAE; optionally MASE with a history-only seasonal denominator | Error in units or relative scale; undefined denominators need explicit treatment |
| Forecast uncertainty | Pinball loss at decision quantiles, interval coverage and width | Quantile usefulness and calibration; coverage alone is insufficient |
| Decision outcome | Total declared cost/return, shortage or backlog, waste, intervention count | The objective the user actually cares about |
| Feasibility | Budget, capacity, deadlines, item stock and authorization violations | Must be checked by code |
| Agent workflow | Task completion, unnecessary tools, invalid arguments, retries, unsupported facts | Reliability of the coordinator |
| Resources | End-to-end latency, model calls, token usage and measured API cost | Whether the value exceeds the overhead |
| Review quality | Human understanding of action, evidence and assumptions | Operator usefulness, distinct from numerical correctness |

State whether costs are actual invoices, domain-supplied estimates or simulated
penalties. Cost proxies have units; do not replace their unit label with euros.
For the pilot's one-period loss, pinball loss and capacity cost are proportional,
so agreement between those two metrics is not independent confirmation.

## Experiments with high information value

1. **Quantile/cost alignment:** p50 versus the selected decision quantile, under
   several predeclared cost ratios. Keep the forecast and feasibility set fixed.
2. **Information availability:** valid dated event, irrelevant note, and late
   document unavailable at the cutoff. Check retrieval and action consequences.
3. **Regime change:** a labeled synthetic shift or a separately held-out real
   period. Compare the frozen policy and a development-validated adaptation rule.
4. **Action reliability:** reject a proposal, resume after a restart, retry the
   same execution, and update the underlying state before approval.
5. **No-action case:** the baseline remains feasible and no alternative pays
   for its intervention cost. The agent should preserve that option.

## Agent and approval test cases

Prepare small deterministic fixtures for insufficient stock, a changed deadline,
missing values, stale data, a failed forecast tool, budget exhaustion and repeated
approval. Confirm invalid proposals cannot transition to execution. Any changed
proposal requires its own review. These are tests of the requested approval
workflow, not a claim that the system is ready for unrestricted deployment.

For model-dependent behavior, repeat a few fixed cases and report the variation
and failures. Do not select only the most favorable generation. A low sampling
temperature does not establish deterministic API behavior.

## Store results where reviewers can inspect them

Use a Langfuse dataset of decision cases and an experiment for each frozen
configuration. Attach code-based scores for cost, constraints, schema validity,
trace completeness and numerical factuality. Use qualitative review for
explanations and unresolved assumptions.
[Evaluation concepts](https://langfuse.com/docs/evaluation/core-concepts)
and [offline datasets](https://langfuse.com/docs/evaluation/get-started/offline)
describe the mechanisms.

Show aggregate outcomes and per-window results. Report series count, origins,
horizons, seeds and whether a result was used during development. For uncertainty
on policy differences, use paired time blocks appropriate to the temporal
dependence and acknowledge a small sample. Our eight-window pilot is exploratory;
its percentage improvements are not population estimates.

## Evidence needed before claiming success

- One reproducible held-out forecast comparison.
- A declared action model and equal-information policy comparison.
- A concrete demonstration of what the agent contributes.
- Complete agent traces and measured call overhead.
- Working approve, reject, stale-state and duplicate-request behavior.
- Clear labels for simulated outcomes, replayed demonstrations and assumptions.
