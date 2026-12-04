# Ahead of Time — hackathon workspace

Prepared for [Mistral × ClickHouse, Paris, 5 December 2026](https://luma.com/clickh-mistral-hack-paris).
The event theme is **forecast, then prescribe**. The announced stack is Timestral,
Mistral Large 4, ClickHouse and Langfuse. Present a held-out backtest, trace every
agent run, and require human approval before an agent takes real-world action.
The organizers advertise API/cloud credits, datasets and a SQL forecasting starter
kit at the event; this workspace is independent preparation, not that official kit.

## Start here

The local Python 3.12 environment is already installed in `.venv`.
Run these commands from this folder; `uv run` selects it automatically:

```bash
uv run python -m scripts.doctor --model
uv run python -m scripts.demo
uv run jupyter lab --no-browser
```

Keep the terminal running and open the latest `http://localhost:8888/lab?token=...`
URL printed by Jupyter in your browser. This workspace runs under WSL2, so you can
paste that URL into your Windows browser. `--no-browser` avoids the Linux
`xdg-open` errors when no Linux browser is available. If Jupyter selects a different
port, use the URL it prints. Stop the server with Ctrl+C and confirm shutdown.

Run these commands as your normal user, without `sudo`. `uv` is installed in your
user's `~/.local/bin`, which is not on sudo's default PATH; this environment does
not require root permissions. Missing cloud credentials in the doctor output are
expected until you complete the account configuration below.

The small Timestral-5M model has been downloaded into the normal Hugging Face
cache on this machine. The demo uses cached weights by default and needs no API
keys. It writes results to `artifacts/backtest.csv`, `artifacts/metrics.json`, and
`artifacts/backtest.html`. Open the HTML file in a browser; its chart works offline.
`notebooks/00-start.ipynb` is an interactive starting point.

For a regular activated shell:

```bash
source .venv/bin/activate
python --version
```

VS Code is configured to select `.venv/bin/python`. In Jupyter, choose
**Ahead of Time (.venv)** (or select this folder's `.venv` interpreter in VS Code).

## FlexWindow: the project we are taking to the event

Read [ideas/10-game-plan.md](ideas/10-game-plan.md) first. Everything below runs
offline with no API keys. The models and grid data are already cached.

```bash
uv run python -m scripts.grid data --refresh     # pull the live RTE feed (seconds)
uv run python -m scripts.grid backtest           # decision backtest → artifacts/flexwindow-backtest.*
uv run streamlit run app/streamlit_app.py        # demo UI (form mode until MISTRAL_API_KEY is set)
uv run pytest -q                                 # 19 tests: planner, leakage, approval gate, agent
```

With credentials in `.env`, run `scripts.grid data --to-clickhouse` once. After that the
app and `uv run python -m scripts.grid ask "..."` use ClickHouse, Mistral Large 4 and
Langfuse automatically.

## Installed tools

| Purpose | Packages |
| --- | --- |
| Local forecasting | Official Timestral package, CPU-only PyTorch |
| Agents and model APIs | `mistralai[agents]`, HTTPX, Pydantic |
| Analytics database | `clickhouse-connect` |
| Tracing and evaluation | `langfuse` |
| Data and backtesting | NumPy, pandas, PyArrow, scikit-learn |
| Charts and demo UI | Plotly, Streamlit |
| Exploration | JupyterLab, ipykernel |
| Development | pytest, Ruff, python-dotenv, Rich |

Exact package versions are in `uv.lock`; Timestral's Git revision is pinned.
Linux/Windows use the explicit PyTorch CPU index so CUDA packages are unnecessary.
No Docker, GPU or local database server is required for this setup. ClickHouse
and Langfuse clients are ready for their hosted services; neither service is
running locally. LibreChat is an event partner, not listed as a required tool,
and is not installed here.

## Connect your hackathon accounts

An ignored `.env` file is ready for your credentials. Use the organizer-provided
credits/accounts when available, or your own accounts:

1. [Mistral Studio](https://console.mistral.ai/): fill `MISTRAL_API_KEY`.
   `MISTRAL_MODEL` defaults to the documented Large 4 ID, `mistral-large-4-0`;
   confirm the model available to your hackathon account.
2. [ClickHouse Cloud](https://console.clickhouse.cloud/): copy the HTTPS connection
   hostname, port, user, password and database into the `CLICKHOUSE_*` fields.
   Supply the hostname alone, without `https://`. TLS and port 8443 are the defaults.
3. [Langfuse](https://cloud.langfuse.com/): create/select a project and copy its
   public and secret keys. Match `LANGFUSE_BASE_URL` to your project's region.

Then verify authentication and access:

```bash
uv run python -m scripts.doctor --online --model
```

The normal doctor command only checks local imports and configuration presence.
`--online` additionally lists accessible Mistral models, runs `SELECT 1` in
ClickHouse, and checks Langfuse authentication. Missing credentials make that
command fail; it makes no inference requests or database writes. Cloud access
cannot be verified until credentials are supplied. It also does not verify trace
ingestion; confirm your first real agent trace in Langfuse.

Reusable connection helpers live in `scripts/clients.py`. They load no secrets
and make no connections until called. For a traced agent operation, wrap the
whole run and its model calls, for example:

```python
import os
from scripts.clients import load_config, langfuse_client, mistral_client

load_config()
tracing = langfuse_client()
try:
    with tracing.start_as_current_observation(name="forecast-and-prescribe"):
        # Load historical data from ClickHouse and forecast it with Timestral here.
        with mistral_client() as model:
            with tracing.start_as_current_observation(
                name="recommend-action",
                as_type="generation",
                model=os.environ["MISTRAL_MODEL"],
            ):
                response = model.chat.complete(
                    model=os.environ["MISTRAL_MODEL"],
                    messages=[{"role": "user", "content": "Explain this forecast: ..."}],
                    max_tokens=300,
                )
        # Show a proposed action to a person; add approval before executing any action.
finally:
    tracing.shutdown()  # Flush the short-lived process's traces.
```

This snippet makes a paid API call when you run it. Add relevant inputs, outputs,
token usage and evaluation scores to your traces as you build the actual agent.

## Backtest preparation

The included demo generates synthetic hourly demand, withholds the final 48 hours,
and passes only the preceding 336 hours to Timestral. It compares median forecasts
against a daily seasonal naive baseline using MAE, and reports empirical coverage
of the p10–p90 interval. This is a setup exercise, not a finished submission.

For the hackathon, replace it with the chosen dataset, choose the time split before
model development, fit transformations only on the historical partition, and keep
future target values out of forecasts and agent prompts. Preserve the cutoff,
baseline and error metrics for your demo. A chronological split prevents context
leakage; it does not prove a public dataset was absent from model pretraining.

## Recreate or extend the environment

On another machine, install [uv](https://docs.astral.sh/uv/getting-started/installation/)
and Git, then:

```bash
uv sync --locked
cp .env.example .env
chmod 600 .env
uv run python -m ipykernel install --prefix .venv --name ahead-of-time \
  --display-name 'Ahead of Time (.venv)'
uv run python -m scripts.demo --download-model
uv run python -m scripts.doctor --model
```

The first sync and model download need internet. The Hugging Face model cache is
outside this repository; copying this folder alone does not copy cached weights.
Change `TIMESTRAL_MODEL` in `.env` to try a larger official model, then run the
demo with `--download-model` to cache it. The default 5M model is a fast CPU check.

```bash
uv add <package>                  # Runtime dependency; updates pyproject + lock
uv add --dev <package>            # Development dependency
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
uv pip check
```

Keep `.env`, downloaded datasets and generated artifacts out of commits; the
included `.gitignore` covers them. Use `data/` for input datasets, `artifacts/`
for generated outputs and `notebooks/` for exploration.

## References

- [Official event page](https://luma.com/clickh-mistral-hack-paris)
- [Official Timestral source and forecasting API](https://github.com/mistralai/timestral)
- [Mistral Large 4](https://docs.mistral.ai/models/mistral-large-4-0)
- [Mistral Python SDK](https://github.com/mistralai/client-python) — installed SDK uses `from mistralai.client import Mistral`
- [ClickHouse Python client](https://clickhouse.com/docs/integrations/language-clients/python/intro)
- [Langfuse SDK setup](https://langfuse.com/docs/observability/sdk/overview)
