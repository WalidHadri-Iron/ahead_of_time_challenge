# Dataset options and what they support

Access checks were made on 1 December 2026. A reachable endpoint establishes
access, not completeness, stable availability, time-valid features or fitness
for our action simulator. Keep source attribution and the terms accompanying
each dataset. The local API checks are in
[data_access_checks.json](evidence/data_access_checks.json).

## Practical options

| Source | Available evidence | Access and terms | Useful for | Important limit |
| --- | --- | --- | --- | --- |
| [UCI Bike Sharing](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset) | Daily/hourly observed rental counts for 2011–2012 | Approximately 280 KB archive downloaded and checked; CC BY 4.0 | Fast real-data forecasting and a declared capacity proxy | Aggregate rentals; no station inventory, unfulfilled demand or resource costs |
| [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) | Transaction dates, product codes, quantities, prices and cancellations | Source lists a 43.5 MB workbook; CC BY 4.0 shown by UCI | Product-level sales forecasting | Sales censoring, returns and irregular demand; no purchasing state or lead times |
| [Datadog BOOM](https://huggingface.co/datasets/Datadog/BOOM) | Multivariate observability metric series | File listing checked; one candidate shard is about 11.4 MB; Apache 2.0 on dataset card | Telemetry forecasting and robustness | Source says pre-production environments; anonymous metrics require semantic inspection |
| [Azure VM trace v2](https://github.com/Azure/AzurePublicDataset/blob/master/AzurePublicDatasetV2.md) | Five-minute VM CPU readings and VM metadata | Producer documents 156 GB compressed; inspect repository terms and a small shard first | Capacity-research alternative | High download/preprocessing burden; utilization depends on provisioned capacity |
| [RTE consolidated éCO2mix](https://odre.opendatasoft.com/explore/dataset/eco2mix-national-cons-def/information/) | Consumption, generation, forecasts and grid-related variables | API sample checked; metadata says Licence Ouverte v2.0 | French grid forecasting and declared workload scheduling | Different data intervals, later revisions and forecast-vintage questions |
| [UCI Electricity Load Diagrams](https://archive.ics.uci.edu/dataset/321/electricityloaddiagrams20112014) | Fifteen-minute consumption for 370 clients | Producer lists roughly 249 MB compressed; CC BY 4.0 | Building-load alternative | kW versus kWh conversion, zero padding and encoded daylight-saving adjustments |
| [Citi Bike](https://citibikenyc-marketing.lyft.net/system-data) | Downloadable trip histories and a current GBFS feed | Public producer links; custom [data use policy](https://citibikenyc.com/data-sharing-policy) | Station departure/arrival forecasts | Trips omit unserved demand and do not reconstruct exact inventory or service transfers |
| [Paris Vélib availability](https://opendata.paris.fr/explore/dataset/velib-disponibilite-en-temps-reel/information/) | Current station bikes, docks and timestamps | API sample checked; metadata says ODbL | Live station status or context | A current feed is not a historical archive |

Dataset sizes above are producer descriptions or our inspected files, not a
promise about the size of every export. Full BOOM, Azure, electricity and Citi
Bike datasets were not downloaded for this research.

## Reproduce the small local pilot

From the project root:

```bash
uv run python ideas/experiments/forecast_pilot.py --download
```

This downloads only the small UCI archive if absent; model loading uses a pinned,
already cached Timestral-5M revision. It uses no cloud model API. After caching
the dataset, the experiment can be rerun with:

```bash
HF_HUB_OFFLINE=1 uv run python ideas/experiments/forecast_pilot.py
```

The archive checksum and model revision are pinned in the experiment. A changed
archive makes it stop for inspection. Keep the downloaded ZIP under ignored
`data/`, and preserve the summary and prediction outputs under `ideas/evidence/`.

## Important feature traps

**UCI bikes:** `cnt` is the total, while `casual` and `registered` are its
components. Supplying their future values while predicting `cnt` reveals the
answer. The pilot uses only past `cnt`. Observed future weather is also not a
weather forecast available at the cutoff. The daily file is continuous; an
hourly series needs its own frequency validation.

**Retail:** separate cancellation/return records from demand according to a
declared policy. Do not select the best-behaved products using the final test
period. Days with no transactions require interpretation; absence of a sale
does not identify whether the product was available.

**Telemetry:** inspect units, sampling frequency, missingness and semantic
identity. A CPU limit is a configured allowance, not consumed CPU; request
completions can be limited by existing capacity. Neither automatically measures
latent incoming work. BOOM's anonymous arrays cannot support invented deployment
events or runbook claims.

**RTE:** its information page distinguishes quarter-hour forecast values and
half-hour realized measures. It also distinguishes consolidated and definitive
data. Check the actual chosen period and fields; handle nulls at the native
frequency before resampling. A dataset downloaded today may contain historical
revisions unavailable at the original decision time.

**Electricity:** the UCI description identifies kW values at 15-minute intervals,
zeros before clients entered the panel, and special handling of clock-change
hours. Do not interpret every zero as a physical outage or divide/multiply by
four without checking whether the value is power or energy.

**Mobility:** distinguish realized trips from requested trips. Without inventory
and censored-demand information, a replay can evaluate the declared simulator,
not establish the causal impact of a real relocation plan.

## A data acceptance gate

For any chosen source, save a compact manifest containing URL, retrieval time,
license, file hash or dataset revision, relevant schema, units, frequency,
availability/publication times and preprocessing choices. Then verify:

- The target has a clear meaning and enough usable history.
- The action can be evaluated with observed outcomes or an explicitly declared simulator.
- Required context existed at each forecast cutoff.
- Development and final periods can be separated before selecting the model.
- A baseline can be run on the exact same slice.

If the organizer supplies a suitable dataset, prefer its operational context and
clarified evaluation rules over assembling several unrelated public sources.
