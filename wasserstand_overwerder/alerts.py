"""Alarm-Logik: aus der Overwerder-Vorhersage Gelände-/Sturmflut-Events ableiten
und mit offenen GitHub-Issues abgleichen (netzfrei, testbar).

Diese Datei enthält keine Netz-Aufrufe. Sie erkennt in der interpolierten
Overwerder-Vorhersage (cm über PNP) die vorhergesagten Tidehochwasser über der
Marke "Wasser auf Gelände", fasst sie zu Stürmen zusammen (48-h-Cluster) und
plant daraus die nötigen Issue-Aktionen. Der eigentliche GitHub-Verkehr steckt
in :mod:`wasserstand_overwerder.ghissues`, die Orchestrierung in
``alert_issues.py``.

Konventionen wie im übrigen Repo: cm über PNP, Zeitindizes tz-aware UTC, lokale
Ausgabe in Europe/Berlin.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace

import pandas as pd

from . import sturmflut

#: Label, an dem die Alarm-Issues erkannt werden.
LABEL = "wasserstand-alert"
#: Prefix des maschinenlesbaren Zustands-Markers im Issue-Body.
MARKER_PREFIX = "wasserstand-alert-state:"
#: Cluster-Abstand: Scheitel < GAP auseinander gehören zu einem Sturm/Event.
GAP = "48h"
#: Toleranz, mit der ein Event-Zeitfenster neben dem Fenster eines bestehenden
#: Issues (offen oder geschlossen) liegen darf, um als dasselbe Event zu gelten.
#: Ein neues Issue gibt es also erst bei mindestens 2 Tagen Abstand; liegt der
#: neue Scheitel näher an einem geschlossenen Issue, wird dieses wieder geöffnet.
OVERLAP_TOL = "48h"
#: Wie weit zurück (letzte Änderung) geschlossene Issues für den Abgleich
#: geladen werden. Muss Vorhersagehorizont + OVERLAP_TOL abdecken.
LOOKBACK = "14D"
#: Hysterese-Band (cm) gegen Zappeln an einer Schwelle bei stündlichen Läufen.
#: Eröffnet wird exakt an der Marke; geschlossen/herabgestuft erst, wenn der
#: Scheitel die Schwelle um HYSTERESE_CM klar unterschreitet, höhergestuft erst,
#: wenn er sie um HYSTERESE_CM klar überschreitet. So erzeugt eine Vorhersage,
#: die knapp um eine Grenze pendelt, nicht Lauf für Lauf neue Issues/Kommentare.
HYSTERESE_CM = 5.0
#: Kommentar auch ohne Stufen-Änderung, wenn sich der Scheitel seit dem letzten
#: Kommentar (bzw. dem Anlegen) um mindestens so viele cm geändert hat.
SCHEITEL_SPRUNG_CM = 20


@dataclass(frozen=True)
class Event:
    """Ein vorhergesagtes Überflutungs-Event (Sturm-Cluster über der Gelände-Marke).

    Alle Zeiten tz-aware UTC, ``peak_cm`` in cm über PNP, ``stufe`` die höchste
    erreichte Stufe aus :data:`sturmflut.STUFEN` (inkl. ``"Wasser auf Gelände"``).
    ``comment_cm`` ist der zuletzt gemeldete Scheitel; ``None`` heißt, dass
    dieser Lauf den aktuellen meldet.
    """

    start: pd.Timestamp
    end: pd.Timestamp
    peak_time: pd.Timestamp
    peak_cm: float
    stufe: str
    comment_cm: float | None = None


@dataclass(frozen=True)
class OpenIssue:
    """Aus einem Alarm-Issue geparster Zustand (aus dem Body-Marker).

    ``is_open`` ist ``False`` für geschlossene Issues; sie werden nur zum
    Wiedereröffnen abgeglichen, nie entwarnt/geschlossen.
    """

    number: int
    start: pd.Timestamp
    end: pd.Timestamp
    peak_time: pd.Timestamp
    stufe: str
    is_open: bool = True
    comment_cm: float | None = None


@dataclass(frozen=True)
class PlannedAction:
    """Eine geplante Issue-Aktion.

    ``kind``: ``"create"`` (neues Issue), ``"reopen"`` (geschlossenes Issue
    desselben Events wird wieder geöffnet), ``"change"`` (Stufe hat sich geändert,
    Kommentar + Marker-Update), ``"shift"`` (Stufe gleich, Scheitel deutlich
    verschoben, Kommentar mit ``prev_cm``), ``"touch"`` (unverändert, nur Marker/Fenster
    aktualisieren), ``"retract"`` (Event nicht mehr auf Gelände vorhergesagt ->
    Entwarnung + schließen), ``"passed"`` (Scheitel liegt in der Vergangenheit,
    kein künftiger Scheitel mehr -> schließen).
    """

    kind: str
    number: int | None = None
    event: Event | None = None
    prev_stufe: str | None = None
    prev_cm: float | None = None
    tag: bool = False


# --- Einlesen aus data.json --------------------------------------------------


def thresholds_from_payload(data: dict) -> dict[str, float]:
    """Stufen-Schwellen (cm über PNP) aus einem data.json-Dict.

    Nimmt die Gelände-Marke (``gelaende_cm``) und die BSH-Stufen
    (``sturmflut_lines``), so wie sie das Frontend erhält. Ergebnis passt zur
    Reihenfolge :data:`sturmflut.STUFEN`.
    """
    thresholds: dict[str, float] = {}
    if data.get("gelaende_cm") is not None:
        thresholds["Wasser auf Gelände"] = float(data["gelaende_cm"])
    for line in data.get("sturmflut_lines", []):
        thresholds[line["stufe"]] = float(line["cm"])
    return thresholds


def series_from_payload(data: dict, key: str = "overwerder") -> pd.Series:
    """Die Overwerder-Vorhersage aus data.json als tz-aware UTC-Serie (cm)."""
    pairs = data.get("series", {}).get(key, [])
    if not pairs:
        return pd.Series(dtype=float)
    idx = pd.to_datetime([p[0] for p in pairs], utc=True)
    vals = [float(p[1]) for p in pairs]
    return pd.Series(vals, index=idx).sort_index()


# --- Event-Erkennung ---------------------------------------------------------


def detect_events(
    target: pd.Series,
    now: pd.Timestamp,
    thresholds: dict[str, float],
    *,
    gap: str = GAP,
    hysterese_cm: float = HYSTERESE_CM,
) -> list[Event]:
    """Vorhergesagte Gelände-/Sturmflut-Events aus der Overwerder-Kurve.

    Nutzt :func:`sturmflut.tidal_highs`, betrachtet nur künftige Scheitel
    (``index >= now``) und fasst Scheitel, die weniger als ``gap``
    auseinanderliegen, zu einem Event zusammen.

    Erkannt wird bereits ab ``Gelände-Marke − hysterese_cm`` (Halte-Schwelle),
    damit ein knapp unter die Marke fallender Scheitel ein laufendes Event am
    Leben hält (kein Zappeln). ``stufe`` bleibt die echte Klassifikation des
    Scheitels und ist ``None``, wenn er die Marke selbst nicht erreicht; das
    Eröffnen an der echten Marke entscheidet :func:`plan`.
    """
    floor = thresholds.get("Wasser auf Gelände")
    if floor is None or target is None or len(target) == 0:
        return []
    keep_alive = floor - hysterese_cm
    highs = sturmflut.tidal_highs(target)
    future = highs[(highs.index >= now) & (highs >= keep_alive)].sort_index()
    if future.empty:
        return []

    limit = pd.Timedelta(gap)
    events: list[Event] = []
    times: list[pd.Timestamp] = []
    vals: list[float] = []

    def flush() -> None:
        s = pd.Series(vals, index=pd.DatetimeIndex(times))
        peak_cm = float(s.max())
        events.append(
            Event(
                start=s.index.min(),
                end=s.index.max(),
                peak_time=s.idxmax(),
                peak_cm=peak_cm,
                stufe=sturmflut.classify_level(peak_cm, thresholds),
            )
        )

    prev: pd.Timestamp | None = None
    for t, v in future.items():
        if prev is not None and (t - prev) > limit:
            flush()
            times, vals = [], []
        times.append(t)
        vals.append(float(v))
        prev = t
    if times:
        flush()
    return events


# --- Marker (maschinenlesbarer Zustand im Issue-Body) ------------------------


def render_marker(event: Event) -> str:
    """HTML-Kommentar-Marker mit dem Event-Zustand fuer den Issue-Body."""
    payload = {
        "start": event.start.isoformat(),
        "end": event.end.isoformat(),
        "peak_time": event.peak_time.isoformat(),
        "peak_cm": round(event.peak_cm, 1),
        "stufe": event.stufe,
        "comment_cm": round(
            event.peak_cm if event.comment_cm is None else event.comment_cm, 1
        ),
    }
    return f"<!-- {MARKER_PREFIX}{json.dumps(payload, ensure_ascii=False)} -->"


def parse_open_issue(
    number: int, body: str | None, *, is_open: bool = True
) -> OpenIssue | None:
    """Zustand aus dem Body-Marker eines Issues lesen (oder ``None``)."""
    if not body or MARKER_PREFIX not in body:
        return None
    start = body.index(MARKER_PREFIX) + len(MARKER_PREFIX)
    end = body.find("-->", start)
    if end == -1:  # Marker ohne schliessendes "-->": unbrauchbar, aber kein Crash
        return None
    try:
        data = json.loads(body[start:end].strip())
        return OpenIssue(
            number=number,
            start=pd.Timestamp(data["start"]),
            end=pd.Timestamp(data["end"]),
            peak_time=pd.Timestamp(data["peak_time"]),
            stufe=str(data["stufe"]),
            is_open=is_open,
            # Marker von vor SCHEITEL_SPRUNG_CM: ab dem letzten Stand zählen.
            comment_cm=float(data.get("comment_cm", data["peak_cm"])),
        )
    except (KeyError, ValueError, json.JSONDecodeError):
        return None


# --- Abgleich Events <-> offene Issues ---------------------------------------


def _overlaps(a: OpenIssue | Event, b: OpenIssue | Event, tol: pd.Timedelta) -> bool:
    return max(a.start, b.start) <= min(a.end, b.end) + tol


def sticky_stufe(
    prev_stufe: str,
    peak_cm: float,
    thresholds: dict[str, float],
    hysterese_cm: float = HYSTERESE_CM,
) -> str | None:
    """Stufe eines laufenden Events mit Hysterese gegen Grenz-Zappeln.

    Ausgehend von ``prev_stufe`` wird nur dann höhergestuft, wenn ``peak_cm`` die
    nächste Schwelle um ``hysterese_cm`` überschreitet, und nur dann herabgestuft,
    wenn er die aktuelle Schwelle um ``hysterese_cm`` unterschreitet. ``None``
    heißt: unter die Gelände-Marke (minus Band) gefallen. Reihenfolge:
    :data:`sturmflut.STUFEN`.
    """
    order = [s for s in sturmflut.STUFEN if s in thresholds]
    if prev_stufe not in order:  # unbekannt: frische Klassifikation
        return sturmflut.classify_level(peak_cm, thresholds)
    i = order.index(prev_stufe)
    while i + 1 < len(order) and peak_cm >= thresholds[order[i + 1]] + hysterese_cm:
        i += 1
    while i >= 0 and peak_cm < thresholds[order[i]] - hysterese_cm:
        i -= 1
    return order[i] if i >= 0 else None


def _peak_jumped(event: Event, issue: OpenIssue, now: pd.Timestamp) -> bool:
    """Scheitel seit dem letzten Kommentar um ``SCHEITEL_SPRUNG_CM`` geändert?

    Nicht, wenn der gemeldete Scheitel schon vorbei ist: dann ist ``event`` nur
    noch eine Folgetide desselben Sturms.
    """
    if issue.comment_cm is None or issue.peak_time < now:
        return False
    return abs(round(event.peak_cm) - round(issue.comment_cm)) >= SCHEITEL_SPRUNG_CM


def plan(
    events: list[Event],
    issues: list[OpenIssue],
    now: pd.Timestamp,
    thresholds: dict[str, float],
    *,
    overlap_tol: str = OVERLAP_TOL,
    hysterese_cm: float = HYSTERESE_CM,
) -> list[PlannedAction]:
    """Aktionen ableiten: neue Issues, Stufen-Kommentare, Entwarnungen.

    Jedes Event wird über Zeitfenster-Nähe (``overlap_tol``) höchstens einem
    Issue zugeordnet (ein Issue pro Sturm), bevorzugt einem offenen, sonst dem
    jüngsten geschlossenen; ein geschlossenes wird wieder geöffnet. Eröffnet
    (neu oder wieder) wird nur an der echten Gelände-Marke (Events im Halte-Band
    ohne Treffer werden ignoriert); die Stufe eines laufenden Events folgt der
    Hysterese (:func:`sticky_stufe`), sodass eine um eine Grenze pendelnde
    Vorhersage keine wechselnden Kommentare erzeugt. Bleibt die Stufe gleich,
    folgt ein Kommentar erst ab ``SCHEITEL_SPRUNG_CM`` Änderung. Offene
    Issues ohne aktuelles (Halte-)Event werden entwarnt (künftig,
    aber klar unter der Marke) bzw. als vorbei geschlossen (Scheitel bereits
    vergangen); geschlossene bleiben zu.
    """
    tol = pd.Timedelta(overlap_tol)
    actions: list[PlannedAction] = []
    used: set[int] = set()

    for event in events:
        # Offene zuerst, dann das zeitlich nächste geschlossene (bei Gleichstand
        # das jüngste), damit nicht das Issue eines Nachbar-Sturms aufgeht.
        candidates = sorted(
            (
                iss
                for iss in issues
                if iss.number not in used and _overlaps(event, iss, tol)
            ),
            key=lambda i: (
                not i.is_open,
                abs(i.peak_time - event.peak_time),
                -i.number,
            ),
        )
        match = candidates[0] if candidates else None
        if match is None or not match.is_open:
            # Neu/Wiedereröffnen nur, wenn der Scheitel die echte Gelände-Marke
            # erreicht; Scheitel bloß im Halte-Band (stufe None) tun nichts.
            if event.stufe is None:
                continue
            if match is None:
                actions.append(PlannedAction("create", event=event, tag=True))
            else:
                used.add(match.number)
                actions.append(
                    PlannedAction(
                        "reopen",
                        number=match.number,
                        event=event,
                        prev_stufe=match.stufe,
                        tag=True,
                    )
                )
            continue
        used.add(match.number)
        stufe = sticky_stufe(match.stufe, event.peak_cm, thresholds, hysterese_cm)
        event = replace(event, stufe=stufe or match.stufe)
        if event.stufe != match.stufe:
            actions.append(
                PlannedAction(
                    "change",
                    number=match.number,
                    event=event,
                    prev_stufe=match.stufe,
                    tag=True,
                )
            )
        elif _peak_jumped(event, match, now):
            actions.append(
                PlannedAction(
                    "shift",
                    number=match.number,
                    event=event,
                    prev_stufe=match.stufe,
                    prev_cm=match.comment_cm,
                    tag=True,
                )
            )
        else:
            # Vergleichswert behalten, sonst blieben kleine Schritte unbemerkt.
            # Ist der gemeldete Scheitel vorbei, zählt ab jetzt die Folgetide.
            if match.peak_time >= now:
                event = replace(event, comment_cm=match.comment_cm)
            actions.append(
                PlannedAction(
                    "touch",
                    number=match.number,
                    event=event,
                    prev_stufe=match.stufe,
                )
            )

    for iss in issues:
        if iss.number in used or not iss.is_open:
            continue
        if iss.peak_time >= now:
            # Vorhersage nimmt das Event von der Gelände-Marke zurück -> Entwarnung.
            actions.append(
                PlannedAction(
                    "retract", number=iss.number, prev_stufe=iss.stufe, tag=True
                )
            )
        else:
            # Scheitel liegt in der Vergangenheit, kein künftiger mehr -> vorbei.
            actions.append(
                PlannedAction("passed", number=iss.number, prev_stufe=iss.stufe)
            )
    return actions


# --- Rendering von Titel/Body/Kommentaren ------------------------------------

TZ = "Europe/Berlin"


def fmt_local(ts: pd.Timestamp) -> str:
    """Zeit in gesetzlicher Zeit (Europe/Berlin) als ``TT.MM.JJJJ HH:MM``."""
    return ts.tz_convert(TZ).strftime("%d.%m.%Y %H:%M")


def _height_line(event: Event, gauge_zero_m_nhn: float | None) -> str:
    pnp = f"{event.peak_cm:.0f} cm über PNP"
    if gauge_zero_m_nhn is not None:
        nhn = event.peak_cm / 100.0 + gauge_zero_m_nhn
        return f"{pnp} (≈ NHN {nhn:+.2f} m)"
    return pnp


def distance_lines(peak_cm: float, thresholds: dict[str, float] | None) -> list[str]:
    """Abstände des Scheitels zu den Stufen-Schwellen als Markdown-Liste (cm).

    Immer der Abstand zur Gelände-Marke, dazu die höchste überschrittene und die
    nächsthöhere Stufe. Maßgeblich ist der Scheitel selbst, nicht die per
    Hysterese gehaltene Stufe des Issues. Gerechnet wird mit dem gerundeten
    Scheitel, damit die Werte zur angezeigten Höhe passen.
    """
    if not thresholds:
        return []
    peak = round(peak_cm)
    order = [s for s in sturmflut.STUFEN if s in thresholds]
    reached = [s for s in order if peak >= thresholds[s]]
    above = [s for s in order if peak < thresholds[s]]
    shown = {"Wasser auf Gelände", *reached[-1:], *above[:1]}
    lines = []
    for stufe in order:
        if stufe not in shown:
            continue
        diff = peak - thresholds[stufe]
        name = (
            "Gelände-Marke"
            if stufe == "Wasser auf Gelände"
            else stufe.replace("schwere ", "schwerer ")  # Dativ
        )
        lines.append(
            f"- **{'Über' if diff >= 0 else 'Unter'} {name}:** {abs(diff):.0f} cm"
        )
    return lines


def issue_title(event: Event) -> str:
    """Kurzer Issue-Titel mit höchster Stufe und lokalem Scheiteltag."""
    day = fmt_local(event.peak_time)[:10]
    return f"⚠️ Overwerder: {event.stufe} vorhergesagt am {day}"


def issue_body(
    event: Event,
    mention: str,
    *,
    gauge_zero_m_nhn: float | None = None,
    thresholds: dict[str, float] | None = None,
    stand: pd.Timestamp | None = None,
) -> str:
    """Issue-Body mit Erwähnung, Kennzahlen und maschinenlesbarem Marker.

    Scheitel-Zeit und -Höhe sind die des jüngsten Exports; ``stand``
    (``generated_at`` aus data.json) zeigt, wann dieser Export/Deploy lief.
    """
    lines = [
        f"@{mention} — für **Overwerder** ist **Wasser auf dem Gelände** vorhergesagt.",
        "",
        f"- **Höchste Stufe:** {event.stufe}",
        f"- **Scheitel:** {fmt_local(event.peak_time)} (gesetzliche Zeit)",
        f"- **Höhe:** {_height_line(event, gauge_zero_m_nhn)}",
        *distance_lines(event.peak_cm, thresholds),
        f"- **Event-Fenster:** {fmt_local(event.start)} – {fmt_local(event.end)}",
    ]
    if stand is not None:
        lines.append(f"- **Stand (Deploy):** {fmt_local(stand)}")
    lines += [
        "",
        "Ein Issue pro Sturmflut-Event (neues Issue erst ab 2 Tagen Abstand). "
        "Scheitel und Stand werden bei jedem Lauf aktualisiert; bei "
        f"Stufen-Änderung, Scheitel-Änderung ab {SCHEITEL_SPRUNG_CM} cm, Entwarnung "
        "oder Wiedereröffnung folgt ein Kommentar.",
        "",
        render_marker(event),
    ]
    return "\n".join(lines)


def change_comment(
    event: Event,
    prev_stufe: str | None,
    mention: str,
    *,
    gauge_zero_m_nhn: float | None = None,
    thresholds: dict[str, float] | None = None,
) -> str:
    """Kommentar bei geänderter Stufe (mit erneuter Erwähnung)."""
    prev = prev_stufe or "unbekannt"
    higher = _rank(event.stufe) > _rank(prev_stufe)
    verb = "Höherstufung" if higher else "Herabstufung"
    return "\n".join(
        [
            f"@{mention} — **{verb}:** {prev} → **{event.stufe}**.",
            "",
            f"- **Neuer Scheitel:** {fmt_local(event.peak_time)} "
            f"({_height_line(event, gauge_zero_m_nhn)})",
            *distance_lines(event.peak_cm, thresholds),
        ]
    )


def shift_comment(
    event: Event,
    prev_cm: float,
    mention: str,
    *,
    gauge_zero_m_nhn: float | None = None,
    thresholds: dict[str, float] | None = None,
) -> str:
    """Kommentar bei deutlich geändertem Scheitel ohne neue Stufe."""
    diff = round(event.peak_cm) - round(prev_cm)
    verb = "gestiegen" if diff > 0 else "gesunken"
    return "\n".join(
        [
            f"@{mention} — **Scheitel {verb}:** {prev_cm:.0f} → "
            f"**{event.peak_cm:.0f} cm** ({diff:+d} cm), Stufe unverändert: "
            f"{event.stufe}.",
            "",
            f"- **Neuer Scheitel:** {fmt_local(event.peak_time)} "
            f"({_height_line(event, gauge_zero_m_nhn)})",
            *distance_lines(event.peak_cm, thresholds),
        ]
    )


def reopen_comment(
    event: Event,
    mention: str,
    *,
    gauge_zero_m_nhn: float | None = None,
    thresholds: dict[str, float] | None = None,
) -> str:
    """Kommentar beim Wiedereröffnen (Event erneut auf Gelände vorhergesagt)."""
    return "\n".join(
        [
            f"@{mention} — **Erneut vorhergesagt:** **{event.stufe}**. "
            "Issue wird wieder geöffnet.",
            "",
            f"- **Scheitel:** {fmt_local(event.peak_time)} "
            f"({_height_line(event, gauge_zero_m_nhn)})",
            *distance_lines(event.peak_cm, thresholds),
        ]
    )


def retract_comment(mention: str) -> str:
    """Kommentar bei Entwarnung (Event nicht mehr auf Gelände vorhergesagt)."""
    return (
        f"@{mention} — **Entwarnung:** Für dieses Event wird **kein Wasser auf dem "
        f"Gelände** mehr vorhergesagt. Issue wird geschlossen."
    )


def passed_comment() -> str:
    """Kommentar, wenn der Scheitel vorbei ist (kein künftiger mehr)."""
    return (
        "Der vorhergesagte Scheitel liegt in der Vergangenheit. Issue wird geschlossen."
    )


def _rank(stufe: str | None) -> int:
    """Index der Stufe in :data:`sturmflut.STUFEN` (-1, falls unbekannt)."""
    if stufe in sturmflut.STUFEN:
        return sturmflut.STUFEN.index(stufe)
    return -1
