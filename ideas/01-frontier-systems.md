# Frontier systems that combine prediction and decisions

Snapshot: 1 December 2026. “Frontier” here means relevant recent research and
industrial approaches, not a claim that one system is universally best. Forecast
accuracy, model-selection skill, operational return and reliable execution are
different objectives. Results from different datasets and information budgets
cannot be combined into one ranking.

## Closest systems to our forecasting agent

| System | Evidence and date | What it contributes | What we can borrow |
| --- | --- | --- | --- |
| [TimeCopilot](https://arxiv.org/html/2509.00616v3) | Paper v3, November 2025; public framework | An LLM coordinates feature analysis, candidate models, cross-validation, ensembles and explanations | A standard forecasting tool interface and measured selection of candidates |
| [TimeAgent](https://ieeexplore.ieee.org/abstract/document/11702530) | 2026 journal abstract/index record; full text not inspected | Training-free exploration of forecasting models and context lengths | Treat input configuration as a hypothesis to test, not a fixed default |
| [TimeSeriesScientist](https://arxiv.org/abs/2510.01538) | Preprint v2, October 2025 | Curator, planner, forecaster and reporter roles divide the forecasting workflow | Separate data validation, hypothesis selection, computation and reporting; roles need not be separate agents |
| [MoiraiAgent](https://www.salesforce.com/blog/moiraiagent/) | Salesforce research account, January 2026; research code | Context-aware forecasting and selection among forecasting experts | Retrieve relevant events and ask whether they change the forecasting setup |
| [Nexus](https://arxiv.org/html/2605.14389v2) | Preprint v2, October 2026 | A numerical anchor, macro/micro contextual forecasts and covariance-weighted synthesis | Preserve a numerical reference; validate context adjustments on past origins before using them |
| [CastFSR](https://arxiv.org/abs/2608.03031) | Preprint v3, November 2026 | Fast numerical forecasting, slower contextual reasoning and reflective checking with shared state | Escalate only ambiguous cases; keep a bounded revision loop |
| [FACTS-MAS](https://arxiv.org/abs/2610.38225) | Preprint, October 2026 | Tests heterogeneous evidence channels using historical forecast skill | Drop channels that do not help; its factor-adjusted smoothing comparator matches the fused forecast on the studied tasks |

These systems primarily improve or automate **forecast construction**. Our event
also asks what to do afterward. Copying their model-selection workflow alone
would leave the decision and its value unproven.

### A particularly close industrial example

[Salesforce's self-evolving data science agent](https://www.salesforce.com/blog/self-evolving-data-science-agents/),
published 17 November 2026, investigates forecast drift, tests candidate fixes,
and proposes a pull request for a data scientist to approve. Its workflow is
localize, diagnose, remediate, re-evaluate, decide and retain lessons. The account
reports an improvement threshold and fixed investigation budget, with escalation
when evidence is unclear. These are company-reported internal results, not an
independent evaluation on our data.

**Our adaptation:** keep a small catalog of Timestral configurations, investigate
one forecast failure, compare candidates on development windows, and propose a
tested change or an operational action. Store accepted lessons with their data
and regime, rather than treating an LLM-written memory as verified knowledge.

### What Timestral itself contributes

The [official implementation](https://github.com/mistralai/timestral) supplies
multivariate forecasting, past and known-future covariates, and marginal quantile
outputs. The [technical report](https://arxiv.org/abs/2610.37585) reports strong
zero-shot benchmark performance. These are reasons to test it, not evidence that
it dominates every series or minimizes our downstream cost.

In this workspace, the cached 5M model already runs on CPU. Larger Timestral
models are candidates for a controlled comparison after establishing a baseline.
Our pilot tests only the 5M model.

## Benchmarks that change how we should build

### CastWorld measures the process as well as predictions

[CastWorld v3](https://arxiv.org/html/2611.15262v3), revised 29 November 2026,
evaluates forecast quality, execution, behavioral trustworthiness and resource
efficiency. It records forecast versions and the evidence-gathering trajectory.
Its experiments identify weaknesses in continued context acquisition and
selecting the best forecast version; tool-catalog effects depend on the task.

**Our adaptation:** version every forecast and proposed revision, link it to
evidence, record its validation score, and preserve the original fallback.
Measure whether a revision actually helps. The benchmark is recent research,
not an established guarantee about the exact model we will use.

### AutoVend tests decisions with ongoing costs

[AutoVend v2](https://arxiv.org/html/2610.36980v2), November 2026, studies
management of 20 vending machines over 180 simulated days. Four of five tested
LLM agents underperform its rule-based baseline. Reported failure cases include
infeasible allocations, excess inventory, costly small visits and repeated
mistakes. The paper explicitly limits its conclusions to the tested environment
and runs.

**Our adaptation:** maintain exact inventory and commitments outside model
conversation, check feasibility by item, include intervention costs, and measure
total return. An agent's plausible explanation is not an operating policy test.

### Inventory control needs a shared evaluation contract

[gym-invmgmt](https://arxiv.org/abs/2605.11355), May 2026, compares optimization,
heuristic and learned controllers under shared transitions, constraints and KPI
definitions. It reports scenario-dependent strengths, including strong stochastic
programming references, rather than one universal winning controller.

**Our adaptation:** all policies see the same history, constraints, action timing,
shortage treatment and cost accounting. Borrow the comparison discipline before
considering another framework or trained policy.

### Reasoning quality has its own tests

[TFRBench](https://proceedings.mlr.press/v306/ahamed26a.html), ICML 2026, evaluates
forecasting reasoning about trends, dependencies and external events. Its results
highlight difficulties for off-the-shelf LLM reasoning and numerical prediction.

**Our adaptation:** check factual claims in the decision explanation against
computed outputs. A fluent narrative should not receive credit for an incorrect
number, nonexistent event or unsupported causal claim.

## Related frontier work outside numerical forecasting agents

| System or method | Relationship to our idea | Transferable lesson | Important distinction |
| --- | --- | --- | --- |
| [Smart Predict then Optimize](https://arxiv.org/abs/1710.08005) | Formalizes prediction quality through the resulting optimization loss | Evaluate choices under the actual objective | Its decision-focused training is not implemented by merely adding an LLM or using quantiles |
| [AlphaEvolve](https://deepmind.google/blog/alphaevolve-a-gemini-powered-coding-agent-for-designing-advanced-algorithms/) | LLM proposals are verified and scored by external evaluators | Make the evaluator authoritative; preserve the strongest verified candidate | Algorithm discovery, not a time-series forecast-and-action system |
| [DreamerV3](https://arxiv.org/abs/2301.04104) | Learns an environment model and improves behavior using imagined futures | Compare actions in an explicit environment model before acting | An action-conditioned world model is different from an observational demand forecast; training it is outside our one-day scope |
| [WeatherNext 3](https://blog.google/innovation-and-ai/models-and-research/google-deepmind/introducing-weathernext-3/) | A recent specialized predictor supporting downstream applications | Respect the predictor's domain, update cadence and uncertainty | The forecasting product is not itself evidence of a general LLM decision agent |
| [Project Vend phase two](https://www.anthropic.com/research/project-vend-2) | A real shopkeeping agent makes business decisions through tools | Expose state, constrain commitments and evaluate actual economics | A field experiment with changing scaffolding, not a controlled comparison of our proposed architecture |

## What we should copy and what we should postpone

**Copy now:** numerical tools, time-valid evidence, a small candidate set,
stateful execution, explicit objectives, an external evaluator, proposal review,
and a trace connecting evidence to action.

**Test as extensions:** covariate improvements, historical-error calibration,
regime detection, context-based candidate routing, short scenario planning and
a bounded second reasoning pass.

**Postpone:** training new foundation models, reinforcement learning a coordinator,
large multi-agent debates, autonomous code evolution, and learning a world model
from scratch. They do not fit a seven-hour implementation window without a
working foundation already in place.

For wider reading, the [August 2026 survey](https://arxiv.org/abs/2608.26226)
organizes time-series agents into forecasting/reasoning, augmentation,
anomaly diagnosis and decision support. We are targeting the intersection of
forecasting and decision support.
