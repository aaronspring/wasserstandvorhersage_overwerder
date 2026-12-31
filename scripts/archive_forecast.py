#!/usr/bin/env python3
"""Laedt die Vorhersage dieses Laufs ins Archiv auf Hugging Face.

Den Ordner schreibt ``export_web.py --archive-out``. Dazu kommt die Messung am
Pegel St. Pauli, der als einziger kein Langzeitarchiv hat.

    uv run python scripts/export_web.py --bias-correct --archive-out out/fcarchive
    HF_TOKEN=... uv run --extra hf python scripts/archive_forecast.py out/fcarchive
"""

import argparse
import sys
from pathlib import Path

from wasserstand_overwerder import fcarchive, hfhub, pegelonline
from wasserstand_overwerder.config import FORECAST_HF_REPO, FORECAST_OBS_DAYS


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", help="Ordner aus export_web.py --archive-out")
    ap.add_argument("--hf-repo", default=FORECAST_HF_REPO, metavar="ORG/NAME")
    args = ap.parse_args()

    runs = sorted(p.stem for p in Path(args.folder).glob("runs/year=*/*.parquet"))
    if not runs:
        sys.exit(f"Kein Lauf in {args.folder}")
    try:  # ohne Messung trotzdem archivieren, der naechste Lauf holt sie nach
        obs = pegelonline.observations("st_pauli", start=f"P{FORECAST_OBS_DAYS}D")
        days = fcarchive.write_observation_days(args.folder, obs, "st_pauli")
        print(f"Messung St. Pauli: {days} Tage")
    except Exception as e:
        print(f"::warning::Messung St. Pauli nicht archiviert: {e!r}")
    hfhub.upload_forecast_archive(
        args.folder, f"Vorhersage {runs[-1]}", repo_id=args.hf_repo
    )
    print(f"Archiviert: {args.hf_repo} ({', '.join(runs)})")


if __name__ == "__main__":
    main()
