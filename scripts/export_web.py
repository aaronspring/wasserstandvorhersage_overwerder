#!/usr/bin/env python3
"""Erzeugt data.json fuer das React-Frontend (Wasserstandsvorhersage Overwerder).

Holt die BSH-Vorhersagen (Zollenspieker, St. Pauli), interpoliert sie auf
Overwerder, laedt die Messung am Pegel Over (PEGELONLINE) samt Kennwerten
(MHW/MNW) und schreibt alles als data.json in das Frontend.

    python scripts/export_web.py --out web/public
    python scripts/export_web.py --params params.json --out web/public --hours-back 36
"""

import argparse
import contextlib
import json
import os

import pandas as pd

from wasserstand_overwerder import config, fcarchive, model, pegelonline, webexport
from wasserstand_overwerder.bsh import BSHClient


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--params",
        default=None,
        help="params.json aus calibrate.py (Default: ./params.json falls vorhanden)",
    )
    ap.add_argument(
        "--out", default="web/public", help="Zielverzeichnis fuer data.json"
    )
    ap.add_argument(
        "--hours-back", type=int, default=36, help="Stunden Vergangenheit im Chart"
    )
    ap.add_argument(
        "--bias-correct",
        action="store_true",
        help="Fehler der letzten Hoch- und Niedrigwasser am Pegel Over abziehen",
    )
    ap.add_argument(
        "--demo",
        action="store_true",
        help="synthetische Offline-Daten erzeugen (kein Netz; fuer lokalen Dev)",
    )
    ap.add_argument(
        "--demo-surge-cm",
        type=float,
        default=0.0,
        help="--demo: Windstau in cm ~18 h nach jetzt (z. B. 220 fuer Overhaken)",
    )
    ap.add_argument(
        "--archive-out",
        metavar="DIR",
        help="Vorhersage und Parameter dieses Laufs fuers Archiv schreiben",
    )
    args = ap.parse_args()

    params = model.load_params(args.params)
    print(params.describe())

    now = pd.Timestamp.now(tz="UTC")
    if args.demo:
        print("Demo-Modus: synthetische Offline-Daten (kein Netz).")
        up, down, over = webexport.demo_inputs(
            now, params.frac, surge_cm=args.demo_surge_cm
        )
        astro_up, astro_down, _ = webexport.demo_inputs(now, params.frac)
        past = {"over": over, "zollenspieker": up, "st_pauli": down}
        obs = {k: s[s.index <= now] for k, s in past.items()}
        refs: dict[str, float] = {"MThw": 746.0, "MTnw": 429.0}
        gauge_zero: float | None = -5.0
    else:
        print("Lade BSH-Vorhersagen ...")
        client = BSHClient()
        up = client.forecast("zollenspieker")
        down = client.forecast("st_pauli")
        print(f"  Zollenspieker: {len(up)} Werte bis {up.index[-1]}")
        print(f"  St. Pauli:     {len(down)} Werte bis {down.index[-1]}")

        astro_up = astro_down = None
        try:  # optional: ohne astronomische Tide fehlt nur die Zusatzlinie
            astro_up = client.forecast("zollenspieker", astronomical=True)
            astro_down = client.forecast("st_pauli", astronomical=True)
        except Exception as e:
            print(f"::warning::Astronomische Tide nicht verfuegbar: {e!r}")

        obs = pegelonline.available_observations(
            ["over", "zollenspieker", "st_pauli"], start="P3D"
        )
        over = obs.get("over")

        refs = {}
        with contextlib.suppress(Exception):  # Kennwerte optional
            refs = pegelonline.characteristic_values("over")

        gauge_zero = None
        with contextlib.suppress(Exception):
            gauge_zero = pegelonline.gauge_zero_m_nhn("over")  # i. d. R. -5.00

    target = model.interpolate(up, down, params)
    astro = None
    if astro_up is not None and astro_down is not None:
        astro = model.interpolate(astro_up, astro_down, params)
    if args.bias_correct:
        corrected, info = model.correct_bias(target, params, obs)
        if astro is not None:
            # Gleiche Korrektur je Zeitpunkt, sonst verfaelscht sie den Abstand.
            astro = astro + (corrected - target)
        target = corrected
        print(info)
    payload = webexport.build_payload(
        target=target,
        over=over,
        up=up,
        down=down,
        astro=astro,
        reference_lines=refs,
        gelaende_cm=config.WASSER_AUF_GELAENDE_OVER_CM,
        gauge_zero_m_nhn=gauge_zero,
        now=now,
        hours_back=args.hours_back,
    )

    os.makedirs(args.out, exist_ok=True)
    out_path = os.path.join(args.out, "data.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    n = {k: len(v) for k, v in payload["series"].items()}
    print(f"Geschrieben: {out_path}  (Serienlaengen: {n})")

    if args.archive_out:
        # Nach data.json und abgesichert: das Archiv darf Alarm und Deploy nie stoppen.
        try:
            fcarchive.write_run(
                args.archive_out,
                fcarchive.forecast_frame(
                    {"overwerder": target, "zollenspieker": up, "st_pauli": down}, now
                ),
                fcarchive.run_frame(
                    now, params, target, up, down, os.environ.get("GITHUB_SHA")
                ),
            )
        except Exception as e:
            print(f"::warning::Vorhersage nicht archiviert: {e!r}")


if __name__ == "__main__":
    main()
