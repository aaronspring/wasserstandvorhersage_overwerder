#!/usr/bin/env python3
"""Erzeugt data.json fuer das React-Frontend (Wasserstandsvorhersage Overwerder).

Holt die BSH-Vorhersagen (Zollenspieker, St. Pauli), interpoliert sie auf
Overwerder, laedt die Messung am Pegel Over (PEGELONLINE) samt Kennwerten
(MHW/MNW) und schreibt alles als data.json in das Frontend.

    python export_web.py --out web/public
    python export_web.py --params params.json --out web/public --hours-back 36
"""

import argparse
import contextlib
import json
import math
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
        help="mittleres Residuum einer Tideperiode (12,42 h) am Pegel Over abziehen",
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
        "--forecast-out",
        metavar="PARQUET",
        help="Vorhersagen dieses Laufs zusaetzlich fuers Archiv schreiben",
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
        refs: dict[str, float] = {"MThw": 746.0, "MTnw": 429.0}
        gauge_zero: float | None = -5.0
    else:
        print("Lade BSH-Vorhersagen ...")
        client = BSHClient()
        up = client.forecast("zollenspieker")
        down = client.forecast("st_pauli")
        print(f"  Zollenspieker: {len(up)} Werte bis {up.index[-1]}")
        print(f"  St. Pauli:     {len(down)} Werte bis {down.index[-1]}")

        over = None
        with contextlib.suppress(Exception):  # Beobachtung ist optional
            over = pegelonline.observations("over", start="P3D")
        if over is None:
            print("Hinweis: Pegel Over (Messung) nicht verfuegbar.")

        refs = {}
        with contextlib.suppress(Exception):  # Kennwerte optional
            refs = pegelonline.characteristic_values("over")

        gauge_zero = None
        with contextlib.suppress(Exception):
            gauge_zero = pegelonline.gauge_zero_m_nhn("over")  # i. d. R. -5.00

    target = model.interpolate(up, down, params)
    if args.bias_correct and over is not None and len(over):
        bias = model.recent_bias_cm(target, over)
        if math.isnan(bias):
            print(
                "Bias-Korrektur uebersprungen: Modell und Messung ueberlappen "
                f"nicht ueber eine volle Tideperiode ({config.BIAS_WINDOW_H:g} h)"
            )
        else:
            print(
                f"Bias-Korrektur: {bias:+.1f} cm "
                f"(Modell - Beobachtung, letzte {config.BIAS_WINDOW_H:g} h)"
            )
            target = target - bias
    if args.forecast_out:
        curves = {"overwerder": target, "zollenspieker": up, "st_pauli": down}
        if not args.demo:
            try:  # nur fuers Archiv, darf den Export nicht verhindern
                curves["dove_elbe"] = client.forecast("dove_elbe")
            except Exception as e:
                print(f"Hinweis: Dove-Elbe fehlt im Archiv ({e})")
        frame = fcarchive.forecast_frame(curves, now)
        os.makedirs(os.path.dirname(args.forecast_out) or ".", exist_ok=True)
        frame.to_parquet(args.forecast_out, index=False)
    payload = webexport.build_payload(
        target=target,
        over=over,
        up=up,
        down=down,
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


if __name__ == "__main__":
    main()
