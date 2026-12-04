# Local forecast and capacity pilot

Run on 1 December 2026 with the existing CPU environment. This numerical pilot
tests a forecasting-to-decision method; it does not evaluate an LLM agent,
ClickHouse access, Langfuse ingestion or an actual operating intervention.

## Question and protocol

Can a forecast with worse point error still support a better decision when
underprovisioning is more expensive than overprovisioning?

Use the [UCI Bike Sharing daily counts](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset),
attributed to Hadi Fanaee-T and shared under CC BY 4.0. The archive has 731 daily
rows; the experiment holds out its final 56 days, from **6 November through
31 December 2012**, in eight disjoint seven-day windows. Each forecast receives
the preceding 365 daily counts only. No weather or future count components
are used. Each subsequent window can use observations that have resolved by then.

The model is cached `mistralai/Timestral-5M`, revision
`bdd20cfc15a3fea0e4cb5ccef37f8d3ca7aa335f`, running on CPU with four PyTorch
threads. The script checks the archive SHA256 and records package versions.

## Declared decision model

For each day, select nonnegative integer service capacity independently:

```text
loss = 4 × units below observed count + 1 × unused capacity units
```

Those coefficients are **synthetic penalty weights**, not rental-system costs.
There are no stock transitions, lead times, hard capacity ceiling or action
feedback. Observed rentals are used as the demand proxy; unfulfilled demand is
not observed. This is not a station-inventory or bike-relocation model.

For the assumed loss, the optimal unconstrained forecast quantile is p80.
Compare a weekly seasonal naive prediction, that baseline shifted by the p80
of its last 56 resolved historical weekly errors, Timestral p50, and Timestral p80.
All capacities are clipped nonnegative and rounded upward.

## Observed results

| Method | MAE of selected capacity | Total simulated penalty | Fraction of actuals at or below capacity |
| --- | ---: | ---: | ---: |
| Weekly naive | 1,412.86 | 165,595 | 57.14% |
| Weekly naive with historical p80 correction | 1,950.95 | 152,318 | 78.57% |
| Timestral p50 | 1,122.77 | 99,937 | 57.14% |
| Timestral p80 | 1,602.82 | 93,688 | 94.64% |

Timestral p80 has **6.25% lower total penalty than Timestral p50** and **38.49%
lower than the uncertainty-adjusted weekly baseline** on this slice. Its MAE is
worse than p50. It beats p50 in only **four of eight windows**, with substantial
losses during some late holiday windows.

The p80 capacity covers 53 of 56 observations, above the nominal 80%. The model's
p10–p90 interval covers 73.21%, below the nominal 80%. These are different
diagnostics: one is a one-sided quantile check after capacity rounding; the other
is two-sided predictive-interval coverage. Neither supports a general calibration
claim from this small seasonal slice.

Per-forecast CPU calls took approximately 7–21 milliseconds in the recorded run.
That excludes model loading, download, agent calls, database access and UI work,
and is not an end-to-end performance benchmark.

## What this establishes and what remains open

It illustrates that optimizing MAE and optimizing an asymmetric action loss can
favor different outputs. It supports keeping decision metrics, a probabilistic
baseline and per-window diagnostics in our project.

It does not establish a general percentage improvement, actual savings, an agent
advantage, causality, or absence from model pretraining. This historical slice has
already been inspected and cannot serve as our untouched final test. Eight nearby
windows do not establish population-level superiority.

Next, choose a real task and costs; use separate development/calibration/test
periods; test context and regime changes; and measure the agent's contribution
against the same numerical core.

## Reproduce and inspect

```bash
uv run python ideas/experiments/forecast_pilot.py --download
```

- [Experiment code](../experiments/forecast_pilot.py)
- [Machine-readable protocol and results](pilot_results.json)
- [Predictions and per-observation penalties](pilot_predictions.csv)
- [Dataset access checks](data_access_checks.json)
- [Repeat verification](verification.json): all 224 predictions and the four
  method summaries reproduced exactly with the pinned model and dataset;
  penalties were also independently recomputed from the saved rows.
