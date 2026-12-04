# Annotated primary sources

Checked on **1 December 2026**. Research claims below belong to their authors;
our project designs and local results are identified separately in the other
files. Dates refer to publication or inspected version, not a site's crawl date.
This is a focused collection, not an exhaustive catalog of all agent research.

## Event and required forecasting technology

### S01 Official event

[Ahead of Time on Luma](https://luma.com/clickh-mistral-hack-paris).
Organizer page; HTML description inspected. Supports the required stack, backtest,
trace and approval rules and the seven-hour hacking window. No scoring weights
are published in that description.

### S02 Timestral implementation

[mistralai/timestral](https://github.com/mistralai/timestral).
Official code and API examples. Supports local inference, input shapes, quantiles
and covariate behavior. The workspace pins a Git revision; current repository
documentation may evolve.

### S03 Timestral technical report

[Timestral](https://arxiv.org/abs/2610.37585), October 2026.
Author report and benchmark claims. Useful model background; no implication that
its benchmark ranking transfers unchanged to our domain or decision objective.

### S04 Timestral announcement

[Introducing Timestral](https://mistral.ai/news/timestral/), 15 October 2026.
Producer account with model family, deployment and industrial-agent examples.
Reported latency and leaderboard results are not our measurements.

### S05 Timestral model license

[Timestral-5M LICENSE](https://huggingface.co/mistralai/Timestral-5M/blob/main/LICENSE).
Primary weight-license text. Modified MIT includes a company/employer revenue
restriction; the code's Apache license is separate from the model-weight terms.

## Forecasting agent research

### S06 TimeCopilot

[Paper v3](https://arxiv.org/html/2509.00616v3), November 2025;
[official project](https://github.com/TimeCopilot/timecopilot).
Methods inspected: diagnostics, validation, model selection and ensembles. Its
reported ensemble results do not isolate an LLM coordinator's causal contribution.

### S07 TimeSeriesScientist

[Paper v2](https://arxiv.org/abs/2510.01538), October 2025.
Author abstract describes four forecasting roles and reported benchmark results.
Useful architecture precedent; our research does not independently reproduce
its comparisons.

### S08 MoiraiAgent

[Salesforce research article](https://www.salesforce.com/blog/moiraiagent/),
January 2026; [research implementation](https://github.com/SalesforceAIResearch/uni2ts/blob/main/project/moirai-agent/README.md).
Contextual forecasting and expert selection. Public research preview and
proprietary business version should not be treated as identical artifacts.

### S09 Nexus

[Paper v2](https://arxiv.org/html/2605.14389v2), October 2026.
Methods inspected: numerical anchor, contextual streams, historical calibration
and covariance-based fusion. Statistical synthesis assumptions and validation
are central; unconstrained narrative forecast editing is not the method.

### S10 CastFSR

[Paper v3](https://arxiv.org/abs/2608.03031), November 2026.
Author abstract describes fast/slow/reflection stages, shared state and trained
or training-free coordinators. We borrow bounded workflow ideas, not its training.

### S11 CastWorld

[Paper v3](https://arxiv.org/html/2611.15262v3), 29 November 2026.
Methods and analysis inspected. Evaluates accuracy, workflow, trustworthiness and
efficiency, including forecast versions and tool ablations. Recent preprint;
findings are tied to its harness, tasks and budgets.

### S12 FACTS MAS

[Author paper](https://arxiv.org/abs/2610.38225), October 2026.
Tests evidence channels against historical skill and reports a competitive simple
factor-adjusted comparator. Valuable negative evidence against assuming fusion
always adds value.

### S13 Time series agent survey

[LLM Agents for Time-Series](https://arxiv.org/abs/2608.26226), August 2026.
Task-oriented taxonomy; abstract notes Findings of EMNLP 2026 acceptance.
Use as a map to literature, not a single comparable performance ranking.

### S14 TimeAgent

[IEEE primary record](https://ieeexplore.ieee.org/abstract/document/11702530), 2026.
Official indexed abstract describes training-free model/context selection.
Full text was not inspected because direct access was blocked; no detailed
numerical claim is used from it.

### S15 TFRBench

[ICML 2026 paper page](https://proceedings.mlr.press/v306/ahamed26a.html).
Evaluates reasoning about trends, dependencies and external events. Supports
separate explanation checks; judge-based reasoning scores are not decision returns.

## Decision systems and broader frontier examples

### S16 Salesforce forecast repair agent

[Forecasts That Fix Themselves](https://www.salesforce.com/blog/self-evolving-data-science-agents/),
17 November 2026. Industrial account of investigation, bounded testing and reviewed
changes. Internal company results, not an independently reproducible benchmark.

### S17 Smart Predict then Optimize

[Author paper v5](https://arxiv.org/abs/1710.08005), November 2020 revision of
the 2017 preprint. Decision-focused learning and SPO/SPO+ losses. Our proposal
uses the objective-alignment lesson without implementing this training algorithm.

### S18 Inventory control benchmark

[gym-invmgmt](https://arxiv.org/abs/2605.11355), May 2026;
[author artifacts](https://github.com/r2barati/gym-invmgmt-paper).
Shared information, transitions, bounds and KPIs make controller comparisons
interpretable. Scenario-specific results should not be generalized to all inventory.

### S19 AutoVend

[Paper v2](https://arxiv.org/html/2610.36980v2), November 2026.
Methods and failure analyses inspected. Long-horizon inventory and execution
costs expose weaknesses versus a rule baseline. Examples of failures do not
establish their prevalence outside the studied runs.

### S20 Vending Bench

[Original author paper](https://arxiv.org/abs/2502.15840), February 2025.
Long-running simulated business operations and coherence failures. A useful
precedent for persistent state, not a cheap complete hackathon evaluation to copy.

### S21 Project Vend

[Anthropic phase two](https://www.anthropic.com/research/project-vend-2),
18 December 2025. Real-world shopkeeping field experiment. Model and scaffolding
changes make it an instructive case study rather than a controlled ablation.

### S22 AlphaEvolve

[Google DeepMind announcement](https://deepmind.google/blog/alphaevolve-a-gemini-powered-coding-agent-for-designing-advanced-algorithms/),
14 May 2025. LLM-generated candidates checked by automated evaluators.
We borrow external verification, not its compute budget or algorithm-discovery task.

### S23 DreamerV3

[Author preprint v2](https://arxiv.org/abs/2301.04104), April 2024;
[Nature publication](https://doi.org/10.1038/s41586-025-08744-2), April 2025.
The accessible preprint supports action-conditioned world-model learning and
imagined futures. Nature full-text access was blocked during this research.

### S24 WeatherNext 3

[Google release](https://blog.google/innovation-and-ai/models-and-research/google-deepmind/introducing-weathernext-3/),
3 September 2026. Specialized weather prediction and deployment account.
An adjacent predictor example, not a demonstrated general-purpose decision agent.

## Statistical and implementation methods

### S25 Adaptive conformal inference

[Gibbs and Candès, JMLR 2024](https://www.jmlr.org/papers/v25/22-1218.html).
Online prediction sets under distribution shift. Its guarantees require the
specified procedure; arbitrary residual corrections do not inherit them.

### S26 Forecast evaluation textbook

[Forecasting Principles and Practice toolbox](https://otexts.com/fpp3/toolbox.html).
Author textbook covering baselines, probabilistic evaluation and temporal
cross-validation. Used for standard evaluation principles.

### S27 Agent architecture principles

[Anthropic Building Effective Agents](https://www.anthropic.com/research/building-effective-agents),
December 2024. Workflows, agents and composable tool design. Its page explicitly
notes that tooling has changed; use the principles alongside current SDK docs.

### S28 LangGraph approval and resumption

[Interrupt documentation](https://docs.langchain.com/oss/python/langgraph/interrupts).
Current pause/resume/checkpointer behavior and replay rules. Implementation must
be tested against whatever dependency versions we actually install.

### S29 PydanticAI with Mistral

[Official model integration](https://pydantic.dev/docs/ai/models/mistral/).
Provider setup, agent model selection and Mistral support. A framework option,
not an installed or benchmarked dependency in this project.

### S30 LangChain with Mistral

[ChatMistralAI integration](https://docs.langchain.com/oss/python/integrations/chat/mistralai).
Official wrapper, tool calling and structured outputs. Direct SDK calls remain
another way to use Mistral inside graph nodes.

### S31 Langfuse with LangGraph

[LangChain and LangGraph integration](https://langfuse.com/integrations/frameworks/langchain).
Callbacks for tracing model and tool execution. Check version compatibility and
avoid duplicating manual and automatic spans for the same operation.

### S32 Langfuse with PydanticAI

[Official integration guide](https://langfuse.com/integrations/frameworks/pydantic-ai).
Shows the tracing integration for the alternative framework. Integration examples
can need adjustment to the actual installed versions.

### S33 Langfuse evaluation

[Evaluation concepts](https://langfuse.com/docs/evaluation/core-concepts) and
[offline evaluation](https://langfuse.com/docs/evaluation/get-started/offline).
Datasets, experiments and code/judge scores. We propose deterministic outcome
metrics with qualitative review for explanation quality.

### S34 Langfuse SDK

[SDK setup](https://langfuse.com/docs/observability/sdk/overview).
Authentication, initialization and tracing lifecycle. Successful authentication
alone does not verify that our full workflow emitted the intended traces.

### S35 OR Tools

[Official introduction](https://developers.google.com/optimization/introduction).
Scheduling, routing, assignment and constrained optimization. Solver support
does not make a misspecified objective or simulator correct.

### S36 ClickHouse Python

[Official client documentation](https://clickhouse.com/docs/integrations/language-clients/python/index).
Client connectivity and data access. The installed package is a database client,
not a local ClickHouse server.

### S37 Mistral tool calling

[Official function-calling documentation](https://docs.mistral.ai/inference/conversations/function-calling).
Model tool requests and application execution. The application owns validation,
allowed actions and the approval boundary.

### S38 Mistral structured outputs

[Official structured-output documentation](https://docs.mistral.ai/inference/conversations/structured-output).
Output-schema mechanisms. Schema validity does not establish truth or feasibility.

## Producer datasets

### S39 UCI Bike Sharing

[Dataset page](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset).
Schema and CC BY 4.0 license checked; archive downloaded for our numerical pilot.
Observed counts cannot establish unmet demand or station-level inventories.

### S40 UCI Online Retail II

[Dataset page](https://archive.ics.uci.edu/dataset/502/online+retail+ii).
Schema, file size, transaction interpretation and CC BY 4.0 license checked.
Workbook was not downloaded; inventory state and costs are absent.

### S41 BOOM

[Datadog dataset card](https://huggingface.co/datasets/Datadog/BOOM).
Apache 2.0 and pre-production metric origin documented. File listing and one
shard's schema inspected through producer APIs; Arrow data not downloaded.

### S42 Azure VM trace

[Azure public dataset v2](https://github.com/Azure/AzurePublicDataset/blob/master/AzurePublicDatasetV2.md).
Producer schema and download-size documentation. Full trace not downloaded;
utilization requires care when modeling scaling interventions.

### S43 RTE grid data

[ODRÉ consolidated and definitive éCO2mix](https://odre.opendatasoft.com/explore/dataset/eco2mix-national-cons-def/information/).
Producer information page and API sample inspected. Metadata identifies Licence
Ouverte v2.0. Field intervals, revisions and forecast vintages matter for replay.

### S44 UCI electricity

[Electricity Load Diagrams](https://archive.ics.uci.edu/dataset/321/electricityloaddiagrams20112014).
Producer describes units, clock changes, zero padding, file size and CC BY 4.0.
Full archive not downloaded.

### S45 Citi Bike

[Producer system data](https://citibikenyc-marketing.lyft.net/system-data) and
[data use policy](https://citibikenyc.com/data-sharing-policy).
Trip-history and GBFS descriptions checked. Custom terms apply; these records
are not a complete reconstruction of inventories or suppressed trips.

### S46 Paris Vélib

[Producer availability dataset](https://opendata.paris.fr/explore/dataset/velib-disponibilite-en-temps-reel/information/).
Information page and API sample inspected; metadata identifies ODbL. Current
availability can provide live context but not the needed historical backtest alone.

## Optional forecasting comparators

These are references for model capabilities and comparison design. None was
installed or benchmarked by this research; Timestral remains part of the required
event stack. Do not copy release-time “best” claims into a current global ranking.

### S47 Chronos

[Amazon official repository](https://github.com/amazon-science/chronos-forecasting).
Open forecasting family and inference examples. A possible learning/reference
comparator after the minimum required system works.

### S48 TimesFM

[Google Research repository](https://github.com/google-research/timesfm).
Documents the 3.0 generation in the current snapshot. Alternative prediction
technology, not evidence that it is preferable on our task.

### S49 Toto

[Datadog official repository](https://github.com/DataDog/toto) and
[Toto 2.0 announcement](https://www.datadoghq.com/blog/ai/toto-2/).
Observability forecasting family and BOOM evaluation background. Domain fit is
a reason to inspect its methods, not to assume its performance transfers.

## Decision intelligence and intervention forecasting

### S50 WhatIf-Bench

The October 2026 paper evaluates covariate-aware forecasting on paired futures
with simulator-defined effects. The replay-to-novel gap informs our stress tests.
[Paper v2](https://arxiv.org/html/2610.26582v2) · [Author repository](https://github.com/ashok-arjun/whatif-bench)

Additional official product and deployment sources are annotated next to the
patterns we would borrow from them. [Decision intelligence research note](09-decision-intelligence-and-futuretwin.md#product-and-industrial-patterns-worth-adapting)
