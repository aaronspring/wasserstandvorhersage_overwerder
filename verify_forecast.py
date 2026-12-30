#!/usr/bin/env python3
"""Prueft archivierte Vorhersagen gegen die Pegel: Bias, MAE, RMSE je Vorlaufzeit.

Overwerder wird am Pegel Over geprueft, die BSH-Kurven an ihrem eigenen
Pegel; so trennt sich der BSH-Fehler vom Fehler der Interpolation. Aeltere
Messungen kommen aus den Hugging-Face-Archiven, die letzten 31 Tage aus PEGELONLINE.

    uv run --extra hf python verify_forecast.py             # ganzes Archiv
    uv run --extra hf python verify_forecast.py --monthly   # Verlauf je Monat
"""

import argparse
from pathlib import Path

import pandas as pd

from wasserstand_overwerder import fcarchive, hfhub, pegelonline
from wasserstand_overwerder.config import FORECAST_HF_REPO, PEGELONLINE_HF_REPO

GAUGES = {
    "overwerder": "over",
    "zollenspieker": "zollenspieker",
    "st_pauli": "st_pauli",
    "dove_elbe": "dove_elbe",
}


def load_observations(gauge: str, archived: pd.DataFrame) -> pd.Series:
    """Archivierte Messung, ergaenzt um die letzten 31 Tage aus PEGELONLINE."""
    old = archived[archived["station"] == gauge].set_index("time")["w_cm_pnp"]
    parts = [p for p in (old, pegelonline.observations(gauge, start="P31D")) if len(p)]
    obs = pd.concat(parts).sort_index()
    return obs[~obs.index.duplicated(keep="last")].astype(float)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archive", help="lokale Kopie des Vorhersage-Archivs")
    ap.add_argument(
        "--monthly", action="store_true", help="zusaetzlich nach Monat aufteilen"
    )
    args = ap.parse_args()

    root = Path(args.archive or hfhub.download_dataset(FORECAST_HF_REPO, ["*.parquet"]))
    forecasts = pd.read_parquet(root / "forecasts")
    years = range(forecasts["time"].min().year, forecasts["time"].max().year + 1)
    gauges = hfhub.download_dataset(
        PEGELONLINE_HF_REPO, [f"year={y}/*.parquet" for y in years]
    )
    columns = ["time", "station", "w_cm_pnp"]
    # Fehlende Ordner (erster Lauf, Jahreswechsel) ergeben nur keine Archiv-Messung.
    folders = [root / "observations", *(gauges / f"year={y}" for y in years)]
    frames = [pd.read_parquet(f, columns=columns) for f in folders if f.is_dir()]
    archived = pd.concat([pd.DataFrame(columns=columns), *frames])

    print(f"{forecasts['issued_at'].nunique()} Vorhersagelaeufe")
    print("Vorhersage - Messung in cm je Vorlaufzeit (h)")
    for station, gauge in GAUGES.items():
        obs = load_observations(gauge, archived)
        for title, errors in (
            ("Hochwasser-Scheitel", fcarchive.peak_errors(forecasts, obs, station)),
            ("ganze Kurve", fcarchive.curve_errors(forecasts, obs, station)),
        ):
            print(f"\n{station}: {title}")
            if len(errors):
                print(fcarchive.summarize(errors, args.monthly).to_string())
            else:
                print("  -")


if __name__ == "__main__":
    main()
