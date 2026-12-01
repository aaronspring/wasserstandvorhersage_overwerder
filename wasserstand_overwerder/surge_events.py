"""Pegelkurven der Top-Sturmfluten fuer die Overhaken-Karte (netzfrei).

Ein Klick auf eine Top-10- oder Schwellen-Linie im Web-Chart animiert die Karte
um den Scheitel des Ereignisses. Damit Ueberlaufzeiten, laufendes Maximum und
Versickerung wie im echten Verlauf stimmen, braucht die Karte die Over-Kurve
davor, nicht nur den Scheitelwert. Diese Kurven (cm ueber PNP, wie
``data.json``) schreibt ``export_surge_events.py`` nach
``web/public/surge_events.json``.
"""

from __future__ import annotations

import pandas as pd

from .config import (
    STURMFLUT_TOP10,
    STURMFLUT_TYPISCH,
    SURGE_EVENT_AFTER_H,
    SURGE_EVENT_BEFORE_H,
)

STEP = "10min"
# Gesuchter Scheitel darf so weit vom dokumentierten Zeitpunkt liegen.
PEAK_TOLERANCE = pd.Timedelta(hours=1)


def peak_utc(local: str) -> pd.Timestamp:
    """Scheitelzeit (gesetzliche Zeit Europe/Berlin) als UTC."""
    return pd.Timestamp(local).tz_localize("Europe/Berlin").tz_convert("UTC")


def event_series(
    s: pd.Series,
    peak: pd.Timestamp,
    before_h: float = SURGE_EVENT_BEFORE_H,
    after_h: float = SURGE_EVENT_AFTER_H,
) -> tuple[pd.Series, pd.Timestamp, float]:
    """Ausschnitt um den Scheitel, auf ``STEP`` gemittelt, Scheitel exakt.

    ``s``: minuetliche Over-Reihe (cm ueber PNP, tz-aware UTC). Rueckgabe:
    (Reihe, Scheitelzeit, Scheitelwert); der Scheitel ist das Maximum innerhalb
    ``PEAK_TOLERANCE`` um ``peak`` und bleibt als eigener Stuetzpunkt erhalten,
    damit das Mitteln ihn nicht abflacht. Das Fenster liegt um den gemessenen
    Scheitel (die Karte animiert Scheitel +-12 h).
    """
    near = s[(s.index >= peak - PEAK_TOLERANCE) & (s.index <= peak + PEAK_TOLERANCE)]
    if near.empty:
        raise ValueError(f"Keine Werte um den Scheitel {peak}")
    t_max = near.idxmax()
    v_max = float(near.max())
    win = s[
        (s.index >= t_max - pd.Timedelta(hours=before_h))
        & (s.index <= t_max + pd.Timedelta(hours=after_h))
    ]
    out = win.resample(STEP, origin="start").mean().dropna()
    out = out[
        (out.index < t_max - pd.Timedelta(minutes=5))
        | (out.index > t_max + pd.Timedelta(minutes=5))
    ]
    out.loc[t_max] = v_max
    return out.sort_index(), t_max, v_max


def _event(s: pd.Series, local: str, label: str) -> dict:
    series, t_max, v_max = event_series(s, peak_utc(local))
    return {
        "label": label,
        "peak": t_max.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "peak_cm": round(v_max, 1),
        "series": [
            [t.strftime("%Y-%m-%dT%H:%M:%SZ"), round(float(v), 1)]
            for t, v in series.items()
        ],
    }


def event_times() -> list[str]:
    """Alle Scheitelzeiten (lokal), die ``build_events`` braucht."""
    return [t for t, _ in [*STURMFLUT_TOP10.values(), *STURMFLUT_TYPISCH.values()]]


def build_events(s: pd.Series) -> dict:
    """``surge_events.json``: Top-10 (``events``, je ``rank``) und je Schwelle
    ein typisches Ereignis (``typical``, je ``stufe``)."""
    return {
        "events": [
            {"rank": rank, **_event(s, t, label)}
            for rank, (t, label) in sorted(STURMFLUT_TOP10.items())
        ],
        "typical": [
            {"stufe": stufe, **_event(s, t, label)}
            for stufe, (t, label) in STURMFLUT_TYPISCH.items()
        ],
    }
