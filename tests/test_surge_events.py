"""Netzfreie Tests fuer die Ereignis-Kurven der Overhaken-Karte."""

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wasserstand_overwerder import config, surge_events


def _minutely(peak: pd.Timestamp, peak_cm: float = 1100.0) -> pd.Series:
    idx = pd.date_range(
        peak - pd.Timedelta(days=4), peak + pd.Timedelta(days=1), freq="min"
    )
    h = (idx - peak).total_seconds() / 3600
    tide = 150 * np.cos(2 * np.pi * h / 12.42)
    surge = (peak_cm - 650 - 150) * np.exp(-0.5 * (h / 8) ** 2)
    return pd.Series(650 + tide + surge, index=idx)


def test_peak_utc_respects_dst():
    assert surge_events.peak_utc("2013-12-06 06:31") == pd.Timestamp(
        "2013-12-06 05:31", tz="UTC"
    )
    assert surge_events.peak_utc("2023-07-01 12:00") == pd.Timestamp(
        "2023-07-01 10:00", tz="UTC"
    )


def test_event_series_window_and_exact_peak():
    peak = pd.Timestamp("2013-12-06 05:31", tz="UTC")
    s = _minutely(peak)
    out, t_max, v_max = surge_events.event_series(s, peak + pd.Timedelta(minutes=20))
    assert t_max == peak and abs(v_max - 1100.0) < 1e-6
    assert out.max() == v_max and out.idxmax() == peak
    # Fenster um den gemessenen Scheitel, nicht um die Listen-Zeit: die
    # Animation (Scheitel +-12 h) reicht sonst ueber das Kurvenende hinaus.
    after = pd.Timedelta(hours=config.SURGE_EVENT_AFTER_H)
    assert out.index[0] >= peak - pd.Timedelta(hours=config.SURGE_EVENT_BEFORE_H)
    assert peak + after - pd.Timedelta(minutes=10) <= out.index[-1] <= peak + after
    assert out.index.is_monotonic_increasing and out.index.is_unique


def test_build_events_uses_config():
    parts = [_minutely(surge_events.peak_utc(t)) for t in surge_events.event_times()]
    s = pd.concat(parts).sort_index()
    s = s[~s.index.duplicated()]
    out = surge_events.build_events(s)
    assert [e["rank"] for e in out["events"]] == sorted(config.STURMFLUT_TOP10)
    assert [e["stufe"] for e in out["typical"]] == list(config.STURMFLUT_TYPISCH)
    for e in out["events"] + out["typical"]:
        assert e["series"][0][0] < e["peak"] < e["series"][-1][0]
        assert max(v for _, v in e["series"]) == e["peak_cm"]


def _recent_input() -> pd.Series:
    """Sieben Sturmfluten; die letzte ist nach dem Scheitel noch unvollstaendig."""
    peaks = [
        ("2024-12-20 07:00", 940.0),
        ("2025-01-07 08:17", 905.0),
        ("2025-10-05 14:03", 921.0),
        ("2025-10-26 18:16", 930.0),
        ("2026-01-02 01:45", 910.0),
        ("2026-03-01 12:00", 860.0),  # unter der Schwelle
        ("2026-10-26 02:42", 960.0),
        ("2026-12-20 12:00", 990.0),
    ]
    s = pd.concat([_minutely(pd.Timestamp(t, tz="UTC"), cm) for t, cm in peaks])
    return s[s.index <= pd.Timestamp("2026-12-20 18:00", tz="UTC")]


def test_surge_names_are_unique():
    names = list(config.STURMFLUT_NAMEN.values())
    assert len(names) == len(set(names))


def test_build_recent_newest_first_threshold_and_complete():
    out = surge_events.build_recent(_recent_input())
    assert [e["label"] for e in out] == [
        "2026-Manja",
        "2026-01-02",
        "2025-Joshua-2",
        "2025-Detlef",
        "2025-01-07",
    ]
    for e in out:
        assert max(v for _, v in e["series"]) == e["peak_cm"]


def test_recent_peaks_merges_tides_of_one_storm():
    peak = pd.Timestamp("2026-10-26 02:42", tz="UTC")
    s = _minutely(peak, 1100.0)
    highs = surge_events.tidal_highs(s)
    assert (highs >= config.STURMFLUT_STUFEN_OVER_CM["Sturmflut"]).sum() > 1
    assert len(surge_events.recent_peaks(s)) == 1


def test_recent_table_and_marker_replacement():
    table = surge_events.recent_table(surge_events.build_recent(_recent_input()))
    assert "#flut=2026-manja)" in table and "#flut=2026-01-02)" in table
    assert "| Manja |" in table and "| – |" in table
    doc = f"a\n{surge_events.TABLE_START}\nalt\n{surge_events.TABLE_END}\nb\n"
    new = surge_events.replace_table(doc, table)
    assert "alt" not in new and new.startswith("a\n") and new.endswith("\nb\n")
    assert surge_events.replace_table(new, table) == new
