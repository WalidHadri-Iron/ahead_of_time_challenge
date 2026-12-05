"""Web API smoke tests, offline: in-memory store, no Mistral, no Langfuse.

The server module builds its store at import, so the environment is cleared first. Planning
uses the cached Timestral weights; the test is skipped when they are not cached.
"""

import importlib
import os

import pandas as pd
import pytest


@pytest.fixture(scope="module")
def client():
    for key in ("CLICKHOUSE_HOST", "MISTRAL_API_KEY", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        os.environ[key] = ""
    os.environ["TIMESTRAL_DEVICE"] = os.environ.get("TIMESTRAL_DEVICE", "cpu") or "cpu"
    try:
        from starlette.testclient import TestClient

        import api.server as server

        importlib.reload(server)
    except Exception as exc:  # missing caches or weights on this machine
        pytest.skip(f"API cannot start offline here: {exc}")
    if not server.STORE.zones():
        pytest.skip("No cached prices")
    return TestClient(server.app)


def test_status_and_market(client):
    status = client.get("/api/status").json()
    assert status["store"] == "memory" and "FR" in status["zones"]
    assert status["services"] == {"clickhouse": False, "mistral": False, "langfuse": False}
    market = client.get("/api/market", params={"zone": "FR", "hours": 24}).json()
    kinds = {r["kind"] for r in market["rows"]}
    assert {"past", "published"} <= kinds
    future = [r for r in market["rows"] if r["kind"] != "past"]
    assert len(future) == 24
    published = [r for r in future if r["kind"] == "published"]
    assert all(r["p10"] == r["p50"] == r["p90"] for r in published)


def test_replan_then_approval_is_human_and_happens_once(client):
    deadline = (pd.Timestamp.now(tz="Europe/Paris") + pd.Timedelta(hours=40)).strftime(
        "%Y-%m-%dT%H:00"
    )
    body = {
        "session": "pytest",
        "risk": "Cheapest",
        "confirm": True,
        "job": {
            "name": "batch",
            "duration_hours": 3,
            "power_kw": 100,
            "deadline": deadline,
            "max_chunks": 1,
            "blackouts": [],
            "idle_cost": 0,
        },
    }
    state = client.post("/api/replan", json=body).json()
    assert "error" not in state, state
    assert [s["agent"] for s in state["turn"]["steps"]][:2] == ["Scheduling agent", "Risk critic"]
    proposal = state["proposals"][-1]
    assert proposal["status"] == "proposed" and proposal["job"] == "batch"
    pid = proposal["proposal_id"]
    empty = client.post(f"/api/proposals/{pid}/approve", json={"reviewer": " "})
    assert empty.status_code == 400 and "reviewer" in empty.json()["error"]
    done = client.post(f"/api/proposals/{pid}/approve", json={"reviewer": "pytest"})
    assert done.status_code == 200 and done.json()["status"] == "executed"
    again = client.post(f"/api/proposals/{pid}/approve", json={"reviewer": "pytest"})
    assert again.status_code == 400
    events = [e["event"] for e in client.get(f"/api/proposals/{pid}/events").json()]
    assert events == ["proposed", "approved", "executed"]
