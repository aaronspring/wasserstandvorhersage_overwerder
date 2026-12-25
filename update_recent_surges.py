"""Letzte drei Sturmfluten -> docs/LETZTE_STURMFLUTEN.md + surge_events.json.

Nach einer Sturmflut von Hand starten (fruehestens 12 h nach dem Scheitel) und
beide Dateien committen. Laedt die minuetliche Over-Reihe aus dem
PEGELONLINE-Langzeitarchiv, ohne Hugging Face. Sturmnamen stehen in
``config.STURMFLUT_NAMEN``.

    uv run python update_recent_surges.py
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from wasserstand_overwerder import history, surge_events
from wasserstand_overwerder.config import LETZTE_STURMFLUTEN_DOC, PLAUSIBLE_CM_PNP

N_EVENTS = 3


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--events", default="web/public/surge_events.json")
    ap.add_argument("--doc", default=LETZTE_STURMFLUTEN_DOC)
    ap.add_argument("--months", type=int, default=24, help="Suchzeitraum")
    args = ap.parse_args()

    end = pd.Timestamp.now("Europe/Berlin").normalize() + pd.Timedelta(days=1)
    start = end - pd.DateOffset(months=args.months)
    print(f"Lade Over {start:%Y-%m-%d} bis heute ...")
    s = history.fetch_history("over", start, end)
    recent = surge_events.build_recent(s[s.between(*PLAUSIBLE_CM_PNP)], N_EVENTS)
    if len(recent) < N_EVENTS:
        raise SystemExit(f"Nur {len(recent)} Sturmfluten gefunden, --months erhoehen")

    events = Path(args.events)
    payload = json.loads(events.read_text(encoding="utf-8"))
    payload["recent"] = recent
    events.write_text(
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False), encoding="utf-8"
    )
    table = surge_events.recent_table(recent)
    doc = Path(args.doc)
    doc.write_text(
        surge_events.replace_table(doc.read_text(encoding="utf-8"), table),
        encoding="utf-8",
    )
    print(table)
    print(f"-> {doc}, {events}")


if __name__ == "__main__":
    main()
