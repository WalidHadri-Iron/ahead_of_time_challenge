"""Research pilot: cached Timestral vs weekly baselines on UCI daily bike counts.

Run from the project root:
    uv run python ideas/experiments/forecast_pilot.py --download

The capacity cost is a declared synthetic proxy, not measured operating savings.
No LLM, database, or tracing service is called by this numerical experiment.
"""

import argparse
import hashlib
import json
import platform
import time
import zipfile
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
import torch
from huggingface_hub import try_to_load_from_cache
from timestral import TimestralForecaster

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE_URL = "https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip"
SOURCE_URL = "https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset"
MODEL_ID = "mistralai/Timestral-5M"
MODEL_REVISION = "bdd20cfc15a3fea0e4cb5ccef37f8d3ca7aa335f"
ARCHIVE_SHA256 = "b70182d0d0508e9abbb79306ce5c0cec34869000f8220175ac83d11dbe845401"
HORIZON = 7
FOLDS = 8
CONTEXT = 365
UNDER_COST = 4.0
OVER_COST = 1.0
TAU = UNDER_COST / (UNDER_COST + OVER_COST)


def decision_cost(actual, capacity):
    return UNDER_COST * np.maximum(actual - capacity, 0) + OVER_COST * np.maximum(
        capacity - actual, 0
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Download the small UCI archive")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "ideas" / "evidence")
    args = parser.parse_args()
    archive = ROOT / "data" / "uci-bike-sharing.zip"
    if not archive.exists():
        if not args.download:
            raise SystemExit("Dataset is not cached; rerun with --download")
        response = httpx.get(ARCHIVE_URL, follow_redirects=True, timeout=30)
        response.raise_for_status()
        archive.parent.mkdir(exist_ok=True)
        archive.write_bytes(response.content)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise SystemExit("UCI archive checksum changed; inspect it before rerunning this pilot")
    with zipfile.ZipFile(archive) as zipped:
        with zipped.open("day.csv") as source:
            frame = pd.read_csv(source, parse_dates=["dteday"])
    frame = frame.sort_values("dteday").reset_index(drop=True)
    assert len(frame) == 731
    assert frame.dteday.is_unique
    assert frame.dteday.diff().iloc[1:].eq(pd.Timedelta(days=1)).all()
    values = frame.cnt.to_numpy(dtype=np.float32)
    assert np.isfinite(values).all() and (values >= 0).all()

    torch.set_num_threads(4)
    model = TimestralForecaster.from_pretrained(
        MODEL_ID, revision=MODEL_REVISION, device="cpu", local_files_only=True
    )
    model_config = try_to_load_from_cache(MODEL_ID, "config.json", revision=MODEL_REVISION)
    model_revision = Path(model_config).parent.name if isinstance(model_config, str) else None
    rows = []
    fold_reports = []
    inference_seconds = []
    started = time.perf_counter()
    for fold, cutoff in enumerate(range(len(frame) - FOLDS * HORIZON, len(frame), HORIZON)):
        history = values[max(0, cutoff - CONTEXT) : cutoff].copy()
        actual = values[cutoff : cutoff + HORIZON].copy()
        assert len(history) == CONTEXT and len(actual) == HORIZON
        assert frame.dteday.iloc[cutoff - 1] < frame.dteday.iloc[cutoff]
        before = time.perf_counter()
        forecast = model.forecast(history, prediction_length=HORIZON)
        inference_seconds.append(time.perf_counter() - before)
        median = np.asarray(forecast.median).reshape(-1)
        upper = np.asarray(forecast.quantile(TAU)).reshape(-1)
        low_band = np.asarray(forecast.quantile(0.1)).reshape(-1)
        high_band = np.asarray(forecast.quantile(0.9)).reshape(-1)
        naive = history[-7:]
        # Only past, already-resolved seven-day forecast errors calibrate this baseline.
        residuals = history[7:] - history[:-7]
        residuals = residuals[-56:]
        naive_upper = naive + np.quantile(residuals, TAU)
        methods = {
            "weekly_naive": naive,
            "weekly_naive_calibrated_p80": naive_upper,
            "timestral_p50": median,
            "timestral_p80": upper,
        }
        report = {
            "fold": fold,
            "context_start": frame.dteday.iloc[cutoff - CONTEXT].date().isoformat(),
            "context_end": frame.dteday.iloc[cutoff - 1].date().isoformat(),
            "forecast_start": frame.dteday.iloc[cutoff].date().isoformat(),
            "forecast_end": frame.dteday.iloc[cutoff + HORIZON - 1].date().isoformat(),
            "p10_p90_coverage": float(np.mean((actual >= low_band) & (actual <= high_band))),
            "methods": {},
        }
        for name, predicted in methods.items():
            capacity = np.ceil(np.maximum(predicted, 0))
            assert len(capacity) == HORIZON and np.isfinite(capacity).all()
            costs = decision_cost(actual, capacity)
            report["methods"][name] = {"proxy_cost": float(costs.sum())}
            for step in range(HORIZON):
                rows.append(
                    {
                        "fold": fold,
                        "date": frame.dteday.iloc[cutoff + step].date().isoformat(),
                        "method": name,
                        "actual": float(actual[step]),
                        "capacity": float(capacity[step]),
                        "proxy_cost": float(costs[step]),
                    }
                )
        fold_reports.append(report)
    predictions = pd.DataFrame(rows)
    metrics = {}
    for name, group in predictions.groupby("method"):
        y, q = group.actual.to_numpy(), group.capacity.to_numpy()
        error = y - q
        metrics[name] = {
            "mae": float(np.mean(np.abs(error))),
            "mean_pinball_at_0_8": float(np.mean(np.maximum(TAU * error, (TAU - 1) * error))),
            "total_proxy_cost": float(group.proxy_cost.sum()),
            "under_capacity_units": float(np.maximum(error, 0).sum()),
            "over_capacity_units": float(np.maximum(-error, 0).sum()),
            "fraction_actual_at_or_below_capacity": float(np.mean(y <= q)),
        }
    output = {
        "run_date": datetime.now(UTC).date().isoformat(),
        "executed_at_utc": datetime.now(UTC).isoformat(),
        "dataset": {
            "name": "UCI Bike Sharing daily Capital Bikeshare counts, 2011–2012",
            "source": SOURCE_URL,
            "archive_url": ARCHIVE_URL,
            "license": "CC BY 4.0; Hadi Fanaee-T, UCI Bike Sharing dataset",
            "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "rows": len(frame),
            "target": "cnt (observed rentals, not uncensored demand)",
            "features_used": ["past cnt only"],
        },
        "model": {"id": MODEL_ID, "cached_revision": model_revision, "device": "cpu"},
        "protocol": {
            "folds": FOLDS,
            "horizon_days": HORIZON,
            "context_days": CONTEXT,
            "selection": "last 56 observed days in eight disjoint seven-day horizons",
            "baseline_calibration": "last 56 resolved weekly-naive residuals before each cutoff",
            "under_capacity_cost": UNDER_COST,
            "over_capacity_cost": OVER_COST,
            "target_quantile": TAU,
            "capacity": (
                "independent nonnegative integer daily capacity; no lead times or carryover"
            ),
            "caveat": (
                "Exploratory historical replay, not an untouched final test "
                "or proof of pretraining exclusion"
            ),
        },
        "versions": {
            "python": platform.python_version(),
            **{name: version(name) for name in ("timestral", "torch", "numpy", "pandas")},
        },
        "metrics": metrics,
        "folds": fold_reports,
        "forecast_seconds": inference_seconds,
        "total_evaluation_seconds": time.perf_counter() - started,
        "scope": (
            "Forecast and synthetic capacity-policy pilot; no LLM/agent/cloud services evaluated"
        ),
    }
    destination = args.output_dir
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "pilot_results.json").write_text(json.dumps(output, indent=2) + "\n")
    predictions.to_csv(destination / "pilot_predictions.csv", index=False)
    print(json.dumps({"metrics": metrics, "forecast_seconds": inference_seconds}, indent=2))


if __name__ == "__main__":
    main()
