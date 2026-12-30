#!/usr/bin/env python3
"""Laedt die Vorhersage dieses Laufs ins Archiv auf Hugging Face.

Die Datei schreibt ``export_web.py --forecast-out``. Je 6-h-Fenster wird nur der
erste Lauf abgelegt; spaetere Aufrufe im selben Fenster tun nichts.

    uv run python export_web.py --bias-correct --forecast-out out/forecast.parquet
    HF_TOKEN=... uv run --extra hf python archive_forecast.py out/forecast.parquet
"""

import argparse

import pandas as pd

from wasserstand_overwerder import fcarchive, hfhub
from wasserstand_overwerder.config import FORECAST_HF_REPO


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", help="Parquet aus export_web.py --forecast-out")
    ap.add_argument("--hf-repo", default=FORECAST_HF_REPO, metavar="ORG/NAME")
    args = ap.parse_args()

    issued = pd.read_parquet(args.file)["issued_at"].iloc[0]
    path = fcarchive.slot_path(issued)
    if hfhub.upload_forecast(args.file, path, repo_id=args.hf_repo):
        print(f"Archiviert: {args.hf_repo}/{path}")
    else:
        print(f"Schon vorhanden: {path}")


if __name__ == "__main__":
    main()
