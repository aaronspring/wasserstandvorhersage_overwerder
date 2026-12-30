#!/usr/bin/env python3
"""Prueft archivierte Vorhersagen gegen die Pegel: Scheitelfehler je Vorlaufzeit.

Messungen kommen aus PEGELONLINE (hoechstens die letzten 31 Tage). Overwerder
wird am Pegel Over geprueft, die BSH-Kurven an ihrem eigenen Pegel; so
trennt sich der BSH-Fehler vom Fehler der Interpolation.

    uv run --extra hf python verify_forecast.py
    uv run python verify_forecast.py --archive out/fcarchive   # lokale Kopie
"""

import argparse

import pandas as pd

from wasserstand_overwerder import fcarchive, pegelonline
from wasserstand_overwerder.config import FORECAST_HF_REPO

GAUGES = {
    "overwerder": "over",
    "zollenspieker": "zollenspieker",
    "st_pauli": "st_pauli",
    "dove_elbe": "dove_elbe",
}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--archive",
        default=f"hf://datasets/{FORECAST_HF_REPO}",
        help="Archiv: hf://-Pfad oder lokales Verzeichnis",
    )
    args = ap.parse_args()

    # Laeufe bis 6 Tage vor dem Messzeitraum koennen noch Scheitel darin treffen.
    since = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=37)
    archive = pd.read_parquet(args.archive, filters=[("issued_at", ">=", since)])
    print(f"{archive['issued_at'].nunique()} Vorhersagelaeufe")
    for station, gauge in GAUGES.items():
        obs = pegelonline.observations(gauge, start="P31D")
        errors = fcarchive.peak_errors(archive, obs, station)
        print(f"\n{station}: Scheitel Vorhersage - Messung (cm) je Vorlaufzeit (h)")
        print(fcarchive.summarize(errors).to_string() if len(errors) else "  -")


if __name__ == "__main__":
    main()
