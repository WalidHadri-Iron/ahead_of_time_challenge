"""Persistence: grid history, forecasts, proposals and an append-only decision audit log.

`ClickHouseStore` is the real backend (ClickHouse Cloud or any server reachable by
clickhouse-connect). `MemoryStore` implements the same interface in pandas for tests and
for an offline demo; it cannot run ad-hoc SQL. A proposal's status is its latest event in
`decision_events` (proposed → approved → executed, or rejected / expired).
"""

from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

import pandas as pd

from aot.forecasting import ForecastResult
from aot.planning import Job, Plan

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS grid_hourly (
        ts DateTime('UTC'),
        co2 Nullable(Float32) COMMENT 'gCO2/kWh, RTE taux_co2 hourly mean',
        load_mw Nullable(Float32) COMMENT 'observed national consumption',
        load_fc_j1_mw Nullable(Float32) COMMENT 'RTE day-ahead consumption forecast',
        ingested_at DateTime64(3, 'UTC') DEFAULT now64(3)
    ) ENGINE = ReplacingMergeTree(ingested_at) ORDER BY ts""",
    """CREATE TABLE IF NOT EXISTS forecasts (
        forecast_id String,
        issued_at DateTime('UTC'),
        model LowCardinality(String),
        ts DateTime('UTC'),
        quantile Float32,
        value Float32
    ) ENGINE = MergeTree ORDER BY (forecast_id, ts, quantile)""",
    """CREATE TABLE IF NOT EXISTS proposals (
        proposal_id String,
        created_at DateTime64(3, 'UTC'),
        job_json String,
        options_json String,
        chosen String,
        slots Array(DateTime('UTC')),
        expected_kg Float64,
        run_now_kg Float64,
        forecast_id String,
        rationale String,
        trace_id String
    ) ENGINE = MergeTree ORDER BY proposal_id""",
    """CREATE TABLE IF NOT EXISTS decision_events (
        proposal_id String,
        at DateTime64(3, 'UTC'),
        event LowCardinality(String),
        actor String,
        note String
    ) ENGINE = MergeTree ORDER BY (proposal_id, at)""",
    """CREATE TABLE IF NOT EXISTS scheduled_jobs (
        proposal_id String,
        job_name String,
        slot DateTime('UTC'),
        power_kw Float64,
        scheduled_at DateTime64(3, 'UTC')
    ) ENGINE = MergeTree ORDER BY (slot, proposal_id)""",
]

READ_ONLY_PATTERN = re.compile(r"^\s*(SELECT|WITH|DESCRIBE|SHOW|EXPLAIN)\b", re.IGNORECASE)


def now_utc() -> datetime:
    return datetime.now(UTC)


@dataclass
class Proposal:
    job: Job
    options: list[Plan]
    chosen: str
    forecast_id: str
    rationale: str = ""
    trace_id: str = ""
    proposal_id: str = field(default_factory=lambda: f"prop-{uuid.uuid4().hex[:10]}")
    created_at: datetime = field(default_factory=now_utc)

    @property
    def plan(self) -> Plan:
        return next(p for p in self.options if p.label == self.chosen)

    @property
    def run_now_kg(self) -> float:
        return next(p.expected_kg for p in self.options if p.policy == "run_now")

    def record(self) -> dict:
        options = [
            {**p.as_row(), "policy": p.policy, "slots": [s.isoformat() for s in p.slots]}
            for p in self.options
        ]
        return {
            "proposal_id": self.proposal_id,
            "created_at": self.created_at,
            "job_json": self.job.model_dump_json(),
            "options_json": json.dumps(options),
            "chosen": self.chosen,
            "slots": [s.to_pydatetime() for s in self.plan.slots],
            "expected_kg": self.plan.expected_kg,
            "run_now_kg": self.run_now_kg,
            "forecast_id": self.forecast_id,
            "rationale": self.rationale,
            "trace_id": self.trace_id,
        }


def _forecast_rows(forecast_id: str, forecast: ForecastResult) -> pd.DataFrame:
    long = forecast.quantiles.stack().rename("value").reset_index()
    long.columns = ["ts", "quantile", "value"]
    long.insert(0, "model", forecast.model)
    long.insert(0, "issued_at", forecast.issued_at)
    long.insert(0, "forecast_id", forecast_id)
    return long


class MemoryStore:
    """Same interface as ClickHouseStore, held in memory. No SQL."""

    backend = "memory"

    def __init__(self, grid: pd.DataFrame | None = None):
        self.grid = grid if grid is not None else pd.DataFrame()
        self.forecasts: dict[str, pd.DataFrame] = {}
        self.proposals: dict[str, dict] = {}
        self.events: list[dict] = []
        self.scheduled: list[dict] = []

    def ensure_schema(self) -> None:
        pass

    def upsert_grid(self, frame: pd.DataFrame) -> int:
        self.grid = frame if self.grid.empty else frame.combine_first(self.grid)
        return len(frame)

    def grid_frame(self, before: pd.Timestamp | None = None) -> pd.DataFrame:
        return self.grid if before is None else self.grid[self.grid.index < before]

    def save_forecast(self, forecast: ForecastResult) -> str:
        forecast_id = f"fc-{uuid.uuid4().hex[:10]}"
        self.forecasts[forecast_id] = _forecast_rows(forecast_id, forecast)
        return forecast_id

    def save_proposal(self, proposal: Proposal) -> None:
        self.proposals[proposal.proposal_id] = proposal.record()
        self.add_event(proposal.proposal_id, "proposed", "agent", proposal.chosen)

    def add_event(self, proposal_id: str, event: str, actor: str, note: str = "") -> None:
        self.events.append(
            {
                "proposal_id": proposal_id,
                "at": now_utc(),
                "event": event,
                "actor": actor,
                "note": note,
            }
        )

    def status(self, proposal_id: str) -> str | None:
        events = [e for e in self.events if e["proposal_id"] == proposal_id]
        return events[-1]["event"] if events else None

    def get_proposal(self, proposal_id: str) -> dict | None:
        return self.proposals.get(proposal_id)

    def list_proposals(self, limit: int = 50) -> pd.DataFrame:
        rows = [
            {**{k: v for k, v in p.items() if k != "options_json"}, "status": self.status(pid)}
            for pid, p in self.proposals.items()
        ]
        frame = pd.DataFrame(rows)
        return frame.sort_values("created_at", ascending=False).head(limit) if rows else frame

    def events_for(self, proposal_id: str) -> pd.DataFrame:
        return pd.DataFrame([e for e in self.events if e["proposal_id"] == proposal_id])

    def schedule(self, proposal_id: str, job_name: str, slots, power_kw: float) -> None:
        at = now_utc()
        self.scheduled += [
            {
                "proposal_id": proposal_id,
                "job_name": job_name,
                "slot": s,
                "power_kw": power_kw,
                "scheduled_at": at,
            }
            for s in slots
        ]

    def run_readonly_sql(self, sql: str) -> pd.DataFrame:
        raise NotImplementedError("Ad-hoc SQL needs the ClickHouse backend (set CLICKHOUSE_HOST)")


class ClickHouseStore(MemoryStore):
    """ClickHouse-backed store. Inherits nothing stateful: every method hits the server."""

    backend = "clickhouse"

    def __init__(self, client):
        self.client = client

    def ensure_schema(self) -> None:
        for statement in SCHEMA:
            self.client.command(statement)

    def upsert_grid(self, frame: pd.DataFrame) -> int:
        data = frame.reset_index().rename(columns={"index": "ts"})
        data = data[["ts", "co2", "load_mw", "load_fc_j1_mw"]].astype(
            {"co2": "float64", "load_mw": "float64", "load_fc_j1_mw": "float64"}
        )
        data = data.astype(object).where(data.notna(), None)
        self.client.insert(
            "grid_hourly",
            data.values.tolist(),
            column_names=["ts", "co2", "load_mw", "load_fc_j1_mw"],
        )
        return len(data)

    def grid_frame(self, before: pd.Timestamp | None = None) -> pd.DataFrame:
        where = "WHERE ts < {before:DateTime('UTC')}" if before is not None else ""
        frame = self.client.query_df(
            f"SELECT ts, co2, load_mw, load_fc_j1_mw FROM grid_hourly FINAL {where} ORDER BY ts",
            parameters={"before": before.to_pydatetime()} if before is not None else None,
        )
        frame["ts"] = pd.to_datetime(frame["ts"], utc=True)
        frame = frame.set_index("ts").astype("float32")
        return frame.asfreq("1h")

    def save_forecast(self, forecast: ForecastResult) -> str:
        forecast_id = f"fc-{uuid.uuid4().hex[:10]}"
        rows = _forecast_rows(forecast_id, forecast)
        rows["ts"] = rows["ts"].dt.to_pydatetime()
        self.client.insert("forecasts", rows.values.tolist(), column_names=list(rows.columns))
        return forecast_id

    def save_proposal(self, proposal: Proposal) -> None:
        record = proposal.record()
        self.client.insert("proposals", [list(record.values())], column_names=list(record))
        self.add_event(proposal.proposal_id, "proposed", "agent", proposal.chosen)

    def add_event(self, proposal_id: str, event: str, actor: str, note: str = "") -> None:
        self.client.insert(
            "decision_events",
            [[proposal_id, now_utc(), event, actor, note]],
            column_names=["proposal_id", "at", "event", "actor", "note"],
        )

    def status(self, proposal_id: str) -> str | None:
        rows = self.client.query(
            "SELECT argMax(event, at) FROM decision_events WHERE proposal_id = {p:String}",
            parameters={"p": proposal_id},
        ).result_rows
        return rows[0][0] if rows and rows[0][0] else None

    def get_proposal(self, proposal_id: str) -> dict | None:
        result = self.client.query(
            "SELECT * FROM proposals WHERE proposal_id = {p:String} LIMIT 1",
            parameters={"p": proposal_id},
        )
        return (
            dict(zip(result.column_names, result.result_rows[0], strict=True))
            if result.result_rows
            else None
        )

    def list_proposals(self, limit: int = 50) -> pd.DataFrame:
        return self.client.query_df(
            """SELECT p.proposal_id, p.created_at, p.chosen, p.slots, p.expected_kg, p.run_now_kg,
                      p.rationale, p.trace_id, e.status
               FROM proposals AS p
               LEFT JOIN (SELECT proposal_id, argMax(event, at) AS status
                          FROM decision_events GROUP BY proposal_id) AS e USING proposal_id
               ORDER BY p.created_at DESC LIMIT {n:UInt32}""",
            parameters={"n": limit},
        )

    def events_for(self, proposal_id: str) -> pd.DataFrame:
        return self.client.query_df(
            "SELECT * FROM decision_events WHERE proposal_id = {p:String} ORDER BY at",
            parameters={"p": proposal_id},
        )

    def schedule(self, proposal_id: str, job_name: str, slots, power_kw: float) -> None:
        at = now_utc()
        self.client.insert(
            "scheduled_jobs",
            [[proposal_id, job_name, pd.Timestamp(s).to_pydatetime(), power_kw, at] for s in slots],
            column_names=["proposal_id", "job_name", "slot", "power_kw", "scheduled_at"],
        )

    def run_readonly_sql(self, sql: str, max_rows: int = 200) -> pd.DataFrame:
        """Agent-facing SQL: one read-only statement, server-enforced limits."""
        if not READ_ONLY_PATTERN.match(sql) or ";" in sql.strip().rstrip(";"):
            raise ValueError("Only one read-only SELECT/WITH/DESCRIBE/SHOW/EXPLAIN statement")
        return self.client.query_df(
            sql.strip().rstrip(";"),
            settings={
                "readonly": 1,
                "max_execution_time": 10,
                "max_result_rows": max_rows,
                "result_overflow_mode": "break",
            },
        )


def open_store(grid_loader=None):
    """ClickHouse when CLICKHOUSE_HOST is set, else memory (optionally preloaded)."""
    if os.getenv("CLICKHOUSE_HOST"):
        from scripts.clients import clickhouse_client

        return ClickHouseStore(clickhouse_client())
    return MemoryStore(grid_loader() if grid_loader else None)
