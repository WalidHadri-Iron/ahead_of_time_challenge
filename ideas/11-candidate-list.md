# Candidate list before we lock the project

Written 4 December 2026, the day before the event. We picked FlexWindow on 3 December
([D07](decision-log.md)). Before Saturday we reopened the choice:
- re-check the shortlist
- look for new ideas
- check what frontier labs and the sponsors are building and what they need

This file is the list; the team decides after reading it. The wider brainstorm, about
20 ideas grouped by the kind of decision, is in the [idea bank](12-idea-bank.md). Numbers marked **our
measurement** were computed by us; everything else is published or reported by others
(links at the end).

## What changed since 3 December

1. **Power limits AI labs, and flexible sites get on the grid faster.**
   - Google has 1 GW of demand response in its utility contracts, aimed at pausing or
     moving ML workloads when the grid is strained.
   - Emerald AI and NVIDIA cut a 256-GPU cluster's power by 25% for three hours, with
     every job inside its service level.
   - In France, the regulator (CRE) asked RTE and Enedis in January to use more demand
     flexibility. Data centres can now get grid connections that ramp up over five to
     ten years.
2. **Mistral now runs data centres in France.** About 44 MW at Bruyères-le-Châtel,
   financed with $830M of debt, plus a planned 1.4 GW campus and 1 GW across Europe by
   2030.
3. **Electricity is expensive and volatile this autumn.** A European gas crisis and
   wind lulls pushed French day-ahead power to €334/MWh on 9 November, the highest since
   December 2022.
   - **Our measurement:** the French average from 15 October to 4 December is
     €207/MWh, against €58 for the same weeks of 2025.
   - The typical day's cheapest and dearest hours differ by €149/MWh.
4. **The sponsors now sell what we planned to build.**
   - On 5 November, Mistral Studio added managed agents, workflows that pause for a
     person's approval, traces and evaluations.
   - ClickHouse has owned Langfuse since January. It publishes an "Agentic Data Stack":
     LibreChat for chat, ClickHouse's MCP server for data, Langfuse for traces.
     LibreChat is a technology partner of this event.
   - In November, Langfuse launched an AI Gateway that logs model usage and cost.
