#!/usr/bin/env python3
"""Gelaende-Assets fuer die Vereins-Karten der Web-App erzeugen.

Laedt (einmalig, gecacht) die DGM1-Kacheln und LoD2-Gebaeude des LGV Hamburg
sowie das Flussbett aus dem DGM-W 2022 der WSV,
berechnet je Rasterzelle Ueberlaufhoehe und Fliessweg vom Strom und schreibt
je Verein (``config.VEREINE``) das statische Asset ``web/public/<key>.json``
plus das Luftbild ``web/public/<key>_dop.jpg``. Die Web-App rechnet daraus
die Wassertiefe fuer jeden Zeitpunkt selbst; noetig ist ein neuer Lauf nur, wenn
sich Ausschnitt oder Parameter in ``config.py`` aendern.

    uv sync --extra gelaende
    uv run python scripts/inundation.py
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from wasserstand_overwerder import buildings, config, inundation, inundation_web


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="web/public", help="Zielverzeichnis")
    ap.add_argument("--tiles", default="out/dgm1", help="Cache DGM1-Kacheln")
    ap.add_argument("--lod2", default="out/lod2", help="Cache LoD2-Kacheln")
    ap.add_argument("--dgmw", default="out/dgmw", help="Cache DGM-W-Ausschnitt")
    ap.add_argument(
        "--no-riverbed", action="store_true", help="ohne DGM-W (Strom = DGM1-Luecke)"
    )
    ap.add_argument("--no-photo", action="store_true", help="kein Luftbild laden (WMS)")
    args = ap.parse_args()
    out = Path(args.out)

    print("DGM1-Kacheln ...")
    terrain = inundation.load_terrain(
        inundation.fetch_tiles(config.INUNDATION_BBOX, args.tiles),
        config.INUNDATION_BBOX,
    )
    river = inundation.river_mask(terrain.z)
    if not args.no_riverbed:
        print("DGM-W Flussbett ...")
        bed = inundation.load_riverbed(terrain, args.dgmw)
        terrain.z = inundation.fill_riverbed(terrain.z, river, bed)
        source = inundation.channel_mask(terrain.z, river, config.ELBE_RINNE_MAX_M_NHN)
        print(f"  {np.isfinite(terrain.z[river]).mean():.0%} des Stroms mit Sohle")
    else:
        source = river
    spill = inundation.spill_elevation(terrain.z, source)

    print("LoD2-Gebaeude ...")
    tiles = {
        t
        for v in config.VEREINE.values()
        for t in buildings.fetch_lod2(v["view"], args.lod2)
    }
    all_bldg = pd.concat(
        [
            buildings.parse_lod2(sorted(tiles)),
            buildings.manual_buildings(config.OVERHAKEN_MANUELLE_GEBAEUDE, terrain),
        ],
        ignore_index=True,
    )
    osm = buildings.osm_numbers()
    done: list[pd.DataFrame] = []  # je Verein, fuer die Uebersicht "all"

    for key, verein in config.VEREINE.items():
        print(f"{key} ...")
        if verein["area"] is None:
            bldg = pd.concat(done, ignore_index=True).drop(columns="nr")
            bldg = buildings.number_buildings(bldg)
        else:
            bldg = buildings.add_spill(
                buildings.select(all_bldg, verein["area"]), terrain, spill
            )
            bldg = buildings.number_buildings(
                bldg[bldg["spill_m"] < config.VORLAND_MAX_SPILL_M]
            )
        if key == "overhaken":
            bldg = buildings.label_parzellen(bldg, config.OVERHAKEN_PARZELLEN)
            missing = set(config.OVERHAKEN_PARZELLEN) - set(bldg["alkis_id"])
            if missing:
                print(f"  Hinweis: Parzellen-Gebaeude fehlen in LoD2: {missing}")
        elif verein["area"]:
            bldg["parzelle"] = bldg["alkis_id"].map(osm).fillna("")
        print(f"  {len(bldg)} Gebaeude, {(bldg['parzelle'] != '').sum()} mit Nummer")

        done.append(bldg)
        area_bbox = None
        if verein["area"]:
            xs, ys = zip(*verein["area"], strict=True)
            area_bbox = (min(xs), min(ys), max(xs), max(ys))
        step = verein.get("step", 2)
        asset = inundation_web.build_asset(
            terrain,
            river,
            spill,
            verein["view"],
            step=step,
            gauge_zero_m_nhn=config.OVER_PNP_NHN_M,
            drain_m_per_h=config.INUNDATION_DRAIN_M_PER_H,
            flow_m_s=config.INUNDATION_FLOW_M_S,
            soil=inundation_web.soil_params(),
            area_bbox=area_bbox,
            bldg=bldg,
            labels=verein["labels"],
        )
        if not args.no_photo:
            photo = out / f"{key}_dop.jpg"
            try:
                inundation_web.fetch_dop(
                    photo, verein["view"], config.DOP_YEAR, m_per_px=step / 4
                )
                asset["photo"] = {
                    "file": photo.name,
                    "credit": f"Luftbild DOP {config.DOP_YEAR} (c) LGV, dl-de/by-2.0",
                }
                print(f"-> {photo}")
            except Exception as e:  # Luftbild ist optional
                print(f"Hinweis: Luftbild nicht geladen ({e})")
        p = inundation_web.write_asset(out / f"{key}.json", asset)
        print(f"-> {p} ({p.stat().st_size / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
