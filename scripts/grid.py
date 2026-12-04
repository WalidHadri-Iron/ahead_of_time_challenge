"""FlexWindow command line: data refresh, ClickHouse load, backtest and a one-shot agent run.

uv run python -m scripts.grid data --download          # full history since 2023 + live feed
uv run python -m scripts.grid data --refresh           # live feed only (seconds)
uv run python -m scripts.grid data --to-clickhouse     # create tables and load grid_hourly
uv run python -m scripts.grid backtest                 # artifacts/flexwindow-backtest.*
uv run python -m scripts.grid ask "Run a 4h 80 kW training job before Monday 08:00"
"""

from __future__ import annotations

import argparse
import json
import uuid

import pandas as pd
from rich import print
from rich.table import Table

from aot import grid
from aot.evaluation import DecisionSpec, run_backtest
from aot.forecasting import TimestralModel
from scripts.clients import ROOT, load_config


def cmd_data(args) -> None:
    if args.download or args.refresh:
        paths = grid.download(which=("tr",) if args.refresh else ("def", "tr"))
        print(f"Downloaded {[p.name for p in paths]}")
    frame = grid.load_hourly()
    print(
        f"{len(frame)} hourly rows, {frame.index.min()} → {frame.index.max()}; "
        f"latest observed hour {grid.last_observed(frame)}"
    )
    if args.to_clickhouse:
        from aot.store import ClickHouseStore
        from scripts.clients import clickhouse_client

        store = ClickHouseStore(clickhouse_client())
        store.ensure_schema()
        print(f"Inserted {store.upsert_grid(frame)} rows into grid_hourly")


def cmd_backtest(args) -> None:
    frame = grid.load_hourly()
    end = args.end or (grid.last_observed(frame) - pd.Timedelta(days=2)).strftime("%Y-%m-%d")
    spec = DecisionSpec(duration_hours=args.hours, window_hours=args.window)
    model = TimestralModel(args.model, local_files_only=not args.download_model)
    result, summary = run_backtest(frame, model, args.start, end, spec)
    out = ROOT / "artifacts"
    out.mkdir(exist_ok=True)
    result.to_csv(out / "flexwindow-backtest.csv", index=False)
    (out / "flexwindow-backtest.json").write_text(json.dumps(summary, indent=2) + "\n")
    table = Table("policy", "realized g/kWh", "vs run now", "oracle saving captured")
    for name, row in summary["policies"].items():
        table.add_row(
            name,
            f"{row['realized_g_per_kwh']:.2f}",
            f"{row['vs_run_now_pct']:+.1f}%",
            f"{row['oracle_saving_captured_pct']}%",
        )
    print(table)
    print(summary["forecast"], f"\n{summary['period']}; wrote artifacts/flexwindow-backtest.*")


def cmd_ask(args) -> None:
    from aot.agent import Toolbox, run_agent
    from aot.store import open_store

    store = open_store(grid.load_hourly)
    frame = store.grid_frame()
    as_of = grid.last_observed(frame) + pd.Timedelta(hours=1)
    toolbox = Toolbox(store=store, model=TimestralModel(), as_of=as_of)
    turn = run_agent(
        [{"role": "user", "content": args.prompt}],
        toolbox,
        session_id=f"cli-{uuid.uuid4().hex[:8]}",
    )
    for entry in turn.tool_log:
        print(
            f"[dim]{entry['tool']}({json.dumps(entry['arguments'])[:160]}) ok={entry['ok']}[/dim]"
        )
    print(turn.reply)
    if toolbox.proposal:
        print(f"Proposal {toolbox.proposal.proposal_id} awaits approval (Streamlit review panel).")
    if turn.trace_url:
        print(f"Trace: {turn.trace_url}")


def main() -> None:
    load_config()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(required=True)
    data = sub.add_parser("data")
    data.add_argument("--download", action="store_true")
    data.add_argument("--refresh", action="store_true")
    data.add_argument("--to-clickhouse", action="store_true")
    data.set_defaults(func=cmd_data)
    bt = sub.add_parser("backtest")
    bt.add_argument("--start", default="2026-10-16")
    bt.add_argument("--end", default=None)
    bt.add_argument("--hours", type=int, default=4)
    bt.add_argument("--window", type=int, default=40)
    bt.add_argument("--model", default=None)
    bt.add_argument("--download-model", action="store_true")
    bt.set_defaults(func=cmd_backtest)
    ask = sub.add_parser("ask")
    ask.add_argument("prompt")
    ask.set_defaults(func=cmd_ask)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
