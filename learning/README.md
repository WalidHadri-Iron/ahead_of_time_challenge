# What to understand before the hackathon

This folder is for personal preparation. You can delete `learning/` later;
the project code does not depend on it. Run the commands below from the project
root, one directory above this file.

Our goal is to build a working chain: **historical data → forecast → proposed
decision → human approval**. To prepare, learn how to pass trustworthy information
between those steps and how to measure whether the result helps.

Use this example throughout: a shop wants to predict tomorrow's demand and decide
whether to order more stock. It is an illustration, not our selected hackathon idea.

## The role of each tool

| Tool | Its job in our example | Where it runs in our setup |
| --- | --- | --- |
| ClickHouse | Store sales history and query demand by hour and product | A hosted database once credentials are configured |
| pandas and NumPy | Turn query results into ordered numerical series | Locally in Python |
| Timestral | Forecast future demand and its uncertainty | Locally on CPU; Timestral-5M is cached |
| Mistral Large 4 | Interpret the forecast and constraints; propose an action | Through the Mistral API once credentials are configured |
| Langfuse | Record the agent's steps, model calls, results and failures | Python instrumentation sends traces to a configured service |
| Plotly and Streamlit | Show predictions, evidence and proposed actions | Local charts; Streamlit is installed for a future demo UI |

The current working example covers local data generation, forecasting, backtesting
and plotting. The database, agent, cloud tracing and approval interface still need
to be connected when we build the actual project.

## 1 Understand time series and the decision

A time series is a sequence of values attached to timestamps. Before selecting a
model, define exactly what one value means. “Demand” could mean units sold per
hour for one product, summed across all shops, or something quite different.

Learn these terms:

- **Target:** the quantity to predict, such as units sold each hour.
- **Frequency:** the time between observations, such as one hour.
- **Context:** historical observations supplied to the model.
- **Horizon:** the number of future observations to predict. At hourly frequency,
  a horizon of 24 means the next 24 hours.
- **Seasonality:** a repeating pattern, such as a daily sales cycle.
- **Covariate:** an additional signal, such as a promotion schedule.

Distinguish a missing observation from a real zero. A missing sales record does
not automatically mean the shop sold nothing. Also check time zones, duplicates,
ordering, and whether every expected time interval is present.

For each project idea, answer: **What decision will someone make from this
forecast, how early do they need it, and what happens if it is wrong?**

**Practice:** open `../notebooks/00-start.ipynb`. Identify the target, frequency,
context and horizon. Explain why forecasting 48 hourly values differs from
forecasting 48 daily values.

## 2 Understand what Timestral does

Timestral is a pretrained numerical forecasting model. In our example we supply
historical demand and request a future horizon. We run inference using existing
weights; we are not training a model from scratch.

Learn the input shape: `(series, variates, time)`. A variate is one numerical
channel; a simple demand series has one. The installed API also accepts a
one-dimensional series, which our demo uses.

The output includes a median and quantiles. The median is the central prediction;
p10 and p90 describe a predictive range. An interval from p10 to p90 targets 80%
coverage, but its actual coverage must be measured on held-out data.

