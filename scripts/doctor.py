"""Check local dependencies, with optional read-only cloud authentication checks."""

import argparse
import importlib
import os
import sys
from importlib.metadata import version

from rich.console import Console
from rich.table import Table

from scripts.clients import (
    clickhouse_client,
    langfuse_client,
    load_config,
    mistral_client,
)

PACKAGES = {
    "mistralai": "mistralai.client",
    "clickhouse-connect": "clickhouse_connect",
    "langfuse": "langfuse",
    "timestral": "timestral",
    "torch": "torch",
    "numpy": "numpy",
    "pandas": "pandas",
    "pyarrow": "pyarrow",
    "scikit-learn": "sklearn",
    "plotly": "plotly",
    "streamlit": "streamlit",
    "jupyterlab": "jupyterlab",
    "ipykernel": "ipykernel",
}
REQUIRED = {
    "Mistral": ("MISTRAL_API_KEY",),
    "ClickHouse": ("CLICKHOUSE_HOST",),
    "Langfuse": ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"),
}
console = Console()


def check_service(service: str) -> None:
    if service == "Mistral":
        with mistral_client() as client:
            models = client.models.list()
            selected = os.getenv("MISTRAL_MODEL", "mistral-large-4-0")
            if selected not in {model.id for model in models.data}:
                raise ValueError("Configured model is not available; check MISTRAL_MODEL")
    elif service == "ClickHouse":
        with clickhouse_client() as client:
            if client.query("SELECT 1", settings={"readonly": 1}).result_rows != [(1,)]:
                raise RuntimeError("Unexpected health-check response")
    else:
        client = langfuse_client()
        try:
            if not client.auth_check():
                raise RuntimeError("Authentication failed")
        finally:
            client.shutdown()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online", action="store_true", help="Check configured cloud services")
    parser.add_argument(
        "--model", action="store_true", help="Also load Timestral from its local cache only"
    )
    args = parser.parse_args()
    load_config()
    failures = 0
    console.print(f"Python {sys.version.split()[0]} | {sys.executable}")
    table = Table("Dependency", "Version", "Import")
    for package, module in PACKAGES.items():
        try:
            importlib.import_module(module)
            table.add_row(package, version(package), "OK")
        except Exception as exc:
            failures += 1
            table.add_row(package, "-", f"FAIL ({type(exc).__name__})")
    console.print(table)

    if args.model:
        try:
            from timestral import TimestralForecaster

            model_id = os.getenv("TIMESTRAL_MODEL", "mistralai/Timestral-5M")
            TimestralForecaster.from_pretrained(model_id, device="cpu", local_files_only=True)
            console.print("Timestral: cached weights load successfully on CPU")
        except Exception as exc:
            failures += 1
            console.print(f"Timestral cache: FAIL ({type(exc).__name__})")
            console.print("Cache weights: uv run python -m scripts.grid backtest --download-model")

    for service, keys in REQUIRED.items():
        missing = [key for key in keys if not os.getenv(key, "").strip()]
        if missing:
            console.print(f"{service}: configuration missing {', '.join(missing)}")
            if args.online:
                failures += 1
        elif not args.online:
            console.print(f"{service}: configured (connection not checked)")
        else:
            try:
                check_service(service)
                console.print(f"{service}: connection OK")
            except Exception as exc:
                failures += 1
                # SDK exception strings can contain credentials or request bodies.
                console.print(f"{service}: FAIL ({type(exc).__name__}); check .env and access")

    console.print(
        "Cloud calls are disabled; use --online to check credentials."
        if not args.online
        else "Online checks finished (no inference calls or database writes)."
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
