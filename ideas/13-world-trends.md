# Worldwide AI trends and what they suggest

Written 4 December 2026 for the team. It looks at all frontier labs and the wider field,
not at what the event's sponsors sell. Many sources are secondary or vendor-written;
each row says how far to trust it. Ideas built on these trends are at the end; the
wider idea bank is [here](12-idea-bank.md).

## The trends

| Trend | Evidence | What it suggests for a forecast-then-act project |
| --- | --- | --- |
| **Agents now take actions, with tiers of approval** | Card networks and labs are building agent payments: Mastercard Agent Pay, Google's Agent Payments Protocol, and a reported "ChatGPT Wallet" where a person approves each purchase. Consultancies describe supply-chain agents that act alone below a cost threshold and escalate above it. The World Economic Forum says firms must decide when agents may act alone and when a person must approve | Approval is now the industry pattern, not a hackathon constraint. Show it in tiers: small actions run automatically, large ones need a person |
| **Value over hype** | McKinsey: 42% of firms say AI cut supply-chain costs, but only 3% save more than 20%. IDC: 11% of enterprises expect agents to handle routine decisions alone within two years | Judges will look for a measured saving on real outcomes, not a polished demo alone |
| **Forecasting agents are a research race** | The Forecasting Research Institute's trend points to language models matching superforecasters around November 2026; Bridgewater's AIA Forecaster claims parity on past questions (self-reported). New benchmarks replay the world to prevent leaks: ForecastGym (Nov 2026), FutureSim (ICML 2026), CREF (NeurIPS 2026), FABench (Oct 2026) | Two lessons. First, combine the numeric forecast with an agent that brings in context. Second, prove there is no leak: the event's "data the model never saw" rule matches the field's main concern |
| **Many time-series foundation models, small gaps between them** | Google's TimesFM-3 (Aug 2026, 330M parameters, several series at once, non-commercial licence), Amazon's Chronos-2, Salesforce's Moirai 2.0, Datadog's Toto 2.0, newer t0, Tabby and Morpheus-2.0, and Timestral. Write-ups describe small accuracy gaps between the leaders | Accuracy alone won't stand out; the value of the decision will. Compare Timestral with one other model on decision value, not only on error |
| **World models for planning** | Yann LeCun's AMI Labs (Paris, about $1.03B raised in 2026) builds world models for prediction and planning; DeepMind's Genie 3; Meta's V-JEPA 2 for robot planning. Surveys describe agents that test candidate actions in a model before acting | Present the forecast as the agent's model of what happens next. The agent tries options against it before acting, as our option comparison already does |
| **AI weather models run in operations** | Google's WeatherNext 3 (described as operational); ECMWF's AI ensemble, operational since July 2025 | Weather forecasts are cheap, good, and archived as they were issued. They make strong known inputs for any series that depends on weather, without leaking what happened |
| **Power limits AI growth** | Covered in the [candidate list](11-candidate-list.md#what-changed-since-3-december) | Energy-aware decisions are timely |
| **Frontier models are converging** | Reported November releases: new GPT, Claude and Gemini models; strong open-weight models from China (Kimi K3.1, DeepSeek V4.1, Qwen 3.8). Labs compete on agents for work, coding, shopping, science and robots | Language models are capable and cheap. What sets a project apart is data, tools, reliability and proof |

## New ideas these trends suggest

| ID | Idea | Trend | How it works | Data and evidence | Main risk |
| --- | --- | --- | --- | --- | --- |
| T1 | **Context-aware forecasting agent** | Forecasting agents | Timestral gives the baseline. The agent finds known future events the numbers miss: public and school holidays, strikes, matches, cold-spell alerts, weather forecasts. It turns them into inputs, and the backtest checks whether they improve the decision | Any live series in the [idea bank](12-idea-bank.md); events from published calendars and archived weather forecasts | Searching the web after the fact leaks the future. Use only sources fixed at decision time |
| T2 | **Purchase-timing agent** with tiered approval | Agent payments | "Buy this before Friday at the best price." The agent forecasts the price path, waits or buys, runs automatically below a set amount and asks above it. Applies to electricity for a battery or EV, diesel for a fleet, cloud capacity | Electricity prices ✓; diesel live ✓ (history not checked) | Overlaps with GridFlex and BatteryDesk; it is mostly a new framing |
| T3 | **Decision leaderboard** | Many forecasting models | Rank Timestral, TimesFM-3 and a simple baseline by the money or carbon each one's decisions save on real outcomes, not by forecast error | Same as the chosen project | More of a research result than a product; TimesFM-3's licence is non-commercial |
| T4 | **Tiered autonomy** (a feature, not a project) | Agents taking actions | Each action gets a risk tier from its size and reversibility. Small, reversible actions run and are logged; large ones wait for a person; everything is traced | Any project | Meets the event's rule only if "acting alone" stays simulated or clearly within limits a person set |
| T5 | **The forecast as a world model** (a framing) | World models | Before acting, the agent compares candidate plans against the forecast's range, including the cautious edge, then explains the choice | Already in our app | A framing, not new work; avoid overclaiming |

## What this changes

- **The trends favour qualities, not one domain:**
  - an agent that acts only through approval tiers
  - a leak-free evaluation
  - value measured on what actually happened
  - context the numbers alone don't have
- **Every idea in the bank can carry T1, T3 and T4 as features.** T1 is the most
  timely and gives the agent a job a fixed rule cannot do.
- **T2 is a fresh angle on the energy ideas.** It pitches GridFlex or BatteryDesk as
  "an agent that buys power at the right time".

## Sources

- Agents taking actions:
  [Mastercard on agentic commerce standards](https://www.mastercard.com/gb/en/news-and-trends/stories/2026/agentic-commerce-mastercard-pymnts.html),
  [IBM on agentic commerce](https://www.ibm.com/think/topics/agentic-commerce),
  [WEF on autonomous supply chains](https://www.weforum.org/stories/artificial-intelligence/autonomous-ai-supply-chains-economic-resilience/),
  [McKinsey on the agentic supply chain](https://www.mckinsey.com/capabilities/operations/our-insights/operations-blog/delivering-the-agentic-supply-chain),
  [BCG on agents in supply chains](https://www.bcg.com/publications/2026/how-ai-agents-are-transforming-supply-chains)
- Forecasting agents:
  [Metaculus: AI forecasting in 2026](https://www.metaculus.com/notebooks/43363/ai-forecasting-in-2026/),
  [ForecastGym](https://arxiv.org/abs/2611.23045),
  [Yesterday's Tomorrows (FABench)](https://arxiv.org/abs/2610.40940),
  [FutureSim, ICML 2026](https://icml.cc/virtual/2026/78127),
  [CREF, NeurIPS 2026](https://neurips.cc/virtual/2026/poster/139433),
  [survey of LLM forecasting agents](https://arxiv.org/abs/2608.23058)
- Time-series models:
  [TimesFM-3](https://research.google/blog/timesfm-3-a-zero-shot-foundation-model-for-multivariate-forecasting/),
  [Timestral, t0, Tabby and Morpheus-2.0 compared](https://towardsdatascience.com/timestral-t0-tabby-and-morpheus-20-compared-on-gift-eval/)
- World models:
  [AMI Labs](https://latent.space/wiki/ami-labs-8fe4c881/),
  [World models as an intermediary for agents](https://arxiv.org/html/2602.00785v1),
  [WEF on world models](https://www.weforum.org/stories/artificial-intelligence/world-models-help-ai-navigate-physical-world/)
- Weather:
  [WeatherNext 3](https://huggingface.co/papers/2609.03582),
  [ECMWF newsletter, spring 2026](https://www.ecmwf.int/sites/default/files/elibrary/042026/81725-newsletter-no-187-spring-2026.pdf)
- Model releases (secondary, unverified):
  [Jisc November 2026 round-up](https://nationalcentreforai.jiscinvolve.org/wp/2026/12/03/november-2026-round-up-of-interesting-ai-news-and-announcements/),
  [China's new wave of models](https://www.eweek.com/news/china-ai-race-new-models-moonshot-alibaba/)
- Trend overviews:
  [IBM: trends for 2026](https://www.ibm.com/think/news/ai-tech-trends-predictions-2026),
  [VentureBeat: four research trends](https://venturebeat.com/technology/four-ai-research-trends-enterprise-teams-should-watch-in-2026)
