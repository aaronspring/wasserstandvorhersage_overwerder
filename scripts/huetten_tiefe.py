#!/usr/bin/env python3
"""Wassertiefe je Huette der Kolonie Overhaken bei gegebenem Pegelstand.

Liest nur das eingecheckte Asset ``web/public/overhaken.json`` (LoD2-Gebaeude,
Bodenhoehe ``base_m``, Ueberlaufhoehe ``spill_m``), braucht also kein Netz.
Wasserstaende in cm ueber PNP am Pegel Over.

    uv run python scripts/huetten_tiefe.py               # Gelaende-Marke + BSH-Stufen
    uv run python scripts/huetten_tiefe.py 888 930 --csv out/huetten.csv
    uv run python scripts/huetten_tiefe.py 930 --fussboden fussboden.csv

``--fussboden``: CSV mit ``parzelle,fussboden_cm`` = Hoehe des Fussbodens ueber
dem Boden an der Huette (selbst gemessen). Dann steht je Huette zusaetzlich, wie
hoch Wasser ueber dem Fussboden steht (negativ = noch Luft).

Statisches Badewannen-Modell am Scheitel: ohne Fliesszeit, Versickerung und
Wellen; Gelaende +/- 15 cm (docs/INUNDATION.md).
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from wasserstand_overwerder import config

ASSET = Path(__file__).parents[1] / "web/public/overhaken.json"


def load_huts(path: str | Path = ASSET) -> tuple[pd.DataFrame, float]:
    """Gebaeude (Index ``parzelle``) und Pegelnullpunkt (m NHN) aus dem Asset."""
    asset = json.loads(Path(path).read_text())
    df = pd.DataFrame(asset["buildings"]).set_index("parzelle")
    return df[["alkis_id", "base_m", "spill_m"]], asset["gauge_zero_m_nhn"]


def depth_cm(huts: pd.DataFrame, level_cm: float, gauge_zero_m: float) -> pd.Series:
    """Wassertiefe (cm) ueber dem Boden der Huette; 0, solange das Wasser die
    Ueberlaufhoehe nicht erreicht."""
    level_m = level_cm / 100 + gauge_zero_m
    depth = ((level_m - huts["base_m"]) * 100).clip(lower=0)
    return depth.where(level_m >= huts["spill_m"], 0.0).round()


def load_floors(path: str | Path, huts: pd.DataFrame) -> pd.Series:
    """Gemessene Fussbodenhoehen (cm ueber Boden) je Parzelle."""
    s = pd.read_csv(path, dtype={"parzelle": str}).set_index("parzelle")
    if unknown := sorted(set(s.index) - set(huts.index)):
        raise SystemExit(f"Unbekannte Parzellen in {path}: {', '.join(unknown)}")
    return s["fussboden_cm"].astype(float)


def build_table(huts, gauge_zero_m, levels, floors=None) -> pd.DataFrame:
    """Je Huette: Pegelstand, ab dem Wasser sie erreicht, und Tiefe je Stand."""
    out = pd.DataFrame(index=huts.index)
    # Nass erst, wenn Wasser ankommt UND ueber dem Boden der Huette steht.
    onset = np.fmax(huts["base_m"], huts["spill_m"])
    out["nass_ab_cm"] = np.ceil(((onset - gauge_zero_m) * 100).round(6)).astype(int)
    for lv in levels:
        depth = depth_cm(huts, lv, gauge_zero_m)
        out[f"tiefe_{lv:g}"] = depth.astype(int)
        if floors is not None:
            inside = (lv / 100 + gauge_zero_m - huts["base_m"]) * 100 - floors
            # Hinter der Schwelle steht am Haus nichts: hoechstens Bodenhoehe.
            dry = lv / 100 + gauge_zero_m < huts["spill_m"]
            inside = inside.mask(dry, inside.clip(upper=-floors))
            out[f"fussboden_{lv:g}"] = inside.reindex(huts.index).round()
    return out.sort_values("nass_ab_cm")


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("pegel", nargs="*", type=float, help="cm ueber PNP, Pegel Over")
    ap.add_argument("--asset", default=ASSET)
    ap.add_argument("--fussboden", help="CSV: parzelle,fussboden_cm")
    ap.add_argument("--csv", help="Tabelle zusaetzlich als CSV schreiben")
    args = ap.parse_args()

    levels = args.pegel or [
        config.WASSER_AUF_GELAENDE_OVER_CM,
        *config.STURMFLUT_STUFEN_OVER_CM.values(),
    ]
    huts, zero = load_huts(args.asset)
    floors = load_floors(args.fussboden, huts) if args.fussboden else None
    table = build_table(huts, zero, levels, floors)
    print(table.to_string())
    print()
    for lv in levels:
        d = table[f"tiefe_{lv:g}"]
        wet = d[d > 0]
        med = f", Median {wet.median():.0f} cm, max. {wet.max()} cm" if len(wet) else ""
        print(
            f"{lv:g} cm ({lv / 100 + zero:.2f} m NHN): "
            f"{len(wet)} von {len(d)} Gebaeuden im Wasser{med}"
        )
    if args.csv:
        Path(args.csv).parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(args.csv)
        print(f"-> {args.csv}")


if __name__ == "__main__":
    main()
