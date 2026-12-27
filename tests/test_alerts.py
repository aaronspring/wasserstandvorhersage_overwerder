"""Synthetik-Tests fuer die Alarm-Logik (netzfrei).

Baut eine minuetliche M2-Tide mit einer injizierten Ueberflutung, prueft die
Event-Erkennung ueber der Gelaende-Marke und den Issue-Abgleich (plan): neues
Issue, Stufen-Aenderung, Entwarnung, vorbei. Kein Netz, kein GitHub noetig.
"""

import os
import sys
from dataclasses import replace

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wasserstand_overwerder import alerts

M2_MIN = 12.42 * 60.0

# Schwellen wie in config (Over, cm ueber PNP).
THRESHOLDS = {
    "Wasser auf Gelände": 834.0,
    "Sturmflut": 888.0,
    "schwere Sturmflut": 979.0,
    "sehr schwere Sturmflut": 1069.0,
}


def _tide(now: pd.Timestamp, *, peak_cm: float, peak_offset_h: float) -> pd.Series:
    """M2-Tide um `now`, mit einem auf `peak_cm` angehobenen Scheitel `peak_offset_h`
    Stunden nach `now`."""
    t0 = now - pd.Timedelta(hours=12)
    idx = pd.date_range(t0, now + pd.Timedelta(days=3), freq="10min", tz="UTC")
    minutes = (idx - t0).total_seconds().to_numpy() / 60.0
    phase = 2.0 * np.pi * minutes / M2_MIN
    base = 500.0 + 180.0 * (np.cos(phase) + 0.2 * np.cos(2 * phase - 1.0))
    s = pd.Series(base, index=idx)
    # Sturmflut-Bump als Gauss um den gewuenschten Scheitelzeitpunkt.
    center = now + pd.Timedelta(hours=peak_offset_h)
    dt_h = (idx - center).total_seconds().to_numpy() / 3600.0
    s = s + (peak_cm - 680.0) * np.exp(-((dt_h / 3.0) ** 2))
    return s


def test_detect_no_event_below_gelaende():
    now = pd.Timestamp("2026-01-10 00:00", tz="UTC")
    s = _tide(now, peak_cm=700.0, peak_offset_h=14)  # unter 834
    assert alerts.detect_events(s, now, THRESHOLDS) == []


def test_detect_single_gelaende_event():
    now = pd.Timestamp("2026-01-10 00:00", tz="UTC")
    s = _tide(now, peak_cm=860.0, peak_offset_h=14)
    events = alerts.detect_events(s, now, THRESHOLDS)
    assert len(events) == 1
    ev = events[0]
    assert ev.stufe == "Wasser auf Gelände"
    assert ev.peak_time > now
    assert 840.0 <= ev.peak_cm <= 900.0


def test_detect_classifies_sturmflut():
    now = pd.Timestamp("2026-01-10 00:00", tz="UTC")
    s = _tide(now, peak_cm=1000.0, peak_offset_h=14)
    (ev,) = alerts.detect_events(s, now, THRESHOLDS)
    assert ev.stufe == "schwere Sturmflut"  # >= 979


def test_detect_ignores_past_peaks():
    now = pd.Timestamp("2026-01-10 00:00", tz="UTC")
    s = _tide(now, peak_cm=900.0, peak_offset_h=-6)  # Scheitel liegt vor now
    assert alerts.detect_events(s, now, THRESHOLDS) == []


def _event(stufe="Wasser auf Gelände", peak_h=14, peak_cm=860.0):
    now = pd.Timestamp("2026-01-10 00:00", tz="UTC")
    peak = now + pd.Timedelta(hours=peak_h)
    return alerts.Event(
        start=peak - pd.Timedelta(hours=1),
        end=peak + pd.Timedelta(hours=1),
        peak_time=peak,
        peak_cm=peak_cm,
        stufe=stufe,
    )


NOW = pd.Timestamp("2026-01-10 00:00", tz="UTC")


def test_plan_creates_issue_for_new_event():
    (action,) = alerts.plan([_event()], [], NOW, THRESHOLDS)
    assert action.kind == "create"
    assert action.tag is True


def test_plan_touch_when_unchanged():
    ev = _event()
    iss = alerts.OpenIssue(
        number=1, start=ev.start, end=ev.end, peak_time=ev.peak_time, stufe=ev.stufe
    )
    (action,) = alerts.plan([ev], [iss], NOW, THRESHOLDS)
    assert action.kind == "touch"
    assert action.tag is False


