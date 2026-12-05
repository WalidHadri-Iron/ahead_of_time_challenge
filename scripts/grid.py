"""FlexWindow command line: data refresh, ClickHouse load, backtest and a one-shot agent run.

uv run python -m scripts.grid data --download          # full history since 2023 + live feed
uv run python -m scripts.grid data --refresh           # live feed only (seconds)
uv run python -m scripts.grid data --prices            # day-ahead prices, 14 European zones
uv run python -m scripts.grid data --to-clickhouse     # create tables, load grid and prices
uv run python -m scripts.grid backtest                 # carbon: artifacts/flexwindow-backtest.*
uv run python -m scripts.grid price-backtest           # GridFlex: artifacts/gridflex-backtest.*
uv run python -m scripts.grid forecast-all             # 72 h price forecast for every zone, stored
uv run python -m scripts.grid ask "Run a 4h 80 kW training job before Monday 08:00"
"""

from __future__ import annotations

import argparse
import json
import uuid

import pandas as pd
from rich import print
from rich.table import Table

from aot import grid, prices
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
    if args.prices:
        table = prices.download(prices.ZONES, since="2026-01-01")
        print(f"{len(table)} hourly prices for {table['zone'].nunique()} zones → {prices.CACHE}")
    if args.to_clickhouse:
        from aot.store import ClickHouseStore
        from scripts.clients import clickhouse_client

        store = ClickHouseStore(clickhouse_client())
        store.ensure_schema()
        print(f"Inserted {store.upsert_grid(frame)} rows into grid_hourly")
        table = prices.load()
        for start in range(0, len(table), 50_000):
            store.upsert_prices(table.iloc[start : start + 50_000])
        print(f"Inserted {len(table)} rows into prices_hourly ({table['zone'].nunique()} zones)")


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


def cmd_price_backtest(args) -> None:
    from aot.evaluation import PriceJob, run_price_backtest

    series = prices.zone_series(prices.load(), args.zone)
    end = args.end or (series.dropna().index[-1] - pd.Timedelta(days=5)).strftime("%Y-%m-%d")
    job = PriceJob(duration_hours=args.hours, max_chunks=args.runs, window_hours=args.window)
    model = TimestralModel(args.model, local_files_only=not args.download_model)
    result, summary = run_price_backtest(series, model, args.start, end, job)
    summary["zone"] = args.zone
    out = ROOT / "artifacts"
    out.mkdir(exist_ok=True)
    stem = f"gridflex-backtest{'-' + args.tag if args.tag else ''}"
    result.to_csv(out / f"{stem}.csv", index=False)
    (out / f"{stem}.json").write_text(json.dumps(summary, indent=2, default=str) + "\n")
    table = Table("policy", "€/MWh paid", "vs run now", "vs published only", "oracle captured")
    for name, row in summary["policies"].items():
        table.add_row(
            name,
            f"{row['eur_mwh']:.1f}",
            f"{row['vs_run_now_pct']:+.1f}%",
            f"{row['vs_published_only_pct']:+.1f}%",
            f"{row['oracle_saving_captured_pct']}%",
        )
    print(table)
    print(summary["timestral_vs_published_only"], summary["forecast_tail"])
    print(f"{summary['period']}; wrote artifacts/{stem}.*")


def cmd_forecast_all(args) -> None:
    """The forecast agent at scale: every zone, published prices + Timestral, stored."""
    from aot.store import open_store

    store = open_store(grid.load_hourly, prices.load)
    store.ensure_schema()
    model = TimestralModel(args.model)
    as_of = pd.Timestamp.now(tz="UTC").floor("h")
    end = as_of + pd.Timedelta(hours=args.hours)
    table = Table("zone", "published h", "forecast h", "p50 mean €/MWh", "forecast_id")
    for zone in store.zones():
        try:
            path, timestral = prices.price_path(
                store.price_series(zone, published_by=as_of), as_of, end, model, zone
            )
        except ValueError as exc:
            table.add_row(zone, "-", "-", "-", f"skipped: {exc}")
            continue
        forecast_id = store.save_forecast(timestral) if timestral else ""
        table.add_row(
            zone,
            str(path.known_steps),
            str(len(path.index) - path.known_steps),
            f"{path.median.mean():.1f}",
            forecast_id,
        )
    print(table)
    print(f"Stored in {store.backend}; score later with: SELECT * FROM forecast_accuracy")


def cmd_ask(args) -> None:
    from aot.agent import Toolbox, run_agent
    from aot.store import open_store

    store = open_store(grid.load_hourly, prices.load)
    as_of = pd.Timestamp.now(tz="UTC").floor("h")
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
    for proposal in toolbox.proposals:
        print(f"Proposal {proposal.proposal_id} ({proposal.job.name}) awaits approval in the app.")
    print(f"Model calls: {len(toolbox.usage)}, cost ${turn.cost_usd:.4f}")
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
    data.add_argument("--prices", action="store_true")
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
    pb = sub.add_parser("price-backtest")
    pb.add_argument("--zone", default="FR")
    pb.add_argument("--start", default="2026-10-16")
    pb.add_argument("--end", default=None)
    pb.add_argument("--hours", type=int, default=12)
    pb.add_argument("--runs", type=int, default=3)
    pb.add_argument("--window", type=int, default=96)
    pb.add_argument("--model", default=None)
    pb.add_argument("--tag", default="")
    pb.add_argument("--download-model", action="store_true")
    pb.set_defaults(func=cmd_price_backtest)
    fa = sub.add_parser("forecast-all")
    fa.add_argument("--hours", type=int, default=72)
    fa.add_argument("--model", default=None)
    fa.set_defaults(func=cmd_forecast_all)
    ask = sub.add_parser("ask")
    ask.add_argument("prompt")
    ask.set_defaults(func=cmd_ask)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
