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
    STURMFLUT_NAMEN,
    STURMFLUT_STUFEN_OVER_CM,
    STURMFLUT_TOP10,
    STURMFLUT_TYPISCH,
    SURGE_EVENT_AFTER_H,
    SURGE_EVENT_BEFORE_H,
    WEB_APP_URL,
)
from .sturmflut import classify_level, tidal_highs

STEP = "10min"
# Gesuchter Scheitel darf so weit vom dokumentierten Zeitpunkt liegen.
PEAK_TOLERANCE = pd.Timedelta(hours=1)
# Scheitel mit kleinerem Abstand gehoeren zum selben Sturm (wie Top-10).
EVENT_GAP = pd.Timedelta(hours=36)
TABLE_START = "<!-- letzte-sturmfluten:start -->"
TABLE_END = "<!-- letzte-sturmfluten:end -->"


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


def recent_peaks(s: pd.Series, n: int = 5) -> pd.Series:
    """Scheitel der ``n`` juengsten Sturmfluten, juengste zuerst.

    Thw ab der Schwelle "Sturmflut", je Ereignis (Abstand < ``EVENT_GAP``) nur
    das hoechste. Ereignisse, deren Kurve nach dem Scheitel noch nicht
    vollstaendig gemessen ist, fehlen: ihr Replay braeche sonst ab.
    """
    highs = tidal_highs(s)
    highs = highs[highs >= STURMFLUT_STUFEN_OVER_CM["Sturmflut"]]
    group = (highs.index.to_series().diff() >= EVENT_GAP).cumsum()
    peaks = highs.loc[highs.groupby(group).idxmax()]
    done = peaks.index + pd.Timedelta(hours=SURGE_EVENT_AFTER_H) <= s.index.max()
    return peaks[done].iloc[::-1].head(n)


def build_recent(s: pd.Series, n: int = 5) -> list[dict]:
    """Abschnitt ``recent`` in ``surge_events.json``."""
    out = []
    for t in recent_peaks(s, n).index:
        local = t.tz_convert("Europe/Berlin")
        day = f"{local:%Y-%m-%d}"
        out.append(_event(s, f"{local:%Y-%m-%d %H:%M}", STURMFLUT_NAMEN.get(day, day)))
    return out


def recent_table(recent: list[dict]) -> str:
    """Markdown-Tabelle fuer ``docs/LETZTE_STURMFLUTEN.md``."""
    rows = [
        "| Scheitel (Europe/Berlin) | cm ü. PNP | m NHN | Stufe | Sturm | Animation |",
        "|---|---|---|---|---|---|",
    ]
    for e in recent:
        local = pd.Timestamp(e["peak"]).tz_convert("Europe/Berlin")
        cm = e["peak_cm"]
        name = e["label"][5:] if e["label"] in STURMFLUT_NAMEN.values() else "–"
        nhn = f"{cm / 100 - 5:+.2f}".replace(".", ",")
        stufe = classify_level(cm, STURMFLUT_STUFEN_OVER_CM)
        rows.append(
            f"| {local:%Y-%m-%d %H:%M} | {cm:.0f} | {nhn} | {stufe} | {name} "
            f"| [▶ Karte]({WEB_APP_URL}#flut={e['label'].lower()}) |"
        )
    return "\n".join(rows)


def replace_table(doc: str, table: str) -> str:
    """Ersetzt den Text zwischen den Tabellen-Markern im Dokument."""
    head, rest = doc.split(TABLE_START)
    _, tail = rest.split(TABLE_END)
    return f"{head}{TABLE_START}\n{table}\n{TABLE_END}{tail}"
