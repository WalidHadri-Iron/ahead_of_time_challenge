"""Ahead of Time engine: forecast a signal, compare feasible actions, propose one for approval.

Modules:
    grid        French grid data (RTE éCO2mix) download and hourly frame
    forecasting Timestral wrapper, baselines and forecast metrics
    planning    Job model and the constrained schedule planner
    evaluation  Rolling forecast and decision backtest on realized outcomes
    store       ClickHouse store (plus an in-memory twin for tests and offline demos)
    approval    Human approval gate; the only path from proposal to (simulated) execution
    tracing     Langfuse helpers that become no-ops without credentials
    agent       Mistral Large 4 tool-calling agent that proposes, never executes
"""

TIMEZONE = "Europe/Paris"
