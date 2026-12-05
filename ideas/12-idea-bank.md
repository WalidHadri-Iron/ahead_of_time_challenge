# Idea bank: what a forecasting model plus agents can build

Written 4 December 2026 for the team. This is the wide list. The scored shortlist and
the recommendation are in the [candidate list](11-candidate-list.md).

## The building blocks

- **Timestral** forecasts what comes next as a range (21 quantiles), not a single
  number. It accepts future inputs we already know, such as the calendar or a weather
  forecast, and it runs on a laptop CPU.
- **The agent** does what the forecast cannot:
  - turns a request in plain language into constraints
  - finds context the numbers don't show: events, outages, deadlines
  - decides how much risk to take, by planning on the middle of the range or a
    cautious edge
  - calls an exact planner, explains the result, asks a person to approve, acts, and
    later checks what actually happened
- **ClickHouse** keeps history, forecasts, decisions and outcomes in one place, and
  the agent queries it with SQL.
- **Langfuse** traces every run and scores the agent's behaviour.

Lesson from our research: numbers come from the model and the planner. The agent earns
its place through constraints, context, risk choice and explanation
([README lesson 2](README.md#the-strongest-lessons)).

## Six things an agent can do with a forecast

| Decision | The question | What the forecast gives | The agent's part |
| --- | --- | --- | --- |
| **When** | When should this run? | Cost or risk for each future hour | Turns deadlines and exceptions into constraints, picks the window |
| **How much** | How much should we prepare? | A range of likely demand | Picks a point in the range from the cost of too much versus too little |
| **Where** | Where should it go? | A forecast for each site or region | Moves work or capacity within limits |
| **Early warning** | Will we cross a limit? | The chance of crossing it, and when | Prepares the response before it happens; asks approval |
| **Commit** | What should we bid, buy or sign? | The spread of possible outcomes | Proposes a commitment with its risk; a person signs |
| **Investigate** | Is this normal? | The expected range | When reality leaves the range, investigates with SQL and proposes a fix |

## The ideas

"Live public data" means a feed with data after Timestral's 15 October release, needed
for the event's backtest. ✓ checked today with real data up to this week · ~ partial,
or only a stand-in · ✗ none found. "Action" is what happens after a person approves.
For the backtest it is simulated.

### When

| Idea | Forecast | Decision and action | For whom | Live public data |
| --- | --- | --- | --- | --- |
| **GridFlex**: AI training on cheap, clean hours | French day-ahead price, carbon | Hours for each job under the site's power limit → job scheduler start times | GPU clouds, AI labs, Mistral's own sites | ✓ backtested ([I10](11-candidate-list.md#i10-gridflex-flexwindow-for-ai-compute)) |
| **PlantFlex**: water pumping and cold storage | Price; water or cooling demand | Pump schedule that keeps tanks within limits → plant setpoints | Utilities like Veolia (a Mistral client) | ✓ prices; tank behaviour declared |
| **Depot charging** for electric buses and vans | Price, carbon | Charging plan per vehicle before its departure → charger schedule | Logistics fleets (CEVA, part of CMA CGM) | ✓ prices; fleet declared |
| **WorksWindow**: roadworks in quiet hours | Hourly traffic per Paris counter | Which nights to close a lane → work order | City, utilities | ✓ Paris traffic counters, hourly to 3 Dec |
| **Release window**: risky changes at low traffic | Hourly traffic | When to deploy or migrate → change ticket | ClickHouse's monitoring clients | ~ Wikipedia page views as a stand-in |

### How much

| Idea | Forecast | Decision and action | For whom | Live public data |
| --- | --- | --- | --- | --- |
| **InferenceAhead**: GPUs for LLM serving | Requests per hour | Replicas to reserve or start → capacity request | AI labs, ClickHouse's monitoring clients | ~ stand-in only |
| **Crew staffing** for incoming requests | Requests per day by type, with a temperature forecast as input | Staff per shift → roster. Example: inspectors for heating complaints in a cold spell | Contact centres (CMA CGM's tracking agents, banks, France Travail), cities | ✓ New York 311 requests, 2020 to 3 Dec (as a stand-in) |
| **Energy purchase**: how much to buy the day before | A site's or a supplier's consumption | Volume bought day-ahead versus later at balancing prices → purchase order | Suppliers and big consumers (EDF, TotalEnergies) | ~ RTE national load ✓; balancing prices not checked |
| StockDesk: replenishment | Sales | Order quantity | Retail | ✗ only old datasets |

### Where

| Idea | Forecast | Decision and action | For whom | Live public data |
| --- | --- | --- | --- | --- |
| **Where and when to run compute** across Europe | Price and carbon per country | Region and hours per job → placement | GPU clouds and model providers with several regions | ✓ the same price feed covers every EU price zone (France and Germany checked) |
| StationReady: bike rebalancing | Departures per station | Bike moves | Bike-share operators | ✗ no history archive |

### Early warning

| Idea | Forecast | Decision and action | For whom | Live public data |
| --- | --- | --- | --- | --- |
| **Grid-stress alert** for a site | French consumption peak | Agreed load-cut plan, approved before the peak → curtailment | Data centres, industry; RTE flexibility | ✓ RTE consumption |
| **River-flow alert** for a water utility | River flow | When to switch water intake or move pumps → crew order | Utilities like Veolia | ✓ Hub'Eau real-time flows, to 4 Dec |
| SLO breach: a service about to miss its target | Service metrics | Scale up or roll back first → change ticket | ClickHouse's monitoring clients | ✗ no live real service data |
| TokenPilot: AI spend about to exceed its budget | Token spend | Caps or a cheaper model → gateway rule | Langfuse gateway users | ✗ |

### Commit

| Idea | Forecast | Decision and action | For whom | Live public data |
| --- | --- | --- | --- | --- |
| **BatteryDesk**: battery bids | Prices, before the noon auction | Charge and discharge bids → bid file | Energy trading (on Mistral's energy page) | ✓ |
| Fleet fuel buying | Diesel price per station | When and where trucks refuel → fuel plan | Logistics fleets | ~ live feed ✓; history not checked |
| Cloud commitments | Usage | Reserved versus on-demand capacity → purchase | ClickHouse's usage-billing clients | ✗ |

### Investigate

| Idea | Forecast | Decision and action | For whom | Live public data |
| --- | --- | --- | --- | --- |
| **Anomaly triage** | Any metric's expected range | When reality leaves the range, the agent investigates in ClickHouse → proposed fix | ClickHouse's monitoring and security clients | depends on the metric |
| ForecastRepair | Our own forecast's errors | Test other context lengths or inputs on past windows → reviewed configuration change | Any project | n/a |

## When several agents make sense

Use several agents only when different owners with different goals share something
scarce. Example for GridFlex:
- each team's job agent states its deadline and how much the job matters
- a site agent holds the power limit and the prices
- they agree a schedule, and a person approves it

The exact planner still does the arithmetic; the agents gather priorities and settle
conflicts. Our research says extra agents must prove their value
([README lesson 3](README.md#the-strongest-lessons)), so measure them against a single
agent.

## A new input: weather forecasts as they were issued

Open-Meteo keeps archived weather forecasts exactly as they were published (checked:
20 November 2026 is available). Timestral can therefore use the wind and temperature
forecast for the coming days as a known input, without leaking what actually happened.
Prices and consumption depend heavily on wind and temperature, so this could improve
GridFlex, BatteryDesk and crew staffing. Not tested yet.

## Strongest ideas from the bank

The criteria are the same as in the candidate list: live data, value measured on what
actually happened, fit with the sponsors' clients, and buildable by Saturday.

1. **GridFlex**, with three extensions:
   - the grid-stress alert
   - several regions
   - jobs sharing the site's power limit, optionally negotiated by agents
2. **BatteryDesk**: euros on real prices, and the forecast is clearly needed.
3. **PlantFlex**: GridFlex's engine with a utility story (Veolia).
4. **Crew staffing on New York 311 data**: real and live. It stands in for contact
   centres such as CMA CGM's; the cost of too many or too few staff must be declared.
5. **River-flow alert**: real and live data, but its decision value is harder to
   measure.

They share one engine: forecast, constrained plan, then a backtest on what really
happened. Our recommendation is to build one of them completely and name the others
in the closing line of the pitch.

## Sources for the data checks (4 December 2026)

- [Energy-Charts prices](https://api.energy-charts.info/)
- [RTE éCO2mix via ODRE](https://odre.opendatasoft.com/explore/dataset/eco2mix-national-tr/)
- [Paris bike counters](https://opendata.paris.fr/explore/dataset/comptage-velo-donnees-compteurs/)
- [Paris traffic counters](https://opendata.paris.fr/explore/dataset/comptages-routiers-permanents/)
- [NYC 311 service requests](https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9)
- [Hub'Eau hydrometry](https://hubeau.eaufrance.fr/page/api-hydrometrie)
- [Open-Meteo historical forecasts](https://open-meteo.com/en/docs/historical-forecast-api)
- [French fuel prices](https://data.economie.gouv.fr/explore/dataset/prix-des-carburants-en-france-flux-instantane-v2/)
- [Wikimedia page views](https://wikimedia.org/api/rest_v1/)