def test_plan_comments_on_stufe_change():
    ev = _event(stufe="Sturmflut", peak_cm=900.0)
    iss = alerts.OpenIssue(
        number=1,
        start=ev.start,
        end=ev.end,
        peak_time=ev.peak_time,
        stufe="Wasser auf Gelände",
    )
    (action,) = alerts.plan([ev], [iss], NOW, THRESHOLDS)
    assert action.kind == "change"
    assert action.number == 1
    assert action.prev_stufe == "Wasser auf Gelände"
    assert action.tag is True


def test_plan_retracts_future_event_no_longer_forecast():
    # Offenes Issue mit kuenftigem Scheitel, aber kein aktuelles Event.
    peak = NOW + pd.Timedelta(hours=20)
    iss = alerts.OpenIssue(
        number=7,
        start=peak - pd.Timedelta(hours=1),
        end=peak + pd.Timedelta(hours=1),
        peak_time=peak,
        stufe="Sturmflut",
    )
    (action,) = alerts.plan([], [iss], NOW, THRESHOLDS)
    assert action.kind == "retract"
    assert action.tag is True


def test_plan_closes_passed_event():
    peak = NOW - pd.Timedelta(hours=8)  # Scheitel vorbei
    iss = alerts.OpenIssue(
        number=9,
        start=peak - pd.Timedelta(hours=1),
        end=peak + pd.Timedelta(hours=1),
        peak_time=peak,
        stufe="Wasser auf Gelände",
    )
    (action,) = alerts.plan([], [iss], NOW, THRESHOLDS)
    assert action.kind == "passed"
    assert action.tag is False


def test_plan_matches_drifted_window_to_same_issue():
    # Event driftet leicht (2 h spaeter) -> weiterhin dasselbe Issue, kein neues.
    ev = _event(peak_h=16)
    iss = alerts.OpenIssue(
        number=3,
        start=NOW + pd.Timedelta(hours=13),
        end=NOW + pd.Timedelta(hours=15),
        peak_time=NOW + pd.Timedelta(hours=14),
        stufe=ev.stufe,
    )
    (action,) = alerts.plan([ev], [iss], NOW, THRESHOLDS)
    assert action.kind == "touch"
    assert action.number == 3


def test_plan_ignores_deadband_event_without_issue():
    # Scheitel nur im Halte-Band (830 < Marke 834), kein offenes Issue -> nichts tun.
    ev = _event(stufe=None, peak_cm=830.0)
    assert alerts.plan([ev], [], NOW, THRESHOLDS) == []


def test_plan_keeps_issue_open_when_peak_dips_into_band():
    # Scheitel faellt knapp unter die Marke (831), aber im Band -> Issue bleibt
    # offen (touch), keine Entwarnung.
    ev = _event(stufe=None, peak_cm=831.0)
    iss = alerts.OpenIssue(
        number=5,
        start=ev.start,
        end=ev.end,
        peak_time=ev.peak_time,
        stufe="Wasser auf Gelände",
    )
    (action,) = alerts.plan([ev], [iss], NOW, THRESHOLDS)
    assert action.kind == "touch"
    assert action.event.stufe == "Wasser auf Gelände"


def _closed(number, ev, stufe="Wasser auf Gelände"):
    return alerts.OpenIssue(
        number=number,
        start=ev.start,
        end=ev.end,
        peak_time=ev.peak_time,
        stufe=stufe,
        is_open=False,
    )


def test_plan_reopens_closed_issue_after_retract():
    # Wie #37/#38: Issue wurde entwarnt (geschlossen), naechster Lauf sagt fuer
    # denselben Sturm wieder Gelaende vorher -> wieder oeffnen, kein neues Issue.
    ev = _event(peak_h=20)
    iss = _closed(37, _event(peak_h=8), stufe="Sturmflut")
    (action,) = alerts.plan([ev], [iss], NOW, THRESHOLDS)
    assert action.kind == "reopen"
    assert action.number == 37
    assert action.tag is True
    assert action.event.stufe == "Wasser auf Gelände"  # frisch klassifiziert


def test_plan_reopens_within_two_days_but_creates_beyond():
    old = _closed(10, _event(peak_h=0))
    near = _event(peak_h=47)  # Fenster-Start 46 h nach Ende des alten
    far = _event(peak_h=52)  # 50 h Abstand -> eigener Sturm
    (a,) = alerts.plan([near], [old], NOW, THRESHOLDS)
    assert (a.kind, a.number) == ("reopen", 10)
    (b,) = alerts.plan([far], [old], NOW, THRESHOLDS)
    assert b.kind == "create"


