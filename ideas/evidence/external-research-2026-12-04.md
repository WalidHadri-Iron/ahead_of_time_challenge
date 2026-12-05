# **Forecast, then prescribe: what to build at the Mistral × ClickHouse hackathon**

Research date: 4 December 2026 · Paris · Build time: approximately 7 hours

## **1. The opportunity**

The most interesting project for this hackathon is not another forecasting dashboard. It is a **decision-making system that demonstrates, using previously unseen real-world data, that anticipating the future leads to better decisions than reacting to the present.**

The distinction matters:

- **Predictive AI:** Electricity demand will peak at 18:00.
- **Prescriptive AI:** Move these three flexible workloads to different time windows.
- **Agentic prescriptive AI:** Investigate the workloads, understand their deadlines and dependencies, assess forecast uncertainty, compare alternative schedules, explain the trade-offs and request approval for a specific action.
- **Evidence of value:** Replay November 2026 and calculate what the proposed decisions would have achieved using actual observed outcomes.

That final step is particularly important. Many hackathon projects can demonstrate an impressive agent interface. Far fewer can demonstrate that their agent would have made a measurably better decision.

### **Verified event and technology facts**

I checked the official [hackathon event page](https://luma.com/clickh-mistral-hack-paris?utm_source=chatgpt.com) and Mistral's model announcements.

| Fact                                                         | Verification                     |
| ------------------------------------------------------------ | -------------------------------- |
| Hacking from 10:30 to 17:30                                  | Confirmed by organizers          |
| Timestral, Mistral Large 4, ClickHouse and Langfuse required | Confirmed                        |
| Human approval before external action                        | Confirmed                        |
| Backtest on unseen data required                             | Confirmed                        |
| Starter kit, datasets and API credits                        | Confirmed                        |
| LibreChat technology partnership                             | Confirmed                        |
| Formal judging criteria                                      | Not found on official event page |
| Timestral release date                                       | 15 October 2026                  |
| Four model sizes                                             | 5M, 28M, 123M, 209M              |
| Probabilistic zero-shot forecasting and covariates           | Confirmed by Mistral             |
| CPU inference                                                | Confirmed by Mistral             |

Sources: official event listing and Mistral's 15 October 2026 release announcement. Model-performance claims are vendor-reported, not independently reproduced here.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://luma.com\&sz=32)

Luma+2



My interpretation of the event is that a successful project should make each sponsor's technology indispensable to the decision loop, rather than including any of them merely to satisfy the rules.

## **2. Frontier trends: where the industry is going**

There is already substantial evidence that this combination of technologies is becoming a distinct category of enterprise AI.

The most relevant development is the separation of numerical prediction from contextual reasoning and action.

### **What frontier labs and enterprises are actually building**

**Amazon — from forecasts to purchase orders**

11 September 2026 · AWS architecture publication

Amazon demonstrated an inventory workflow combining Chronos-2 probabilistic forecasting with agents that evaluate demand, determine order quantities, validate decisions and maintain an audit trail.

Relevance: almost exactly the architecture required by this hackathon.

[AWS technical article](https://aws.amazon.com/blogs/architecture/from-zero-shot-forecast-to-purchase-order-with-amazon-bedrock-agentcore/?utm_source=chatgpt.com)&#x20;

[image](https://www.google.com/s2/favicons?domain=https://aws.amazon.com\&sz=32)

AWS Architecture Blog



**Salesforce — agents that diagnose and repair forecasting systems**

17 November 2026 · Internal enterprise deployment, vendor-reported

Salesforce describes an internal agent that investigates forecasting drift, searches for business context, tests alternatives and submits proposed changes for human approval.

# **14%**

Reported reduction in backtest sMAPE error

# **100+**

Proposed forecasting fixes

One reported application avoided reserving approximately 100 TB of unnecessary storage capacity.

[Salesforce engineering article](https://www.salesforce.com/blog/self-evolving-data-science-agents/?utm_source=chatgpt.com)&#x20;

[image](https://www.google.com/s2/favicons?domain=https://www.salesforce.com\&sz=32)

Salesforce



**Google — forecasting agents connected to analytical databases**

2025–2026 · Google Cloud technical publications

Google describes a multi-agent forecasting system using TimesFM and other specialized models, with agents retrieving relevant data and coordinating predictions. BigQuery also exposes foundation-model forecasting directly through SQL.

Relevance: a strong precedent for the Timestral–ClickHouse architecture.

[Google multi-agent forecasting](https://cloud.google.com/blog/products/ai-machine-learning/how-we-built-a-multi-agent-system-for-superior-business-forecasting?utm_source=chatgpt.com) · [BigQuery forecasting documentation](https://docs.cloud.google.com/bigquery/docs/forecasting-overview?utm_source=chatgpt.com)&#x20;

[image](https://www.google.com/s2/favicons?domain=https://cloud.google.com\&sz=32)

Google Cloud Blog+1



**Salesforce AI Research — context-aware forecasting**

2026 · Research results reported by Salesforce

MoiraiAgent uses language-model reasoning to incorporate contextual information, select suitable forecasting approaches and handle changes in underlying patterns.

Relevance: the agent can contribute before forecasting, not just interpret predictions afterward.

[MoiraiAgent research article](https://www.salesforce.com/blog/moiraiagent/?utm_source=chatgpt.com)&#x20;

[image](https://www.google.com/s2/favicons?domain=https://www.salesforce.com\&sz=32)

Salesforce



**Databricks and AWS — exception-driven replenishment**

4 November 2026 · Joint partner architecture

A workflow combines Chronos-2 demand predictions, supplier information, analytical agents and purchasing decisions. Difficult exceptions are escalated to human planners.

Relevance: agents are especially valuable where objectives, exceptions and operational constraints interact.

[Databricks–AWS replenishment architecture](https://aws.amazon.com/blogs/apn/autonomous-replenishment-with-databricks-mmf-genie-and-amazon-quick/?utm_source=chatgpt.com)&#x20;

[image](https://www.google.com/s2/favicons?domain=https://aws.amazon.com\&sz=32)

AWS Partner Network (APN) Blog



These are primary technical and commercial publications, but their performance figures should not be mistaken for independent validation. AWS's architecture demonstrations are also not necessarily evidence of production deployments.

### **Five trends I would exploit tomorrow**

| Trend                                         | Hackathon opportunity                                                       |
| --------------------------------------------- | --------------------------------------------------------------------------- |
| Specialized forecasting models alongside LLMs | Let Timestral handle numbers and Large 4 handle reasoning.                  |
| Context-aware forecasting                     | Select relevant series, covariates and historical windows.                  |
| Decision-making under uncertainty             | Use quantiles to trade off cost, reliability and risk.                      |
| Exception-driven automation                   | Escalate conflicting constraints rather than automating blindly.            |
| Self-correcting systems                       | Compare predictions, actions and outcomes, then investigate poor decisions. |

**My judgment:** supply-chain forecasting is commercially validated but likely to be a crowded hackathon category. Energy, transportation, accessibility, infrastructure and digital operations offer opportunities to demonstrate the same architectural advantages with more readily available public outcomes.

# **3. Eighteen concrete project ideas**

I have deliberately prioritized datasets that are already available rather than promising domains where the necessary operational data is private.

For data verification, I distinguish three levels:

- **A — Primary evidence:** dated observations or downloadable files confirmed on the original publisher's website.
- **B — Strong secondary evidence:** a public archive or secondary source confirms recent observations, but I have not independently inspected the raw download.
- **C — Provisional:** a plausible source exists, but its precise coverage or completeness needs checking.

For backtests, I also distinguish between replaying decisions against observed outcomes, measuring an operational proxy, and using a simulator with assumed costs. These are not equally convincing.

## **Energy and industrial operations**

### **01. Deadline-aware compute scheduler**

Energy × AI infrastructure

Data A · Direct outcome replay

Schedule flexible computing workloads when electricity is cheapest, without missing deadlines.

**User and decision:** A data-center operator deciding when to execute batch inference, backups, ETL or model evaluations.

**Timestral:** Real-time electricity prices across zones; 15-minute or hourly frequency; 6–24-hour horizon.

**Agent:** Reads job descriptions, distinguishes interruptible and non-interruptible tasks, resolves dependencies, compares geographic locations and balances deadline risk against cost.

**Human-approved action:** Submit an approved workload schedule to a job queue.

**Dataset:** [NYISO real-time zonal electricity prices](https://mis.nyiso.com/public/P-24Alist.htm?utm_source=chatgpt.com). The official CSV archive contains the complete November 2026 monthly file and daily files through 4 December. Also available: [day-ahead prices](https://mis.nyiso.com/public/P-2Alist.htm?utm_source=chatgpt.com).&#x20;

[image](https://www.google.com/s2/favicons?domain=https://mis.nyiso.com\&sz=32)

mis.nyiso.com+1



**Backtest:** Replay identical workloads using actual electricity prices. Compare cost against immediate execution, a fixed overnight schedule and scheduling based on published day-ahead prices.

**Weakness:** Workload energy requirements are assumed; wholesale prices are not necessarily the operator's retail tariff. The historical electricity prices themselves are real.

### **02. Carbon-aware workload orchestration**

Climate × cloud infrastructure

Data B · Direct outcome replay

**User and decision:** A sustainability or infrastructure manager deciding when to execute flexible electricity-consuming jobs.

**Timestral:** Grid carbon intensity; 30-minute frequency; 24-hour horizon.

**Agent:** Interprets completion deadlines, carbon budgets, job dependencies and permission to move tasks. Negotiates alternatives when the cleanest window conflicts with a business requirement.

**Human-approved action:** Change a workload's execution time.

**Dataset:** [Great Britain Carbon Intensity API](https://api.carbonintensity.org.uk/?utm_source=chatgpt.com). November 2026 daily aggregates are published by secondary sources, and a 3 December 2026 API response containing actual intensity values is documented.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://api.carbonintensity.org.uk\&sz=32)

api.carbonintensity.org.uk+2



**Backtest:** Total estimated grid-associated emissions for an identical workload portfolio, using realized carbon intensity. Baselines: immediate execution, fixed nighttime execution, official carbon forecast.

**Weakness:** Average grid intensity is not marginal emissions. Do not claim that the resulting estimated reduction is a measured physical reduction in national emissions.

### **03. Peak-demand guardian**

Energy × facility management

Data A · Operational proxy

**User and decision:** A facility or energy-flexibility operator deciding when to defer nonessential electricity usage.

**Timestral:** Regional grid demand and net load; hourly frequency; 24-hour horizon.

**Agent:** Interprets equipment criticality, process deadlines, maximum deferral limits and the risk of a second peak caused by resuming all loads simultaneously.

**Human-approved action:** Issue a demand-response schedule.

**Dataset:** [EIA real-time operating grid](https://www.eia.gov/electricity/gridmonitor/dashboard/electric_overview/regional/REG-NY?utm_source=chatgpt.com), with dated demand and generation observations from 15–22 November 2026; alternatively [NYISO actual load CSVs](https://mis.nyiso.com/public/P-58Clist.htm?utm_source=chatgpt.com), listed through 4 December.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://www.eia.gov\&sz=32)

U.S. Energy Information Administration (EIA)+1



**Backtest:** Fraction of the operator's assumed flexible consumption scheduled outside the highest-demand hours. Baseline: defer during fixed weekday peak hours.

**Weakness:** Regional demand does not establish a facility's demand charges. Actual financial savings would require a local meter and tariff.

### **04. Renewable-energy opportunity broker**

Energy × flexible manufacturing

Data B · Operational proxy

**User and decision:** An industrial operator deciding when to run discretionary processes such as pumping, refrigeration precooling or electrolysis.

**Timestral:** Wind generation, solar generation, demand and export balance; 15-minute frequency; 24-hour horizon.

**Agent:** Chooses between alternative processes based on minimum run length, interruption tolerance, inventory constraints and forecast uncertainty.

**Human-approved action:** Approve a production batch schedule.

**Dataset:** [RTE éCO2mix national real-time data](https://www.data.gouv.fr/datasets/donnees-eco2mix-nationales-temps-reel-1?utm_source=chatgpt.com). The official feed is updated every 15 minutes; secondary visualizations show 24 November and 3 December 2026 observations.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://www.data.gouv.fr\&sz=32)

data.gouv.fr+2



**Backtest:** MWh of flexible consumption coinciding with high realized renewable-generation periods. Baseline: fixed daytime production.

**Weakness:** High renewable generation does not prove that energy would otherwise have been curtailed.

## **Mobility, logistics and accessibility**

### **05. Paris delivery-window negotiator**

Urban logistics · Local hackathon relevance

Data A · Operational proxy

**User and decision:** A Paris logistics dispatcher choosing delivery windows for customers with different opening hours and priorities.

**Timestral:** Traffic flow and road occupancy for selected road segments; hourly frequency; 6–12-hour horizon.

**Agent:** Parses customer constraints, resolves conflicting delivery priorities and negotiates the least congested feasible windows. Explains why an urgent delivery cannot be postponed.

**Human-approved action:** Reschedule deliveries and notify drivers or customers.

**Dataset:** [Paris permanent road traffic sensors](https://parisdata.opendatasoft.com/explore/dataset/comptages-routiers-permanents/table/?utm_source=chatgpt.com). The official catalog displays records dated 28 November 2026 and documents hourly measurements across more than 3,000 road segments. [API access](https://opendata.paris.fr/explore/dataset/comptages-routiers-permanents/api/?utm_source=chatgpt.com).&#x20;

[image](https://www.google.com/s2/favicons?domain=https://parisdata.opendatasoft.com\&sz=32)

Paris Data+2



**Backtest:** Realized road occupancy during selected delivery windows versus earliest feasible delivery and same-hour-last-week scheduling.

**Weakness:** Sensor occupancy is a congestion proxy, not vehicle travel time. Invalid sensor records must be filtered.

### **06. Roadworks scheduling copilot**

Municipal operations

Data A · Operational proxy

**User and decision:** A municipal maintenance coordinator deciding when to close a road segment for planned maintenance.

**Timestral:** Vehicle counts and occupancy by road; hourly frequency; 24–72-hour horizon.

**Agent:** Interprets permit conditions, permitted work hours, crew availability, noise restrictions and access requirements, then selects the least disruptive feasible interval.

**Human-approved action:** Submit a proposed roadworks time window for approval.

**Dataset:** Same [Paris road sensor dataset](https://opendata.paris.fr/explore/dataset/comptages-routiers-permanents/api/?utm_source=chatgpt.com) as idea 05, including November 2026 observations.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://parisdata.opendatasoft.com\&sz=32)

Paris Data



**Backtest:** Number of vehicles normally passing the affected sensor during the proposed closure window. Baseline: standard 09:00–12:00 maintenance.

**Weakness:** You can measure traffic exposure, but not actual diversion delays without a transport model.

### **07. LeaveNow — predictive subway departure planner**

Public transport × personal mobility

Data B · Direct outcome replay

**User and decision:** A commuter or corporate mobility coordinator choosing when to leave and which of several feasible subway services to take.

**Timestral:** Train headways and service intervals by station and line; 15-minute aggregates; 30–120-minute horizon.

**Agent:** Understands arrival deadlines, walking constraints, transfer preferences and risk tolerance. Queries feasible departures and proposes an itinerary robust to forecast uncertainty.

**Human-approved action:** Schedule a departure reminder or update the selected itinerary.

**Dataset:** [Transit Lab NYC subway departure records](https://docs.transitlab.nyc/datasets/subway-stop-events/?utm_source=chatgpt.com) and [segment travel times](https://docs.transitlab.nyc/datasets/subway-segment-times/?utm_source=chatgpt.com). The independent archive uses MTA feeds and reports observations through 24 November 2026.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://docs.transitlab.nyc\&sz=32)

transitlab.nyc docs+2



**Backtest:** Replay departure choices against recorded train departure times. Measure actual waiting minutes and missed arrival deadlines. Baseline: leave at the usual time, using historical average headways.

**Weakness:** Train passage times are reconstructed from feeds. Actual individual passenger journeys are unavailable. Keep the MVP to a single direct subway service.

### **08. AccessAhead — wheelchair-accessible journey planner**

Accessibility × public transportation

Data B · Direct outcome replay, with limitations

**User and decision:** A wheelchair user or accessible-travel coordinator choosing a route and departure time.

**Timestral:** Reported outage counts or unavailable-equipment indicators for key stations; hourly frequency; 6–24-hour horizon.

**Agent:** Reasons over which elevators are essential to a journey, planned outages, accessibility requirements, acceptable detours and uncertainty. Avoids recommending a route merely because its average reliability is high.

**Human-approved action:** Select an alternative journey and send an itinerary or reminder.

**Dataset:** [Transit Lab elevator outages](https://docs.transitlab.nyc/datasets/elevator-outages/?utm_source=chatgpt.com) and [equipment inventory](https://docs.transitlab.nyc/datasets/elevator-equipment/?utm_source=chatgpt.com). The outage catalog dated 30 November contains approximately 22,090 change records, only around 1 MB, covering October and November 2026.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://docs.transitlab.nyc\&sz=32)

transitlab.nyc docs



**Backtest:** Percentage of selected routes encountering a reported outage of required equipment at the planned time. Baseline: shortest accessible route using current status only.

**Weakness:** Removal of an outage from the feed does not confirm equipment repair. Future failures are sparse. Unknown accessibility status must trigger abstention rather than a guarantee.

### **09. Predictive subway inspection prioritization**

Infrastructure maintenance

Data B · Operational proxy

**User and decision:** A rail maintenance manager choosing which five track segments to investigate tomorrow.

**Timestral:** Segment run times and excess travel times; daily frequency; 3–7-day horizon.

**Agent:** Cross-references adjacent segments, directions, recurring delays and available crews. Distinguishes a widespread service disruption from a persistent localized problem requiring investigation.

**Human-approved action:** Create a prioritized inspection work order.

**Dataset:** [Transit Lab subway segment times](https://docs.transitlab.nyc/datasets/subway-segment-times/?utm_source=chatgpt.com) and [slow-zone analysis](https://www.transitlab.nyc/slow-zones?utm_source=chatgpt.com), with November 2026 observations and multi-year history.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://docs.transitlab.nyc\&sz=32)

transitlab.nyc docs+1



**Backtest:** Of the segments selected for investigation, measure the share of subsequently observed excess run-time minutes captured within the inspection budget. Baseline: investigate the five slowest segments yesterday.

**Weakness:** You cannot claim the inspections would have prevented delays. Dwell time and infrastructure problems can produce similar signals.

### **10. Bus intervention triage**

Transit operations

Data B · Operational proxy

**User and decision:** A transit operations supervisor deciding where to position a limited number of service controllers.

**Timestral:** Bus speeds, headways or bunching indicators by route; 15–60-minute frequency; 1–3-hour horizon.

**Agent:** Investigates correlated delays, route importance, overlapping corridors, recent alerts and available personnel. Allocates attention rather than indiscriminately raising alarms.

**Human-approved action:** Dispatch a controller or create a service incident.

**Dataset:** [Transit Lab bus positions](https://docs.transitlab.nyc/datasets/bus-vehicle-positions/?utm_source=chatgpt.com), [bus speeds](https://www.transitlab.nyc/buses?utm_source=chatgpt.com) and [service alerts](https://docs.transitlab.nyc/datasets/transit-alerts/?utm_source=chatgpt.com). The bus-speed dashboard reports source data through 23 November 2026.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://docs.transitlab.nyc\&sz=32)

transitlab.nyc docs+2



**Backtest:** Share of actual severe service-delay periods covered by the available controllers. Baseline: react to current delays or allocate controllers permanently to the busiest routes.

**Weakness:** Intervention effectiveness is unobserved, and raw position data is large. Aggregate a few routes before inference.

### **11. Bike-share repositioning advisor**

Shared mobility

Data B · Simulation required

**User and decision:** A bike-share operator deciding which stations to replenish or empty before the next demand peak.

**Timestral:** Arrivals and departures by station; hourly frequency; 6-hour horizon.

**Agent:** Assigns repositioning priorities based on station capacity, nearby alternatives, competing demand and available truck capacity.

**Human-approved action:** Send a proposed repositioning work order.

**Dataset:** [Citi Bike system data](https://citibikenyc.com/system-data?utm_source=chatgpt.com). A secondary catalog verified the availability of October 2026 trip files on 18 November. Use trips recorded from 16 October onward as holdout.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://citibikenyc.com\&sz=32)

Citi Bike NYC+1



**Backtest:** Replay observed trips through an inventory model. Compare unmet demand and repositioning distance against fixed-threshold replenishment.

**Weakness:** Recorded trips exclude suppressed demand when stations were empty. Starting inventories and truck movements must be reconstructed or assumed. Raw October file availability was not independently confirmed from the storage bucket.

### **12. Airport disruption preparedness**

Aviation × passenger services

Data B · Operational proxy

**User and decision:** An airport passenger-assistance team deciding where and when to position temporary support staff.

**Timestral:** Delayed and cancelled departure counts per airport; hourly or daily frequency; 6–24-hour horizon.

**Agent:** Interprets available staff, airport priorities, overnight disruptions and affected flight patterns to produce a deployment plan.

**Human-approved action:** Change a staffing assignment.

**Dataset:** [Missing Plane public disruption CSVs](https://missingplane.com/open-data?utm_source=chatgpt.com), including an explicitly listed November 2026 file, published under CC BY 4.0.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://missingplane.com\&sz=32)

Missing Plane



**Backtest:** Fraction of observed disruptions occurring during staffed airport-hours, under a fixed staffing budget. Baseline: fixed staffing schedule or previous-day disruption counts.

**Weakness:** The independent archive primarily records disrupted flights, not the complete denominator of scheduled flights. Passenger volumes and the value of assistance remain unknown.

## **Environment, climate and physical infrastructure**

### **13. WindWindow — safe work-window planner**

Construction × weather-sensitive operations

Data A/B · Direct outcome replay

**User and decision:** A construction or outdoor operations coordinator deciding when to schedule weather-sensitive work.

**Timestral:** Wind speed, gusts, visibility and precipitation; hourly frequency; 6–24-hour horizon.

**Agent:** Extracts task-specific operating constraints from work instructions, resolves crew scheduling conflicts and identifies alternative periods or indoor work.

**Human-approved action:** Reschedule a planned job.

**Dataset:** [Iowa Environmental Mesonet METAR download](https://mesonet.agron.iastate.edu/request/download.phtml?network=FR__ASOS\&utm_source=chatgpt.com). The wider archive documents observations through 3 December 2026. [Paris-CDG November 2026 historical observations](https://fr.weatherspark.com/h/m/147948/2026/11/M%C3%A9t%C3%A9o-historique-en-novembre-2026-%C3%A0-A%C3%A9roport-Paris%E2%80%93Charles-de-Gaulle-France?utm_source=chatgpt.com) separately confirm recent station data.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://mesonet.agron.iastate.edu\&sz=32)

mesonet.agron.iastate.edu+2



**Backtest:** Number of scheduled task-hours satisfying their predefined weather limits using observed conditions. Baseline: persistence or a fixed morning schedule.

**Weakness:** Airport weather is not necessarily representative of an individual worksite. Safety-critical use must rely on authorized site-specific forecasts and procedures. This is a planning prototype, not safety certification.

### **14. RiverWatch — flood preparedness coordinator**

Water infrastructure × emergency planning

Data A · Direct threshold-event replay

**User and decision:** A municipal infrastructure manager deciding when to inspect vulnerable sites or prepare flood-response resources.

**Timestral:** River stage and streamflow; 15-minute or hourly frequency; 6–24-hour horizon.

**Agent:** Reasons over upstream and downstream measurements, preparation time, asset priorities and the consequences of false alarms. Produces a staged response plan.

**Human-approved action:** Create a preparedness inspection ticket or notify a duty officer.

**Dataset:** [USGS continuous water observations and CSV download](https://api.waterdata.usgs.gov/download/?utm_source=chatgpt.com). Official NOAA pages confirm actual measurements on 4 December 2026, for example [Van Duzen River near Bridgeville](https://water.noaa.gov/gauges/11478500?utm_source=chatgpt.com).&#x20;

[image](https://www.google.com/s2/favicons?domain=https://api.waterdata.usgs.gov\&sz=32)

Water Data APIs+1



**Backtest:** Warning lead time before actual threshold crossings, at a fixed false-alarm budget. Baseline: current-stage threshold and recent-trend extrapolation.

**Weakness:** A six-week holdout might contain too few floods. Official hydrological forecasts and emergency instructions take precedence. No claim about avoided damage.

### **15. Space-weather operations advisor**

Aerospace × geophysical monitoring

Data B · Direct threshold-event replay

**User and decision:** A high-precision surveying or GNSS-dependent field-work coordinator deciding when to schedule sensitive measurement tasks.

**Timestral:** Planetary geomagnetic Kp index and related activity indicators; 3-hour frequency; 24-hour horizon.

**Agent:** Interprets which planned tasks tolerate degraded positioning, their geographical sensitivity, deadlines and available alternatives. Proposes deferment or additional verification.

**Human-approved action:** Reschedule nonessential survey work or request a quality-control check.

**Dataset:** [GFZ Kp index downloads](https://kp.gfz.de/en/data?utm_source=chatgpt.com) and [NOAA November 2026 solar-geophysical activity archive](https://www.ngdc.noaa.gov/stp/space-weather/swpc-products/daily_reports/reports_solar_geophysical_activity/2026/11/?utm_source=chatgpt.com), supplemented by a November historical activity calendar.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://kp.gfz.de\&sz=32)

Kp index+2



**Backtest:** Share of scheduled sensitive task-hours avoiding realized high-Kp periods, compared with persistence and fixed scheduling.

**Weakness:** Kp is a global activity indicator, not a local GNSS error measurement. Useful forecast skill may require solar-wind inputs and specialist knowledge.

## **Digital operations, attention and developer infrastructure**

### **16. AttentionRadar — predictive editorial triage**

Media × information quality

Data B · Direct outcome replay

**User and decision:** An encyclopedia editorial team deciding which pages to fact-check, update or translate before public interest peaks.

**Timestral:** Daily article pageviews across a fixed portfolio; daily frequency; 1–7-day horizon.

**Agent:** Reads page context, identifies outdated sections and upcoming scheduled events, understands editorial skills and prioritizes limited review capacity.

**Human-approved action:** Create a proposed editorial task.

**Dataset:** [Wikimedia Pageviews API](https://wikimedia.org/api/rest_v1/?utm_source=chatgpt.com) and [Wikistats](https://stats.wikimedia.org/?utm_source=chatgpt.com). The official site reports November 2026 traffic; Wikimedia's 1 December year-end publication also uses data through 9 November.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://stats.wikimedia.org\&sz=32)

Statistics For Wikimedia Projects+3



**Backtest:** Actual future pageviews captured by the selected articles under a fixed editing budget. Baseline: select yesterday's most popular articles.

**Weakness:** Views measure exposure, not factual accuracy improvements. Freeze the article universe before the test to avoid selecting November's winners retrospectively.

### **17. Open-source maintainer workload broker**

Software engineering × developer operations

Data B · Direct outcome replay

**User and decision:** An open-source organization deciding which repositories need additional maintainer coverage next week.

**Timestral:** New issues, pull requests and comments per repository; daily frequency; 7-day horizon.

**Agent:** Inspects contribution patterns, repository expertise, issue severity and maintainer availability. Assigns review priorities across repositories with competing needs.

**Human-approved action:** Create a proposed review rotation or internal task assignment.

**Dataset:** [GH Archive](https://www.gharchive.org/?utm_source=chatgpt.com). A secondary verification reports the 2 November 2026 15:00 UTC archive file present. Hourly GitHub public-event archives are freely downloadable.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://www.gharchive.org\&sz=32)

gharchive.org+1



**Backtest:** Fraction of subsequent issue or pull-request arrivals falling within staffed repository-days. Baseline: allocate staff according to the previous week's counts.

**Weakness:** Full GH Archive ingestion is unnecessarily large. Filter a fixed repository list. Staff coverage is a proxy for service quality, not proof of reduced resolution time.

### **18. Package-demand intelligence**

Developer tooling × infrastructure capacity

Data B · Direct outcome replay / proxy

**User and decision:** A package-registry or internal artifact-mirror operator deciding which dependencies to pre-cache or prioritize.

**Timestral:** Download counts for selected npm packages; daily frequency; 1–7-day horizon.

**Agent:** Investigates package relationships, release context, criticality and available cache capacity. Balances heavily used packages against emerging demand.

**Human-approved action:** Approve a cache-prewarming list or dependency-mirror priority change.

**Dataset:** [npm public download-count API](https://api.npmjs.org/downloads/range/2026-10-16:2026-11-30/csv?utm_source=chatgpt.com). A secondary report documents 2,748,713 downloads of the `csv` package during the week beginning 16 November 2026.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://bellwether.report\&sz=32)

Bellwether+1



**Backtest:** Actual subsequent download volume covered by a fixed package-cache budget. Baseline: cache last week's most downloaded packages.

**Weakness:** Global npm downloads are not local cache requests. Claims about bandwidth savings require package sizes and a cache model.

## **4. Which ideas have the best evidence of decision value?**

The crucial distinction is whether you can measure the effect of a proposed choice using observed outcomes without inventing how the world reacts to that choice.

| Project                   | Outcome measured             | Main assumption                |
| ------------------------- | ---------------------------- | ------------------------------ |
| Compute scheduling        | Electricity cost             | Job energy requirements        |
| Carbon scheduling         | Grid-associated emissions    | Job energy requirements        |
| Subway departure planning | Waiting time                 | Passenger arrival at station   |
| WindWindow                | Weather-compliant work hours | Task limits                    |
| RiverWatch                | Warning lead time            | Warning thresholds             |
| Accessibility routing     | Reported outage exposure     | Equipment needed per route     |
| Paris logistics           | Congestion exposure          | Delivery time windows          |
| Editorial triage          | Future pageviews covered     | Review budget                  |
| Bike repositioning        | Potential unmet demand       | Inventory and truck simulation |

I would strongly favor the first six evidence structures over projects involving simulated retail sales, simulated hospitals, synthetic supply chains or predictions of business metrics for which there are no accessible outcomes.

The ideal hackathon backtest changes **when, where or which action is selected**, while the historical outcome against which it is evaluated stays fixed.

That makes the results much easier to defend.

# **5. Shortlist: the five strongest projects**

### **Scoring criteria**

Each criterion is scored from 1 to 5, with equal weighting. These are my assessments, not published judging criteria.

| Criterion   | What earns 5/5                                        |
| ----------- | ----------------------------------------------------- |
| Data        | Easily accessible, verified post-release observations |
| Value       | Decision value measurable against actual outcomes     |
| Forecast    | Anticipation materially changes the decision          |
| Agent       | Contextual reasoning beyond a fixed decision rule     |
| Sponsors    | All four required technologies have meaningful roles  |
| Feasibility | Small team can deliver within seven hours             |
| Demo        | Problem and improvement immediately understandable    |
| Originality | Relatively unlikely to duplicate other teams          |

The originality criterion is necessarily speculative. There is no published list of competing projects.

1\. Deadline-aware compute scheduler

## **37/40**

2\. LeaveNow — subway departure planner

## **36/40**

3\. Paris delivery-window negotiator

## **35/40**

4\. Carbon-aware workload orchestration

## **34/40**

5\. AccessAhead — accessibility planner

## **33/40**

### **Detailed scoring**

| Criterion              | Compute | Subway | Paris  | Carbon | Access |
| ---------------------- | ------- | ------ | ------ | ------ | ------ |
| Unseen data            | 5       | 4      | 4      | 4      | 4      |
| Measurable value       | 5       | 5      | 4      | 5      | 3      |
| Forecast necessity     | 5       | 5      | 5      | 4      | 3      |
| Agent necessity        | 4       | 4      | 4      | 4      | 5      |
| Sponsor fit            | 5       | 5      | 5      | 5      | 4      |
| Seven-hour feasibility | 5       | 4      | 5      | 5      | 4      |
| Demo clarity           | 5       | 5      | 5      | 5      | 5      |
| Originality            | 3       | 4      | 3      | 2      | 5      |
| **Total**              | **37**  | **36** | **35** | **34** | **33** |

### **Why these five?**

**1. Deadline-aware compute scheduler**

Best overall

Real monetary evaluation, excellent data availability, minimal simulation and a problem immediately relevant to AI infrastructure companies. The strongest business case of the shortlist.

**2. LeaveNow**

A relatable problem with unusually good historical event-level data. The backtest can use actual train departures rather than hypothetical service behavior.

**3. Paris delivery-window negotiator**

The strongest local project. It connects a real Paris dataset, complex natural-language business constraints and a decision that is visually easy to demonstrate.

**4. Carbon-aware workload orchestration**

The safest technical fallback. Simple data, simple evaluation, attractive environmental narrative. Its main problem is that other teams may have the same idea.

**5. AccessAhead**

The most compelling human-impact story. The reasoning agent is unusually important because route accessibility involves combinations of constraints. However, the data limitations make the quantitative case harder to establish.

**Wildcard:** Predictive subway inspection prioritization would be my sixth choice, particularly for a team strong in SQL, data engineering and infrastructure analytics.

# **6. Demo stories for the top three**

## **#1 — FutureOps: deadline-aware compute scheduling**

Illustrative interface concept — not actual forecast results

**Proposed scheduling change**

Defer flexible batch job; preserve critical workload.

Awaiting human approval

**Demo story:** A data-center manager receives three requests: run a batch inference job before tomorrow morning, complete a backup before maintenance begins and never interrupt a customer-facing service. Timestral predicts electricity prices for the next 24 hours. Large 4 reads the requirements, queries historical prices and compares feasible schedules. It proposes moving flexible work to a cheaper period while preserving deadlines. The manager approves the schedule, and the interface reveals what would have happened had the same policy been used throughout November 2026.

**The single number to show:**

November 2026 backtest metric

# **Electricity cost reduction (%)**

Relative to the strongest simple baseline, with identical completed workloads and no additional deadline violations.

\\[ 100\left(1-\frac{C\_{\text{agent}}}{C\_{\text{baseline}}}\right) \\]

Use actual NYISO real-time electricity prices to calculate both costs.

Do not invent a percentage before running the backtest.

**What makes it more than a scheduler:** Let a judge change the workload constraints in natural language. The agent should generate a different validated plan, not simply return the cheapest hour.

## **#2 — LeaveNow: an agent that plans around future train service**

Illustrative interface concept

**Recommended departure window**

Balances waiting time and arrival reliability.

**Demo story:** A commuter has an important meeting, can leave home within a flexible 30-minute window and wants to minimize time spent waiting on the subway platform. Timestral forecasts service intervals and near-term travel times. Large 4 queries station history, considers walking time and the meeting deadline, and compares feasible departure times. The user approves a departure reminder. The demo then replays historical mornings in November, showing the actual next train departure and resulting arrival under both the usual and recommended schedules.

**The single number to show:**

November 2026 backtest metric

# **Platform waiting minutes saved per journey**

With arrival punctuality held at or above the baseline.

\\[ \frac{1}{N}\sum\_{i=1}^{N} (W\_{i,\text{baseline}}-W\_{i,\text{agent}}) \\]

**Important implementation detail:** The departure planner must not use future realized train departures to choose its recommended time. Those departures are revealed exclusively to the evaluator.

For a seven-hour MVP, choose one subway line and two stations. Use the documented `trip_uid`, `stop_id` and `departed_at` fields to reconstruct journeys. The archive's methodology and limitations are documented publicly.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://docs.transitlab.nyc\&sz=32)

transitlab.nyc docs



## **#3 — ParisFlow: the agent that negotiates delivery windows**

Illustrative interface concept

### **Forecast road occupancy**

**Delivery A — move to 14:00**

Flexible customer window

**Delivery B — move to 16:00**

Avoid expected congestion

**Delivery C — retain original time**

Customer closing time prevents deferral

**Demo story:** A dispatcher needs to organize several Paris deliveries, but one customer closes early, another requires a delivery before a meeting and a third is flexible. Timestral forecasts the selected road segments' congestion indicators. Large 4 interprets the customer messages, identifies conflicting requirements and proposes alternative delivery windows. The dispatcher overrides one preference, the agent recalculates the plan and the dispatcher approves it. The team then shows how those decisions would have performed on November's real traffic sensor measurements.

**The single number to show:**

November 2026 backtest metric

# **Congestion exposure reduction (%)**

For the same deliveries, within the same customer time-window constraints.

Calculate the difference in realized mean sensor occupancy across the selected windows.

Call it congestion exposure reduction, not travel-time savings. That distinction will make the presentation more credible.

# **7. The architecture I would build tomorrow**

All five shortlisted projects can use essentially the same software architecture.

**Historical replay mode**

Runs the same decision pipeline with a historical clock, revealing actual outcomes only after the decision is recorded.

### **Keep the agent small but useful**

Give Large 4 approximately six tools:

| Tool                 | Purpose                                    |
| -------------------- | ------------------------------------------ |
| `query_history`      | Retrieve available historical evidence     |
| `get_forecast`       | Retrieve Timestral quantiles               |
| `get_constraints`    | Retrieve user and operational requirements |
| `evaluate_candidate` | Calculate expected cost or risk            |
| `validate_plan`      | Deterministically check feasibility        |
| `propose_action`     | Store an action awaiting human approval    |

The external execution function should be outside the agent's direct control until approval has been recorded.

Do not let the LLM perform all the arithmetic itself. Its strength should be contextual reasoning, selecting tools, resolving ambiguities and explaining trade-offs. Use SQL or Python for numerical calculations.

### **Recommended technical stack**

| Layer         | Implementation                               |
| ------------- | -------------------------------------------- |
| Forecasting   | Timestral 5M or 28M on CPU initially         |
| Agent         | Mistral Large 4 API                          |
| Database      | ClickHouse Cloud                             |
| Backend       | Python                                       |
| Optimization  | Enumeration or a small deterministic solver  |
| Interface     | Streamlit, or existing LibreChat integration |
| Observability | Langfuse Python SDK                          |
| Evaluation    | Python rolling-origin backtest               |

Verified implementation resources:

[Official Timestral repository](https://github.com/mistralai/timestral?utm_source=chatgpt.com) · [Mistral Large 4 model documentation](https://docs.mistral.ai/models/mistral-large-4-0?utm_source=chatgpt.com) · [Function calling](https://docs.mistral.ai/inference/conversations/function-calling?utm_source=chatgpt.com) · [Langfuse tracing practices](https://langfuse.com/docs/observability/best-practices?utm_source=chatgpt.com) · [Langfuse code evaluators](https://langfuse.com/docs/evaluation/evaluation-methods/code-evaluators?utm_source=chatgpt.com).&#x20;

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub+4



Start with a single agent. Multiple agents would add orchestration work without necessarily adding decision value.

# **8. How to make the backtest scientifically convincing**

This may be the highest-leverage part of the entire project.

## **Use a chronological split**

Example split for datasets with complete November coverage. Adjust for actual availability.

The October 15 release date is an excellent opportunity to demonstrate model-unseen observations, provided you pin the original released Timestral checkpoint.

However, there are two separate kinds of leakage:

- **Model leakage:** the forecasting model encountered the test observations during training.
- **Application leakage:** your agent, forecast inputs or decision rules accidentally access future observations during the backtest.

Post-release data solves the former for the original checkpoint, not automatically the latter.

At each simulated decision time, expose only the information that would have been available then. Do not provide realized future weather as a known-future covariate. Calendar features are fine; historical weather forecasts must come from the appropriate forecast vintage.

Also prevent Large 4 from searching the web during historical replay or seeing future-outcome records.

## **Test four decision policies**

| Policy                                         | What it establishes                          |
| ---------------------------------------------- | -------------------------------------------- |
| Fixed operational rule                         | Value compared with standard practice        |
| Seasonal-naive forecast + deterministic policy | Whether a simple forecasting method suffices |
| Timestral + deterministic policy               | Incremental value of better forecasting      |
| Timestral + Large 4 agent                      | Incremental value of contextual reasoning    |

An optional fifth policy is a perfect-foresight oracle. It uses future outcomes intentionally to establish an upper bound on attainable performance. It is not a deployable competitor.

This ablation is especially important because a simple optimizer may outperform an LLM on a fully structured scheduling problem.

### **Interactive example of how to report results**

The numbers below are adjustable hypothetical values illustrating the presentation. They are **not measured Timestral performance**.

### **Decision-value comparison**

Illustrative costs · lower is better

Fixed schedule

$1,000

Naive forecast + scheduler

$900

Timestral + scheduler

$800

Timestral + agent

$740

Improvement vs. fixed rule

# **26.0%**

Improvement vs. best comparator

# **7.5%**

Reset example

Report constraint violations as well. A cheaper scheduling policy that misses important deadlines is not necessarily better.

If the agent does not beat the deterministic Timestral policy, report that. You can still demonstrate value in interpreting previously unstructured constraints, adapting to changes and safely obtaining human approval.

# **9. Seven-hour execution plan**

10:30–11:15

**Prove the data**

Load recent observations, verify timestamps and missingness, freeze the holdout.

11:15–12:15

**Forecast and baseline**

Run Timestral and implement a seasonal-naive comparator.

12:15–13:00

**Decision engine**

Implement the cost function, constraints and deterministic validator.

13:00–14:00

**Agent integration**

During the lunch period, integrate Large 4 tools and Langfuse as team availability allows.

14:00–15:00

**Run the backtest**

Replay the decision policies and calculate outcome-based scores.

15:00–16:15

**Demo interface**

Forecast chart, proposed action, trade-offs, approve/reject and replay result.

16:15–17:00

**Test failure cases**

Missing data, conflicting requirements, rejected actions and forecast uncertainty.

17:00–17:30

**Freeze and rehearse**

Save a reliable demonstration scenario and rehearse the story.

### **Team allocation**

| Person | Responsibility                                   |
| ------ | ------------------------------------------------ |
| 1      | Data ingestion, ClickHouse schema, SQL           |
| 2      | Timestral, baseline forecasts, historical replay |
| 3      | Large 4 agent, validation, Langfuse              |
| 4      | Interface, approval flow, demo narrative         |

With three people, combine the agent and interface responsibilities and keep the interface minimal.

### **Dataset go/no-go checklist**

### **Build readiness**

0/7

Download real observations dated after 15 October 2026

Confirm enough valid observations for at least 20 replay decisions

Run Timestral successfully on the selected series

Calculate a meaningful outcome score for the fixed baseline

Verify no future observations enter the agent's tools

Confirm all external actions require human approval

Record every agent run in Langfuse

If a team's selected dataset cannot pass the first two checks by approximately 11:15, switch to NYISO or UK carbon-intensity data rather than losing several hours to ingestion.

# **10. Final recommendation**

I would enter the hackathon with three options prepared, but commit to only one tomorrow.

**First choice: FutureOps**

An agentic scheduler for AI and computing infrastructure that forecasts electricity costs and orchestrates workloads under real business constraints.

It has the cleanest monetary backtest, strong sponsor alignment and relatively low implementation risk.

**Alternative: LeaveNow**

Choose this for a more consumer-facing product with an intuitive demonstration and event-level historical outcomes.

**Local alternative: ParisFlow**

Choose this for local relevance, natural-language constraint reasoning and a visually distinctive presentation.

For FutureOps, I would pitch the project in one sentence:

> Every AI agent consumes compute. Our agent decides when that compute should happen, anticipating future electricity costs while respecting human priorities, business deadlines and operational constraints.

The differentiator is that you can then substantiate the pitch with November 2026 outcomes that the original Timestral model could not have encountered during training.

### **Research limitations**

I verified the official event rules, model documentation and the recent-data evidence described for each project. However, I did not independently download and parse every raw dataset or execute Timestral backtests. Several APIs and storage indexes were not directly inspectable through web retrieval, which is why I distinguished primary evidence from secondary verification.

The rankings, proposed workloads, evaluation designs, demo interfaces and estimates of competing-team originality are my judgments. No demonstrated savings percentages, performance improvements or claims of winning potential should be treated as measured results.

**The strongest submission tomorrow will not necessarily have the most sophisticated forecast. It will be the one that most convincingly demonstrates why knowing the future changes what someone should do.**