Only use future covariates that would actually be known when forecasting. A
planned promotion can qualify; tomorrow's observed sales cannot. Forecasting
with covariates also does not by itself establish the causal effect of an action.
[Official Timestral API and examples](https://github.com/mistralai/timestral)

**Practice:** run `uv run python -m scripts.demo`, then inspect
`artifacts/backtest.html`. Find the context, forecast horizon, median and
uncertainty band. Explain what uncertainty would mean for a stock decision.

## 3 Understand backtesting and data leakage

A backtest recreates a forecast at a past cutoff, then compares it with what
actually happened afterward. Future target values must remain hidden from the
forecasting system until scoring.

Our demo uses 336 historical hours and holds out the next 48. A random row split
would mix times and fail to represent forecasting into the future. For more
evidence, use multiple historical cutoffs, moving forward through time.
[Time ordered validation](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

Watch for leakage through preprocessing too: filling a gap using a later value,
fitting a scaler on the whole dataset, or including future outcomes in an agent
prompt can reveal information unavailable at the forecast cutoff.

Understand three measurements:

- **MAE:** average absolute forecast error, in the target's units. Lower is better
  for this metric, but its business importance depends on the decision.
- **Baseline:** a simple forecast to beat. Our seasonal naive baseline repeats the
  last observed day.
- **Interval coverage:** the fraction of held-out observations inside the
  predictive interval. Consider interval width too; very wide bands can cover
  outcomes without helping a decision.

Also measure the decision's value: for example, simulated stockouts versus wasted
stock. Good forecast accuracy alone does not establish a useful ordering policy.

A held-out split prevents leakage from that evaluation horizon. It does not
prove that a public dataset was absent from a pretrained model's training data.

**Practice:** read `../scripts/demo.py` and locate the split, the model call and
the scoring. Then run `uv run pytest -q`; the tests include a check that held-out
values never reach the forecaster.

## 4 Understand ClickHouse and useful SQL

ClickHouse is our analytics database. We will use it to obtain the historical
series and contextual facts that the forecasting and decision steps need.
The Python package is a client; installing it does not start a database server.
[Python client documentation](https://clickhouse.com/docs/integrations/language-clients/python/index)

Learn enough SQL to select an entity, filter a time range, aggregate into time
buckets, and return rows in chronological order. Know the difference between
`SUM`, `AVG` and `COUNT`: they represent different targets.

For example, the following illustrates an hourly sales query. It assumes a
`sales` table with `timestamp`, `product_id` and `units` columns; that table does
not exist in this starter workspace.

```sql
SELECT
    toStartOfInterval(timestamp, INTERVAL 1 HOUR, 'UTC') AS hour,
    sum(units) AS demand
FROM sales
WHERE product_id = {product_id:String}
  AND timestamp >= {start:DateTime}
  AND timestamp < {cutoff:DateTime}
GROUP BY hour
ORDER BY hour
```

Use UTC consistently for parameters and timestamps. Named parameters keep data
values separate from query text. Grouping existing rows does not fill missing
hours; check and resolve gaps before forecasting.
[Time bucket functions](https://clickhouse.com/docs/reference/functions/regular-functions/date-time-functions#tostartofinterval)

**Practice once credentials are available:** run the online doctor, then query
a small historical window from the chosen dataset. Explain what one returned
row means and check that every timestamp precedes the cutoff.

## 5 Understand Mistral and agent tool calling

Mistral Large 4 is the language model in the announced stack. It supports
structured outputs and function calling. We will use it to interpret forecast
results and propose decisions under explicit constraints.
[Model documentation](https://docs.mistral.ai/models/mistral-large-4-0)

Give it computed forecasts, current stock, lead times and relevant costs. Keep
the numerical forecast in Timestral and calculations in Python so that the
recommendation can refer to inspectable results.

Understand this tool cycle: the model requests a named function with arguments;
our Python code validates and executes an allowed function; the result returns
to the model; the model continues or produces a final answer. Function execution
belongs to our application, so we control what it can do.
[Function calling](https://docs.mistral.ai/inference/conversations/function-calling)

Useful tools might be `get_demand_history`, `forecast_demand` and
`get_inventory`. Start with a fixed Python sequence for preparation; introduce
model-selected tools when you understand what flexibility the agent needs.

Request a defined output structure, such as a proposed quantity, supporting
forecast and explanation. Validate it with Pydantic and application rules.
Well-formed JSON does not establish that the recommendation is correct.
[Structured outputs](https://docs.mistral.ai/inference/conversations/structured-output)

**Practice:** write down the inputs and expected output of one recommendation.
Include a case with low stock, a case with ample stock, and a case with missing
data. Before making API calls, decide how each should behave.

## 6 Understand tracing with Langfuse

A trace records one whole run. Child observations represent steps such as a
database query, forecast or model call; a generation observation represents an
LLM call. Instrument the outer run and the important steps inside it.

Langfuse supports tracing, evaluation and prompt management. Its SDK sends
observations to the configured Langfuse service. Short-lived scripts must flush
pending events before exiting.
[SDK documentation](https://langfuse.com/docs/observability/sdk/overview)

For our project, record the data cutoff, forecast horizon, model identity,
recommendation, timing and failures. Capture token usage when available, and
attach forecast and decision evaluation results. Keep API keys out of trace
payloads and log only the data the run needs.

**Practice once credentials are available:** make one small traced operation and
find it in the dashboard. Confirm its steps and outputs are visible. A successful
authentication check alone does not establish that traces are arriving.

## 7 Understand approval and reliable execution

Design the application with separate stages for proposing, reviewing and
executing an action. A model's output cannot approve its own proposal.

In the stock example, the person should see the exact product, quantity, expected
cost and reason before approving. If those details change, obtain approval for
the new proposal. Validate stock limits and budget in application code.

Prepare for timeouts and retries. Repeating a read is usually easy; repeating an
order can create a second order. An idempotency key lets the execution service
recognize a repeated request. For learning, simulate execution and record its
result instead of connecting a real purchasing service.

**Practice:** describe what happens if the user rejects the order, clicks approve
twice, or the execution request times out. Each case should have a defined result.

## 8 Understand how to demonstrate the whole system

A useful demo lets someone inspect the source history, forecast, held-out
performance, proposed action and approval state. Use Plotly for charts and a
small interface when the workflow is ready.

Make the decision concrete: “propose 30 additional units for tomorrow because
stock is below the chosen demand threshold,” with the assumptions visible.
Explain the tradeoff behind that threshold; p90 is not automatically the right
choice for every cost structure.

**Practice:** rehearse a three-minute walkthrough with one normal example and
one failure or rejection. Label replayed outputs clearly if cloud access is
unavailable during the demo.

## Suggested learning order

These are practice timeboxes, not promises about how long mastery takes.

| Order | Focus | Suggested time | A concrete result |
| --- | --- | --- | --- |
| 1 | Time series and local Timestral | 45–60 minutes | Explain every input and output in the notebook |
| 2 | Backtesting and leakage | 45–60 minutes | Explain the cutoff, baseline, MAE and coverage |
| 3 | ClickHouse and SQL | 45–60 minutes | Describe and query one clean historical series |
| 4 | Mistral and tool calling | 60–90 minutes | Define tools and validate a proposed decision |
| 5 | Langfuse | 30–45 minutes | Inspect a complete traced run |
| 6 | Approval and demonstration | 45–60 minutes | Walk through a proposal, rejection and simulated execution |

Start with the first two sessions; they work with the existing local environment
and cached model. Cloud exercises need credentials, and model API calls can
consume credits. Use the root [setup guide](../README.md) for connection details.

For initial preparation, leave deep transformer mathematics, fine-tuning, complex
multi-agent frameworks and Kubernetes for later. Focus on a correct, measurable
path from historical data to a decision someone can review.

## Readiness checklist

- [ ] I can explain each tool's role and where it runs.
- [ ] I can define the target, frequency, context, horizon and decision.
- [ ] I can explain the median, quantiles and measured interval coverage.
- [ ] I can show that future target values stay outside the forecasting inputs.
- [ ] I can compare a forecast with a seasonal baseline.
- [ ] I can obtain a correctly ordered historical series from ClickHouse.
- [ ] I can describe a tool call and validate a recommendation.
- [ ] I can find a complete agent run in Langfuse.
- [ ] I can explain how approval, rejection and duplicate execution are handled.
- [ ] I can show the forecast, evidence and proposed action in a short demo.