5. **The money version of FlexWindow passed a first check** (our measurement, under
   [I10](#i10-gridflex-flexwindow-for-ai-compute)). Tomorrow's prices are published
   around 13:00 the day before, so a forecast only matters after that. For jobs that can
   wait several days, Timestral still saves €10–15/MWh on top of the published prices.

The event page is unchanged: theme "forecast, then prescribe", the four required tools,
traces, one backtest on unseen data, human approval. It still gives no judging criteria
and no rule on code written before the event.

## What frontier labs and our sponsors need

| Need | Evidence | What a one-day project can do |
| --- | --- | --- |
| Power, and a faster grid connection | Google's 1 GW of demand response; the Emerald AI and NVIDIA trials; the CRE's call for flexibility; Mistral's 44 MW site and 1.4 GW plan | Forecast price and grid stress, then move or pause flexible training with a plan a person approves |
| Enough GPUs for serving | Inference is about two-thirds of AI compute in 2026 (a Deloitte estimate, reported second-hand). NVIDIA's Dynamo docs say autoscalers must predict demand, not react to it. Microsoft's SageServe saved up to 25% of GPU-hours using traffic forecasts | Forecast request demand and plan GPU capacity before the peak |
| Control of AI spend | FinOps practitioners now forecast token costs as a budget line; Langfuse's gateway records cost per call | Forecast spend from traces and propose caps or cheaper models |
| Agents people trust | Mistral Studio's approvals, traces and evaluations; enterprise surveys say governance and narrow tasks decide what reaches production | A narrow agent that takes every number from tools, waits for approval and is evaluated in Langfuse |

Mistral markets Timestral for sensor and monitoring data used in capacity planning,
energy, supply chains, risk and maintenance.

## What Mistral and ClickHouse work on with their clients

Taken from Mistral's 42 customer stories, ClickHouse's use-case page and press releases.
What each client does is as the companies themselves describe it.

**Mistral**

| Topic | Clients and what they do |
| --- | --- |
| Industry and engineering (its biggest push in 2026) | Bought Emmi AI in May for physics simulation (fluid flow, heat, material stress). Clients: BMW (engineering simulation), Airbus, ASML, Stellantis, Ericsson (telecom networks). Listed use cases include reading plant diagrams and monitoring industrial sites |
| Energy and utilities | EDF: models for nuclear terminology, regulations and safety (May 2026). TotalEnergies: reservoir exploration and a joint lab. Veolia: assistants that help staff run water, waste and energy plants. Mistral's energy page lists R&D, engineering and construction, operations and maintenance, supply chain, and trading and markets |
| Transport and logistics | CMA CGM: €100M over five years. Its MAIA agent platform for about 80,000 staff answers shipment-tracking requests and handles claims, passing hard cases to people. Also SNCF |
| Banking and insurance | BNP Paribas, HSBC, AXA, Belfius, Ardian (due diligence), Groupe Mutuel; identity checks for new customers |
| Defence and public sector | The French and Singapore defence ministries (decision support), France Travail, Luxembourg, the European Patent Office |
| Software partners | SAP, Snowflake (questions in plain language turned into SQL), Accenture, Microsoft, Capgemini |

What the deals have in common:
- clients keep their data on their own infrastructure
- Mistral's engineers work on site to adapt the models
- agents work alongside people instead of acting alone

None of the 42 stories is about forecasting. Timestral is seven weeks old.

**ClickHouse, with Langfuse**

| Topic | Clients |
| --- | --- |
| Observability: logs, metrics, traces | Uber, eBay, Sony, Shopee, Tekion, Anthropic, Canva. Its ClickStack product competes with Datadog |
| AI and LLM observability | Langfuse (Merck, SumUp, Accor, Khan Academy); LangChain's LangSmith also runs on ClickHouse |
| Real-time analytics inside products | Cloudflare, Vimeo, Contentsquare, Instacart, Plausible |
| Security and fraud | Cloudflare, Harvey, Darwinium, QuickCheck, IBM QRadar |
| Usage-based billing and cost | OpenMeter, Lago, Lyft |
| Agents that analyse data | The Agentic Data Stack, and agents launched at its May 2026 conference. ClickHouse credits AI demand for 1,000+ new customers in early 2026 (4,000+ in total) |

ClickHouse also lists energy and automotive among the industries it serves.

**What this means for the list**
- **Energy is where both sponsors' client work meets data we can use.**
  - Mistral sells to EDF, TotalEnergies and Veolia, and names operations and trading
    as energy use cases. ClickHouse lists energy as an industry.
  - GridFlex fits, and its planner works for any load that can wait. Veolia-type
    plants are an example: water pumping and cold storage are the same planner with
    a different list of jobs.
  - BatteryDesk fits Mistral's "trading and markets" use case.
- **Observability is ClickHouse's main business,** and Timestral is marketed for
  monitoring data. InferenceAhead speaks to that, but it still lacks real data from
  after Timestral's release in which the effect of each action is known.
- **Mistral has no forecasting story yet.** Mistral could reuse a working Timestral
  example from one of its client sectors with its own clients, which favours an
  energy project.
- **Logistics, banking and defence** matter a lot to Mistral. We have no public data
  ready for a forecast-then-act backtest there; we did not search in depth.

## The list

The columns are our own criteria; the organizers publish none.

- **Real outcomes after 15 Oct:** the backtest can score decisions on real data from
  after Timestral's release.
- **Value measured on reality:** the saving is computed on what actually happened, not
  on a simulator we wrote.
- **Needs a forecast:** a published number or a simple rule would not do as well.
- **Fits labs and sponsors:** it answers a need in the table above.
- **Ready by 17:30:** buildable during Saturday's hacking hours, given what we have.
- **Few rivals:** our guess at how few other teams will build something similar.

✓ strong · ~ partial · ✗ weak · ? not checked

| ID | Idea | Real outcomes after 15 Oct | Value measured on reality | Needs a forecast | Fits labs and sponsors | Ready by 17:30 | Few rivals |
| --- | --- | --- | --- | --- | --- | --- | --- |
| I10 | **GridFlex:** FlexWindow for AI compute (price and carbon, site power limit) | ✓ | ✓ € and gCO₂ | ✓ for jobs that can wait days (measured) | ✓ | ✓ 3–4 h on our kit | ~ |
| I03 | FlexWindow as built (carbon only) | ✓ | ✓ gCO₂ only | ✓ | ~ carbon alone is worth little | ✓ done | ~ |
| I11 | **InferenceAhead:** GPU capacity for LLM serving | ~ only a web-traffic stand-in | ✗ needs a capacity simulator | ✓ | ✓ | ✗ new data, simulator, planner | ~ |
| I13 | **BatteryDesk:** battery bids on day-ahead prices | ✓ | ✓ € | ✓ bids go in before prices exist | ~ Mistral's energy trading clients, not AI labs | ~ new planner | ~ |
| I12 | **TokenPilot:** forecast agent spend, propose caps and cheaper models | ✗ no public spend history | ✗ | ~ | ✓ | ~ | ✗ |
| I14 | **ForecastDesk:** ask any ClickHouse table what comes next | depends on the data | ✗ no decision of its own | ✓ | ✓ | ~ starter kit not seen yet | ✗ |
| I15 | **WorksWindow:** schedule roadworks in low-traffic hours (Paris counters) | ? | ✓ vehicles affected | ✓ | ✗ | ✓ same planner | ✓ |
| I02 | StockDesk (inventory) | ✗ data from 2009–2016 | ✗ simulator | ✓ | ✗ | ~ | ✗ |
| I08 | EventCapacity (bike demand) | ✗ | ✗ | ✓ | ✗ | ✓ | ~ |

### I10 GridFlex: FlexWindow for AI compute

- **Customer:** the energy or capacity manager of a GPU cloud, a supercomputing centre
  or an AI lab. Their customer, the ML engineer, types the request in the demo.
- **Forecast:** French day-ahead prices for the hours not yet published, and RTE carbon
  intensity, both with quantiles.
- **Decision:** when each training job in the queue runs, given its deadline, the
  site's power limit, and that a job can pause at a checkpoint. Later: a plan to cut
  load when the grid asks.
- **The agent's job:**
  - turns "fine-tune by Monday 08:00, not during Saturday's demo" into constraints
  - compares options and chooses between the expected-best and the cautious plan
  - explains the choice and investigates with SQL
- **Data:**
  - prices from the Energy-Charts API (Bundesnetzagentur | SMARD, CC BY 4.0, no key
    needed; checked today)
  - RTE carbon data, already loaded
  - jobs come from declared templates; only the prices and carbon they are scored on
    are real
- **Why now:** Google, Emerald AI with NVIDIA, and the French regulator all push for
  flexible AI sites. The gas crisis makes the dearest hours about twice the price of
  the cheapest.
- **Build:** a price loader, a planner input that joins published prices with the
  forecast, and a site power limit shared by several jobs (game plan item 6). About 3–4
  hours.
- **Risks:**
  - a crisis autumn is not a normal year, so we quote €/MWh, not annual savings
  - 41 decision days with overlapping windows, so the days are not independent
  - the job queue is declared, not observed
  - grid fees and capacity costs are not modelled

**Price check (our measurement).** We ran 41 decision days, 16 Oct to 30 Nov 2026,
with Timestral-28M. The decision is made at 17:00. Prices up to midnight tomorrow are
already published; later hours come from a forecast. Each figure is the average
realized French day-ahead price over the hours the policy chose, in €/MWh, so lower is
better.

| Policy | 4 h job, 4-day window | 12 h job in up to 3 runs, 4-day window |
| --- | ---: | ---: |
| Run now | 270.6 | 216.3 |
| 01:00 habit | 169.7 | 195.1 |
| Cheapest published hours only | 148.9 | 168.6 |
| Published, then "same as yesterday" | 157.9 | 163.2 |
| **Published, then Timestral** | **139.1** | **153.9** |
| Perfect foresight | 111.1 | 122.7 |

What the table shows:

- **The 12-hour job:** Timestral beats the published-only plan on 61% of days and
  loses on 34%. It captures 67% of the possible saving, against 51% for the published
  prices alone and 23% for the 01:00 habit.
- **Short windows:** with 40 hours to finish, the published prices alone already get
  92% of the possible saving.
- **What this means for GridFlex:** it must target jobs that can wait several days,
  and we should say so ourselves.
- **In euros:** for a 1 MW, 12-hour job, 21% less than the habit is about €490 per
  run at this autumn's prices.

Reproduce with `uv run python ideas/experiments/price_gate.py`.

### I11 InferenceAhead: GPU capacity for LLM serving

- **Customer:** the inference platform team of a model provider.
- **Forecast:** requests or tokens per hour, per model.
- **Decision:** how many GPU replicas to reserve or start before the peak, and which
  batch jobs to push back. Starting a replica takes minutes; reserving GPUs takes hours.
- **Data:**
  - BurstGPT: 10.3M real Azure OpenAI requests over 213 days, recorded before
    Timestral existed
  - Wikimedia hourly page views: live web traffic after 15 October (checked today,
    data to 4 December)
- **Why consider it:** it is the most "frontier lab" problem on the list.
- **Risks:**
  - its saving depends on a simulator we would write (throughput per GPU, start-up
    time, latency target); CapacityGuard failed its gate for the same reason
  - the only post-release series is a stand-in, not LLM traffic
- **Build:** most of Saturday.

### I13 BatteryDesk: battery bids on day-ahead prices

- **Customer:** the owner of a battery, including a data centre's backup batteries,
  selling into the day-ahead market.
- **Forecast:** tomorrow's prices, before the noon auction.
- **Decision:** the charge and discharge plan, submitted as bids after a person
  approves.
- **Strengths:** savings in € on real prices, and the forecast is clearly needed.
- **Risks:**
  - it can read as a trading bot
  - the link to AI labs is weak
  - it needs a new planner that tracks the battery's charge: about 2–3 hours

### I12 TokenPilot and I14 ForecastDesk: better as features

- **TokenPilot** fits the sponsors best: Langfuse's gateway records cost, and the data
  sits in ClickHouse. But there is no real spend history to backtest on, so the
  backtest would rest on invented data. **As a feature:** show each proposal's model
  cost from Langfuse.
- **ForecastDesk** is where the starter kit points every team: forecasting from SQL,
  plus chat. **As a feature:** expose our tools through an MCP server so LibreChat (an
  event partner) can drive them. Compare the starter kit's SQL forecast with ours.

### What happened to the 1 December shortlist

| Earlier idea | Now |
| --- | --- |
| I01 CapacityGuard | Replaced by I11 (same decision, clearer data) |
| I03 FlexWindow | Becomes I10; the carbon-only version is the fallback |
| I04 StationReady | Dropped: no historical station archive |
| I05 ForecastRepair | A feature of any project |
| I06 FreshBatch | Dropped: no data that records perishability or waste |
| I07 MaintenanceWindow | Dropped: no failure labels |
| I09 FutureTwin | Already in the app as the option comparison |
| I02 StockDesk, I08 EventCapacity | Fallbacks if organizer datasets are required |

## Recommendation

**I10 GridFlex.**
- It keeps the whole tested kit.
- It turns the result into euros on real data from after Timestral's release.
- It addresses power, the limit frontier labs (Mistral included) face.
- It is honest about where the forecast earns its place.

Pitch: *"Tomorrow's prices are public; the day after's aren't. Training can wait a few
days. GridFlex decides when, and a person approves."*

**Choose I11 instead** only if the team prefers a pure AI-infrastructure story and
accepts that its saving rests on a simulator.

**What would change this:**
- the organizers require their own datasets: then I02 or I08, on the same engine
- the mentors' brief rewards something we have not seen
- the price check fails on days after 3 December

## Questions for the team

1. GridFlex, InferenceAhead, or something else?
2. If GridFlex: lead with €, with carbon as a second column, or combine both into one
   score?
3. Add the LibreChat and MCP front end, or keep our Streamlit app as the only screen?

## Sources

- Event: [Ahead of Time event page](https://luma.com/clickh-mistral-hack-paris)
- Sponsors' client work:
  [Mistral customer stories](https://mistral.ai/customers),
  [Mistral for energy](https://mistral.ai/industry/energy/),
  [EDF partnership](https://www.edf.fr/en/the-edf-group/dedicated-sections/journalists/all-press-releases/edf-and-mistral-sign-a-partnership-agreement-for-ai-serving-nuclear-power-and-digital-sovereignty),
  [CMA CGM and MAIA](https://www.cmacgm-group.com/en/news-media/ai-now-summit-ai-deployment-across-cma-cgm-group-operations),
  [Emmi AI acquisition](https://mistral.ai/news/accelerate-ai-native-industry/),
  [ClickHouse use cases](https://clickhouse.com/customer-stories),
  [ClickHouse at 4,000 customers](https://clickhouse.com/blog/clickhouse-tops-250m-arr-and-4000-customers),
  [Langfuse customers](https://langfuse.com/customers)
- Google demand response:
  [1 GW milestone](https://blog.google/innovation-and-ai/infrastructure-and-cloud/global-network/demand-response-data-center-milestone/),
  [first ML-workload agreements](https://blog.google/inside-google/infrastructure/how-were-making-data-centers-more-flexible-to-benefit-power-grids/)
- Emerald AI and NVIDIA:
  [Phoenix trial preprint](https://arxiv.org/abs/2507.00909),
  [NVIDIA case study](https://www.nvidia.com/en-us/case-studies/emerald-ai/)
- [Power-flexible AI data centres](https://arxiv.org/abs/2606.25098) (preprint, 130 kW
  GPU cluster)
- France:
  [CRE smart-grid report, January 2026](https://www.cre.fr/fileadmin/Documents/Communiques_de_presse/2026/260106_CP_CRE_Rapport_reseaux_intelligents.pdf),
  [CMS on data-centre grid connections](https://cms.law/en/fra/news-information/data-centers-raccordement-aux-reseaux-electriques-et-efficacite-energetique)
- Mistral data centres:
  [$830M for the Paris-area site](https://siliconangle.com/2026/03/30/llm-developer-mistral-ai-raises-830m-debt-financing-add-data-center-capacity/),
  [1 GW target](https://www.eweek.com/news/mistral-ai-regional-endpoints-1gw-compute-emea-france/)
- Autumn 2026 prices:
  [France pays more than Germany](https://www.intellinews.com/france-pays-more-than-germany-for-power-despite-its-nuclear-fleet-as-europe-s-gas-crisis-bites-489311),
  [prices above €600 as wind slumps](https://businessmirror.com.ph/2026/11/09/european-power-prices-shoot-above-e600-as-wind-generation-slumps/)
- Mistral products:
  [Studio managed agents and workflows](https://letsdatascience.com/news/mistral-expands-studio-with-managed-agents-workflows-and-app-2bc33868),
  [Studio observability docs](https://docs.mistral.ai/studio/observability),
  [Timestral](https://mistral.ai/news/timestral/)
- ClickHouse and Langfuse:
  [Langfuse acquisition](https://clickhouse.com/blog/clickhouse-acquires-langfuse-open-source-llm-observability),
  [Agentic Data Stack](https://clickhouse.com/blog/the-agentic-data-stack),
  [Langfuse AI Gateway](https://clickhouse.com/blog/langfuse-ai-gateway)
- Serving capacity:
  [inference share of compute](https://agentmarketcap.ai/blog/2026/04/17/ai-inference-overtakes-training-two-thirds-2026-compute)
  (secondary),
  [NVIDIA Dynamo planner](https://docs.nvidia.com/dynamo/v1.0.1/components/planner),
  [SageServe](https://arxiv.org/abs/2502.14617),
  [BurstGPT](https://github.com/HPMLL/BurstGPT)
- AI spend and agents in production:
  [FinOps Foundation on forecasting AI costs](https://www.finops.org/wg/how-to-forecast-ai-services-costs-in-cloud),
  [Salesforce agent trends 2026](https://www.salesforce.com/blog/ai-agent-trends-2026/)
- Data APIs: [Energy-Charts](https://api.energy-charts.info/),
  [Wikimedia page views](https://wikimedia.org/api/rest_v1/)
