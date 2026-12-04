"""French grid data from RTE éCO2mix (ODRE open data, Licence Ouverte v2.0).

Two datasets are combined: the consolidated/definitive history (`cons-def`, lags by months)
and the real-time feed (`tr`, current to roughly the last 15 minutes). The real-time feed
also carries RTE's published day-ahead consumption forecast (`prevision_j1`) for hours that
have not happened yet, so those future rows have a forecast but no observed values.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pandas as pd

from scripts.clients import ROOT

ODRE = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets"
DATASETS = {"def": "eco2mix-national-cons-def", "tr": "eco2mix-national-tr"}
FIELDS = "date_heure,consommation,prevision_j1,taux_co2"
DATA_DIR = ROOT / "data" / "eco2mix"
COLUMNS = {"taux_co2": "co2", "consommation": "load_mw", "prevision_j1": "load_fc_j1_mw"}
SOURCE_URL = "https://odre.opendatasoft.com/explore/dataset/eco2mix-national-tr/"


def download(
    data_dir: Path = DATA_DIR,
    since: str = "2023-01-01",
    timeout: float = 300,
    which: tuple[str, ...] = ("def", "tr"),
) -> list[Path]:
    """Download éCO2mix datasets as CSV. `which=("tr",)` refreshes only the real-time feed."""
    data_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for key in which:
        dataset = DATASETS[key]
        params = {"select": FIELDS, "order_by": "date_heure", "delimiter": ","}
        if key == "def":
            params["where"] = f"date_heure >= '{since}'"
        response = httpx.get(
            f"{ODRE}/{dataset}/exports/csv", params=params, timeout=timeout, follow_redirects=True
        )
        response.raise_for_status()
        if not response.content.lstrip(b"\xef\xbb\xbf").startswith(b"date_heure"):
            raise ValueError(f"Unexpected response for {dataset}")
        target = data_dir / f"{key}.csv"
        partial = target.with_suffix(".part")
        partial.write_bytes(response.content)
        partial.replace(target)
        written.append(target)
    return written


def load_hourly(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Hourly UTC frame with columns co2 (gCO2/kWh), load_mw and load_fc_j1_mw.

    Consolidated rows take precedence over real-time rows for the same timestamp. Short
    gaps (up to 3 hours) inside the observed history are interpolated; nothing is
    extrapolated, so hours after the latest observation stay NaN for co2 and load_mw.
    """
    paths = [data_dir / "def.csv", data_dir / "tr.csv"]
    missing = [str(p) for p in paths if not p.exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing {missing}. Run: uv run python -m scripts.grid data --download"
        )
    raw = pd.concat([pd.read_csv(p, encoding="utf-8-sig") for p in paths], ignore_index=True)
    raw["ts"] = pd.to_datetime(raw["date_heure"], utc=True)
    raw = raw.drop_duplicates("ts", keep="first").set_index("ts").sort_index()
    hourly = raw[list(COLUMNS)].rename(columns=COLUMNS).resample("1h").mean()
    for column in ("co2", "load_mw"):
        hourly[column] = hourly[column].interpolate(limit=3, limit_area="inside")
    return hourly.astype("float32")


def last_observed(frame: pd.DataFrame) -> pd.Timestamp:
    """Start of the latest hour with an observed carbon intensity."""
    return frame["co2"].last_valid_index()


def history_before(frame: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Rows strictly before the decision time: the only data a decision may use."""
    return frame[frame.index < as_of]