def test_plan_prefers_open_then_newest_closed():
    ev = _event()
    closed_old, closed_new = _closed(39, ev), _closed(40, ev)
    (a,) = alerts.plan([ev], [closed_old, closed_new], NOW, THRESHOLDS)
    assert (a.kind, a.number) == ("reopen", 40)
    open_iss = alerts.OpenIssue(
        number=12, start=ev.start, end=ev.end, peak_time=ev.peak_time, stufe=ev.stufe
    )
    (b,) = alerts.plan([ev], [closed_new, open_iss], NOW, THRESHOLDS)
    assert (b.kind, b.number) == ("touch", 12)


def test_plan_reopens_closest_closed_issue():
    # Zwei geschlossene Issues in Reichweite: das zeitlich naechste geht auf,
    # nicht das mit der hoechsten Nummer.
    ev = _event(peak_h=30)
    near = _closed(37, _event(peak_h=0))  # 30 h entfernt
    far_newer = _closed(40, _event(peak_h=70))  # 40 h entfernt
    (a,) = alerts.plan([ev], [near, far_newer], NOW, THRESHOLDS)
    assert (a.kind, a.number) == ("reopen", 37)


def test_plan_deadband_does_not_reopen():
    ev = _event(stufe=None, peak_cm=830.0)
    assert alerts.plan([ev], [_closed(3, ev)], NOW, THRESHOLDS) == []


def test_plan_leaves_unmatched_closed_issues_alone():
    peak = NOW + pd.Timedelta(hours=20)
    iss = _closed(
        8,
        alerts.Event(
            start=peak, end=peak, peak_time=peak, peak_cm=850.0, stufe="Sturmflut"
        ),
    )
    assert alerts.plan([], [iss], NOW, THRESHOLDS) == []


def test_body_shows_peak_and_stand():
    ev = _event(stufe="Sturmflut", peak_cm=901.0)
    stand = pd.Timestamp("2026-01-09 23:05", tz="UTC")
    body = alerts.issue_body(ev, "aaronspring", stand=stand)
    assert "**Scheitel:** 10.01.2026 15:00" in body
    assert "901 cm" in body
    assert "**Stand (Deploy):** 10.01.2026 00:05" in body
    parsed = alerts.parse_open_issue(1, body, is_open=False)
    assert parsed is not None and parsed.is_open is False


def test_sticky_stufe_hysteresis():
    # Innerhalb des Bandes um eine Grenze bleibt die Stufe haengen ...
    assert alerts.sticky_stufe("Sturmflut", 981.0, THRESHOLDS) == "Sturmflut"
    assert alerts.sticky_stufe("schwere Sturmflut", 977.0, THRESHOLDS) == (
        "schwere Sturmflut"
    )
    # ... erst jenseits des Bandes wird um-/herabgestuft.
    assert alerts.sticky_stufe("Sturmflut", 985.0, THRESHOLDS) == "schwere Sturmflut"
    assert alerts.sticky_stufe("schwere Sturmflut", 973.0, THRESHOLDS) == "Sturmflut"


def test_plan_no_change_on_jitter_across_class_boundary():
    # Scheitel pendelt knapp ueber die schwere-Grenze (981) -> kein Kommentar.
    ev = _event(stufe="schwere Sturmflut", peak_cm=981.0)
    iss = alerts.OpenIssue(
        number=6, start=ev.start, end=ev.end, peak_time=ev.peak_time, stufe="Sturmflut"
    )
    (action,) = alerts.plan([ev], [iss], NOW, THRESHOLDS)
    assert action.kind == "touch"


def test_marker_roundtrip():
    ev = _event(stufe="Sturmflut", peak_cm=901.0)
    body = alerts.issue_body(ev, "aaronspring", gauge_zero_m_nhn=-5.0)
    parsed = alerts.parse_open_issue(42, body)
    assert parsed is not None
    assert parsed.number == 42
    assert parsed.stufe == "Sturmflut"
    assert parsed.peak_time == ev.peak_time


def test_thresholds_and_series_from_payload():
    data = {
        "gelaende_cm": 834.0,
        "sturmflut_lines": [
            {"stufe": "Sturmflut", "cm": 888.0},
            {"stufe": "schwere Sturmflut", "cm": 979.0},
        ],
        "series": {
            "overwerder": [
                ["2026-01-10T00:00:00+00:00", 500.0],
                ["2026-01-10T00:10:00+00:00", 510.0],
            ]
        },
    }
    thr = alerts.thresholds_from_payload(data)
    assert thr["Wasser auf Gelände"] == 834.0
    assert thr["Sturmflut"] == 888.0
    s = alerts.series_from_payload(data)
    assert len(s) == 2
    assert s.index.tz is not None


