"""Vorhersage-Archiv: Vorhersagen festhalten und spaeter an Messungen pruefen.

Die BSH-API haelt keine alten Laeufe vor. Ohne Archiv laesst sich der Fehler je
Vorlaufzeit nicht bestimmen. Netzfrei; den Upload macht ``hfhub``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import FORECAST_SLOT_H
from .sturmflut import tidal_highs

COLUMNS = ["issued_at", "time", "station", "w_cm_pnp"]
# Vorhergesagter Scheitel: Maximum im Fenster um das gemessene Hochwasser. Eine
# halbe Tide sind 6,2 h, das Nachbar-Hochwasser liegt also sicher ausserhalb.
PEAK_WINDOW = pd.Timedelta(hours=3)
# Obergrenzen der Vorlaufzeit-Klassen in Stunden, die letzte nach oben offen.
LEAD_BINS_H = (6, 12, 24, 48, 72, 96, np.inf)


def forecast_frame(series: dict[str, pd.Series], issued_at: pd.Timestamp):
    """Vorhersageteil (ab ``issued_at``) aller Reihen, alle 10 min, tidy-long."""
    parts = []
    for station, s in series.items():
        s = s.sort_index().resample("10min").first().dropna()
        s = s[s.index >= issued_at]
        parts.append(
            pd.DataFrame(
                {
                    "issued_at": issued_at,
                    "time": s.index,
                    "station": station,
                    "w_cm_pnp": s.round(1).to_numpy(),
                }
            )
        )
    return pd.concat(parts, ignore_index=True)[COLUMNS]


def slot_path(issued_at: pd.Timestamp) -> str:
    """Pfad im Archiv: eine Datei je Zeitfenster von ``FORECAST_SLOT_H`` Stunden."""
    slot = issued_at.tz_convert("UTC").floor(f"{FORECAST_SLOT_H}h")
    return f"year={slot.year}/{slot:%Y-%m-%dT%H}Z.parquet"


def peak_errors(archive: pd.DataFrame, obs: pd.Series, station: str) -> pd.DataFrame:
    """Fehler je gemessenem Tidehochwasser und Vorhersagelauf.

    ``error_cm`` = Vorhersage - Messung der Scheitelhoehe, ``lead_h`` = Abstand
    vom Lauf zum gemessenen Scheitel. Laeufe, die das Fenster um den Scheitel
    nicht ganz abdecken, fehlen.
    """
    highs = tidal_highs(obs)
    rows = []
    runs = archive[archive["station"] == station].groupby("issued_at")
    for issued, run in runs:
        fc = run.set_index("time")["w_cm_pnp"].sort_index()
        for t, cm in highs.items():
            lo, hi = t - PEAK_WINDOW, t + PEAK_WINDOW
            if lo < fc.index[0] or hi > fc.index[-1]:
                continue
            lead = (t - issued).total_seconds() / 3600
            rows.append((issued, t, lead, cm, fc[lo:hi].max() - cm))
    return pd.DataFrame(
        rows, columns=["issued_at", "peak_time", "lead_h", "obs_cm", "error_cm"]
    )


def summarize(errors: pd.DataFrame) -> pd.DataFrame:
    """Anzahl, Bias, MAE und RMSE je Vorlaufzeit-Klasse."""
    lead = pd.cut(errors["lead_h"], [0, *LEAD_BINS_H])
    return (
        errors.groupby(lead, observed=True)["error_cm"]
        .agg(
            n="size",
            bias="mean",
            mae=lambda e: e.abs().mean(),
            rmse=lambda e: np.sqrt((e**2).mean()),
        )
        .round(1)
    )
