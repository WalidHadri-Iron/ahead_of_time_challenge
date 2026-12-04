# Decision intelligence and FutureTwin

Research update for 1 December 2026, based on the ideas shared in chat. **FutureTwin is a candidate design for CapacityGuard or FlexWindow.** The operator compares keeping the current plan with two feasible changes, sees where each plan breaks, and can approve a specific proposal. The first implementation needs one workload, one decision horizon and a simulator we can explain on a whiteboard.

## The research result that changes the design

WhatIf-Bench v2 tests 37,665 semi-synthetic tasks built with simulators for data centers, power grids, road traffic and water networks. It pairs two futures over the same history. In **Replay**, covariates take values seen in past events. In **Novel**, they take values outside that history. Across the tested models, skill relative to a last-value baseline dropped on Novel futures. The paper includes Timestral-209M. The benchmark controls the effects of the covariates, so it can observe outcomes that an ordinary historical dataset cannot supply. [WhatIf-Bench v2, sections 3 and 5](https://arxiv.org/html/2610.26582v2) · [Benchmark code](https://github.com/ashok-arjun/whatif-bench)

For our prototype, distinguish the evidence behind each curve:

| Question | How we answer it | What we can claim |
| --- | --- | --- |
| How much incoming work should we expect? | Timestral forecasts a workload series using data available at the cutoff. | Historical replay measures forecast error on later observed arrivals. |
| What if a known external input takes a different value? | Optionally compare Timestral forecasts conditioned on different covariates, with historical support checks. | The difference is a conditional model prediction. An intervention-effect claim requires a separate identification argument or controlled evidence. |
| What happens to backlog if we add capacity or move a scheduled job? | Apply a declared queue simulator to the same arrivals and initial state for each action. | The difference is an estimated effect under the simulator's assumptions. Validate the simulator against known behavior where data permits. |

Recreate the paper's distinction in our tests. Test an action in a familiar range such as adding one replica, then a larger change for which service rate may cease to scale linearly. Record what assumptions support the extrapolation. For a live proposal, unsupported service rates should trigger review or a request for evidence. In offline tests, stress them explicitly and report when the preferred action changes.

## Product and industrial patterns worth adapting

| Source | Documented approach | Pattern for our project |
| --- | --- | --- |
| Aera Decision Cloud | Its Inbox prioritizes recommendations and records whether each was accepted, modified or rejected. Its Decision Data Model captures context and outcomes. | Show one decision card with estimated cost of inaction, alternatives, evidence and review history. [Aera Inbox](https://www.aeratechnology.com/aera-inbox/) · [Decision Data Model](https://www.aeratechnology.com/decision-data-model/) |
| Palantir Foundry | Ontology Scenarios support evaluating changes in a branch and provide distinct submission criteria for scenarios and the main ontology. The documentation labels the feature beta. | Give each candidate a copy of the same starting state and keep simulated state separate from approved execution. [Ontology Scenarios](https://www.palantir.com/docs/foundry/ontology/overview-ontology-scenario) |
| Datadog | Toto 2.0 is a published forecasting model. Bits investigates issues and can return an inconclusive finding. Datadog describes counterfactual world models as a research direction. | Use a forecast to trigger investigation. Let the agent say which evidence is missing. Claims about a deployed Toto-to-Bits incident predictor would need additional evidence. [Toto 2.0](https://www.datadoghq.com/blog/ai/toto-2/) · [Bits investigations](https://docs.datadoghq.com/bits_ai/bits_investigation/investigate_issues/?lang_pref=en) · [Research description](https://careers.datadoghq.com/detail/6572669/) |
| Kraken Flexibility | The vendor describes optimization of EVs, solar and batteries using prices, forecasts and grid constraints. | Start with one flexible job and a completion deadline. [Kraken Flexibility](https://www.kraken.tech/residential-flexibility-vpp) |
| Afresh | The vendor's engine incorporates uncertain demand, inventory, shelf life and margins when making recommendations. | Score shortfall and waste together in StockDesk or FreshBatch. [Afresh decision engine](https://www.afresh.com/platform/decision-making) |
| Faculty Frontier | Faculty describes running multiple patient-flow trajectories. A UK government case study documents a hospital proof of concept built around a virtual ward environment. | Define state, arrivals, service and capacity explicitly. Show the variation in outcomes across scenarios. [Faculty computational twin](https://faculty.ai/en-gb/insights/articles/a-deep-dive-into-how-ai-and-simulation-technology-can-optimise-hospital-patient-f) · [Government case study](https://www.gov.uk/government/case-studies/using-ai-to-improve-patient-bed-allocation-decisions-in-hospital) |
| Amazon EC2 Auto Scaling | Predictive scaling has a forecast-only mode and can pre-launch instances before expected load. | Include startup delay and compare against a reactive policy with the same delay. [AWS predictive scaling](https://docs.aws.amazon.com/autoscaling/ec2/userguide/predictive-scaling-policy-overview.html) |
| Qventus | Its Jackson Health case study describes using patient and census data to prioritize tasks affecting flow. | Surface bottlenecks with a specific team and next step. [Qventus case study](https://www.qventus.com/wp-content/uploads/2025/02/Final-Qventus-JacksonHealth-Case-Study-0225.pdf) |
| Metaculus FutureEval | Benchmarks AI forecasts of real-world questions with human reference groups on overlapping questions. | Save forecast versions and issue times. Compare predictions at equivalent lead times after outcomes resolve. [FutureEval methodology](https://www.metaculus.com/futureeval/methodology/) |
| Google DeepMind wind energy | A 2019 account describes predicting wind generation 36 hours ahead and recommending hourly delivery commitments. Its reported value gain uses a baseline with no time-based commitments. | Score the commitment or scheduling decision. Include the existing operational policy as a second reference when available. [DeepMind wind energy case](https://deepmind.google/blog/machine-learning-can-boost-the-value-of-wind-energy/) |

Salesforce's MoiraiAgent complements these examples. It coordinates contextual evidence and forecasting experts. In our version, Mistral can retrieve a timestamped job schedule or an operator note about a maintenance window, then hand the relevant constraints to the planner. The value of that context can be tested by rerunning the same cases with the context removed or supplied as structured data to a fixed policy. [MoiraiAgent research and code](https://www.salesforce.com/blog/moiraiagent/)

## The smallest FutureTwin we could build

Start with **one service and one flexible batch job**. Forecast external arrivals over the next six 15-minute slots. Keep the known batch job separate from the forecast so that moving it conserves its total work and avoids counting the job twice. Model service capacity in work units per slot. Begin with one queue, current backlog and a declared capacity per worker.

- **Keep the schedule.** Run the batch at its current time with the current capacity.
- **Add capacity.** Keep the batch time and activate a permitted capacity increase after the startup delay.
- **Shift the batch.** Move the same job into a later allowed slot. Validate release time, available slots, duration and completion deadline. When backlog can delay completion, track the batch separately enough to check its deadline.

ClickHouse supplies the time-bounded snapshot, the job schedule and versioned constraints. Timestral forecasts exogenous load. Python applies the state transitions and scores feasible alternatives. Mistral Large 4 retrieves relevant operational facts, requests a fresh comparison when constraints change and proposes a specific candidate with its evidence. Langfuse records each agent run and the IDs of the forecasts and simulator runs used. The approval screen binds the review to the selected action and snapshot version. Use simulated execution for this prototype.

### Worked example with invented inputs

Assume capacity of 100 work units per slot, zero starting backlog and a 40-unit batch scheduled in slot 3. Extra capacity adds 40 units in slots 3 and 4, with activation requested in time. The shift moves all 40 batch units to slot 5. The toy loss is twice the sum of end-of-slot backlog plus a penalty of 32 for extra capacity or 12 for rescheduling. It has no claimed currency or business value. Both example paths clear by the end of slot 6.

```text
backlog at end of slot = max(0, starting backlog + arrivals + batch work − capacity)
central external arrivals = [60, 85, 110, 85, 50, 45]
stress external arrivals  = [60, 95, 130, 100, 75, 50]
```

| Action | Central peak backlog | Central loss | Stress peak backlog | Stress loss |
| --- | ---: | ---: | ---: | ---: |
| Keep the schedule | 50 | 170 | 70 | 370 |
| Add capacity | 10 | 52 | 30 | 92 |
| Shift the batch | 10 | 32 | 45 | 222 |

Shifting wins in the central path and saves **138 penalty units** versus inaction. Adding capacity wins in the stress path. This is the choice the demo should make visible. These are two hand-specified scenarios with no probability weights. Show the losses side by side, and use a declared ranking rule if there is uncertainty about which path will occur. With this simple queue formula, positive backlog measures queued work rather than lateness, wait time or SLA breaches.

## Evaluation and demo

1. **Validate the forecast.** Freeze an arrival series, decision cutoffs, model version and metrics. Compare Timestral and seasonal naive before replaying actions. A record of utilization or completed requests alone may be insufficient as external arrivals.
2. **Check the simulator.** Verify zero arrival, overload, warmup, a forbidden shift, work conservation and horizon carryover. Include a terminal backlog cost or an explicit clearance period when a test leaves work unfinished. Compare against measured throughput if available. State service-rate and scheduling assumptions with the results.
3. **Replay equal-information policies.** Compare current schedule, reactive scaling with startup delay, a seasonal forecast with the same planner, and Timestral with the same planner. Evaluate Mistral separately on cases where a dated constraint changes what can be done. Compare it with a fixed policy given the same fact in structured form.
4. **Compare scenarios fairly.** Run all actions on the same initial state and arrival path. Use matched draws if sampling futures. If building scenarios from historical residual blocks, use only errors resolved by the forecast cutoff. Report both the chosen-action result and the loss of inaction on each scenario.
5. **Record and revisit decisions.** Store forecast issuance, alternatives, proposed action, reviewer choice and later observed or simulated outcomes. Preserve an override as its own event. Recompute when a material fact arrives, for example when slot 5 becomes unavailable. Rank pending proposals by review urgency and estimated loss of waiting once there is more than one decision to review.

The demo can show three rows from one snapshot, a constraint that removes one option, and the recomputed proposal awaiting approval. A second example where the current plan stays cheapest helps show whether the system can refrain from intervening.

## Where the other ideas fit

| Idea from the shared notes | Place in our shortlist |
| --- | --- |
| FutureTwin | I09, the comparison workflow for a chosen domain. CapacityGuard is the first proposed implementation. |
| PreMortem AI | I01 extension. Limit the first version to a modeled bottleneck and label the dependency rule. Cascading failure prediction needs a topology, propagation rules and event evidence. |
| GridPilot and CloudShift | I03 variants. Start with one flexible workload. Battery dispatch needs state of charge and efficiency. Price and emissions objectives need data with appropriate timing and units. |
| WasteZero and SupplyShield | I02 and I06 variants. Add alternatives such as another supplier or a smaller production run if data supports availability, lead times and spoilage. |
| CityPulse | I04 and I08 variants. Station relocation needs historical station state, while aggregate volumes can support a simpler service-capacity exercise. |
| WaterGuard | Reserve idea. A flow anomaly is a signal to investigate. Intervention scoring needs network state and validated hydraulic dynamics. |
| FlowMD | Reserve idea for simulated nonclinical resource planning. Patient-flow data, service assumptions and clinical boundaries make it a higher-effort first build. |

**Project selection.** Use FutureTwin to make the decision comparison visible. Choose CapacityGuard if we can identify incoming work and justify how service capacity changes. FlexWindow is a strong fallback because one flexible job can be compared under explicit scheduling constraints. The choice remains open until we inspect the organizer data or a suitable public sample. [Project shortlist](03-project-shortlist.md) · [Evaluation protocol](05-evaluation.md)