def test_distance_lines_between_gelaende_and_sturmflut():
    assert alerts.distance_lines(848.2, THRESHOLDS) == [
        "- **Über Gelände-Marke:** 14 cm",
        "- **Unter Sturmflut:** 40 cm",
    ]


def test_distance_lines_show_neighbouring_stufen():
    assert alerts.distance_lines(900.0, THRESHOLDS) == [
        "- **Über Gelände-Marke:** 66 cm",
        "- **Über Sturmflut:** 12 cm",
        "- **Unter schwerer Sturmflut:** 79 cm",
    ]
    assert alerts.distance_lines(1080.0, THRESHOLDS) == [
        "- **Über Gelände-Marke:** 246 cm",
        "- **Über sehr schwerer Sturmflut:** 11 cm",
    ]


def test_distance_lines_in_hold_band_below_gelaende():
    # Laufendes Event, Scheitel knapp unter der Marke (Hysterese).
    assert alerts.distance_lines(831.0, THRESHOLDS) == [
        "- **Unter Gelände-Marke:** 3 cm"
    ]


def test_distance_lines_in_body_and_comments():
    ev = _event(stufe="Sturmflut", peak_cm=900.0)
    texts = [
        alerts.issue_body(ev, "x", thresholds=THRESHOLDS),
        alerts.change_comment(ev, "Wasser auf Gelände", "x", thresholds=THRESHOLDS),
        alerts.reopen_comment(ev, "x", thresholds=THRESHOLDS),
    ]
    for text in texts:
        assert "\n".join(alerts.distance_lines(900.0, THRESHOLDS)) in text


def _reported(ev, comment_cm):
    """Offenes Issue zu ``ev``, dessen letzter Kommentar ``comment_cm`` nannte."""
    body = alerts.issue_body(replace(ev, comment_cm=comment_cm), "x")
    return alerts.parse_open_issue(1, body)


def test_plan_comments_on_peak_jump_without_stufe_change():
    for peak, kind in [(867.0, "touch"), (868.0, "shift"), (836.0, "touch")]:
        ev = _event(peak_cm=peak)
        (action,) = alerts.plan([ev], [_reported(ev, 848.0)], NOW, THRESHOLDS)
        assert (action.kind, action.tag) == (kind, kind == "shift")
    ev = _event(peak_cm=840.0)
    (action,) = alerts.plan([ev], [_reported(ev, 870.0)], NOW, THRESHOLDS)
    assert (action.kind, action.prev_cm) == ("shift", 870.0)


def test_small_steps_add_up_and_comment_resets_baseline():
    iss = _reported(_event(peak_cm=840.0), None)
    kinds = []
    for peak in (850.0, 859.0, 861.0, 870.0):
        (action,) = alerts.plan([_event(peak_cm=peak)], [iss], NOW, THRESHOLDS)
        kinds.append(action.kind)
        iss = alerts.parse_open_issue(1, alerts.issue_body(action.event, "x"))
    assert kinds == ["touch", "touch", "shift", "touch"]
    assert iss.comment_cm == 861.0


def test_no_jump_comment_for_following_tide_after_peak():
    # Gemeldeter Scheitel (883) ist vorbei, es folgt nur noch eine kleinere Tide.
    iss = _reported(_event(peak_h=-1, peak_cm=883.0), None)
    (action,) = alerts.plan([_event(peak_h=11, peak_cm=850.0)], [iss], NOW, THRESHOLDS)
    assert action.kind == "touch"
    marker = alerts.parse_open_issue(1, alerts.issue_body(action.event, "x"))
    assert marker.comment_cm == 850.0


def test_old_marker_without_comment_cm_uses_last_peak():
    body = alerts.render_marker(_event(peak_cm=883.2)).replace(
        ', "comment_cm": 883.2', ""
    )
    assert "comment_cm" not in body
    assert alerts.parse_open_issue(1, body).comment_cm == 883.2


def test_shift_comment_text():
    text = alerts.shift_comment(
        _event(peak_cm=883.2), 848.2, "x", thresholds=THRESHOLDS
    )
    assert "**Scheitel gestiegen:** 848 → **883 cm** (+35 cm)" in text
    assert "- **Über Gelände-Marke:** 49 cm\n- **Unter Sturmflut:** 5 cm" in text
