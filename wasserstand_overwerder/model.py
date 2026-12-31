"""Interpolationsmodell Overwerder und Kalibrierung am Pegel Over.

Modell:
    O(t) = a_up * Z(t + f*tau) + a_down * P(t - (1-f)*tau) + c

Z = Zollenspieker (stromauf), P = St. Pauli (stromab). Die Tidewelle laeuft
stromauf (St. Pauli zuerst, dann Overwerder, dann Zollenspieker); tau ist die
Laufzeit St. Pauli -> Zollenspieker, f der Streckenanteil
Zollenspieker -> Overwerder an der Gesamtstrecke.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from .config import (
    BIAS_FADE,
    BIAS_TIDES,
    BIAS_WINDOW_H,
    ELBE_KM,
    EXTREME_WINDOW_MINUTES,
    OBS_MAX_GAP_MINUTES,
)
from .sturmflut import tidal_highs

GRID = "1min"


@dataclass
class Params:
    km_target: float = ELBE_KM["overwerder"]
    km_up: float = ELBE_KM["zollenspieker"]
    km_down: float = ELBE_KM["st_pauli"]
    tau_minutes: float = 60.0  # Laufzeit St. Pauli -> Zollenspieker
    a_up: float | None = None  # None -> entfernungsgewichtet
    a_down: float | None = None
    offset_cm: float = 0.0

    @property
    def frac(self) -> float:
        """Streckenanteil Zollenspieker -> Overwerder (0..1)."""
        return (self.km_target - self.km_up) / (self.km_down - self.km_up)

    def weights(self) -> tuple[float, float]:
        if self.a_up is not None and self.a_down is not None:
            return self.a_up, self.a_down
        return 1.0 - self.frac, self.frac

    def save(self, path: str) -> None:
        with open(path, "w") as fh:
            json.dump(asdict(self), fh, indent=2)

    @classmethod
    def load(cls, path: str) -> Params:
        with open(path) as fh:
            return cls(**json.load(fh))

    def describe(self) -> str:
        """Kurzbeschreibung der Parameter fuer CLI-Ausgaben."""
        return (
            f"Modell: tau={self.tau_minutes:.0f} min, "
            f"Gewichte={tuple(round(w, 3) for w in self.weights())}, "
            f"Offset={self.offset_cm:+.1f} cm"
        )


def load_params(path: str | None = None) -> Params:
    """Params laden: expliziter Pfad, sonst ./params.json falls vorhanden,
    sonst Entfernungs-Defaults."""
    if path is None and os.path.exists("params.json"):
        path = "params.json"
    return Params.load(path) if path else Params()


def _on_grid(
    s: pd.Series, shift_minutes: float = 0.0, max_gap_minutes: float | None = None
) -> pd.Series:
    """Serie zeitverschieben und auf ein 1-Minuten-Raster interpolieren.

    shift_minutes > 0 verschiebt die Kurve in die Zukunft (Signal kommt am
    Zielort spaeter an als am Quellpegel). Mit ``max_gap_minutes`` bleiben
    Rasterpunkte in laengeren Messluecken NaN, statt linear ueberbrueckt zu werden.
    Die Schwelle waechst auf das Dreifache des ueblichen Messtakts, falls dieser
    groeber ist. NaN-Werte und doppelte Zeitstempel werden vorher verworfen.
    """
    s = s.dropna().sort_index()
    s = s[~s.index.duplicated(keep="last")]
    if s.empty:
        return s
    s.index = s.index + pd.Timedelta(minutes=shift_minutes)
    grid = pd.date_range(s.index[0].ceil(GRID), s.index[-1].floor(GRID), freq=GRID)
    union = s.index.union(grid)
    out = s.reindex(union).interpolate(method="time").reindex(grid)
    if max_gap_minutes is not None and len(s) > 1:
        t = s.index
        step = t.to_series().diff().median()
        gap = max(pd.Timedelta(minutes=max_gap_minutes), 3 * step)
        prev = t[t.searchsorted(grid, side="right") - 1]
        nxt = t[t.searchsorted(grid, side="left")]
        out[(nxt - prev) > gap] = np.nan
    return out


def interpolate(up: pd.Series, down: pd.Series, params: Params) -> pd.Series:
    """Vorhersage Overwerder (cm ueber PNP) aus den Pegeln stromauf/stromab."""
    f = params.frac
    # Zollenspieker laeuft dem Zielort um f*tau hinterher -> Kurve um f*tau
    # zurueckziehen; St. Pauli laeuft (1-f)*tau voraus -> vorschieben.
    up_g = _on_grid(up, shift_minutes=-params.tau_minutes * f)
    down_g = _on_grid(down, shift_minutes=+params.tau_minutes * (1.0 - f))
    a_up, a_down = params.weights()
    est = a_up * up_g + a_down * down_g + params.offset_cm
    est = est.dropna()
    est.name = "overwerder"
    return est


def calibrate(
    up: pd.Series,
    down: pd.Series,
    target: pd.Series,
    base: Params | None = None,
    tau_grid: np.ndarray | None = None,
) -> tuple[Params, dict]:
    """Fit (tau, a_up, a_down, c) per Gittersuche + linearer Regression.

    target: Beobachtungen am Pegel Over (cm ueber PNP). Alle drei Serien sind
    Messungen; Luecken > OBS_MAX_GAP_MINUTES gehen nicht in den Fit ein.
    Rueckgabe: (Params, Metriken des besten Fits).
    """
    base = base or Params()
    if tau_grid is None:
        tau_grid = np.arange(0.0, 181.0, 5.0)
    gap = OBS_MAX_GAP_MINUTES
    target_g = _on_grid(target, max_gap_minutes=gap)
    best: tuple[float, Params, dict] | None = None
    for tau in tau_grid:
        p = Params(
            **{
                **asdict(base),
                "tau_minutes": float(tau),
                "a_up": None,
                "a_down": None,
                "offset_cm": 0.0,
            }
        )
        f = p.frac
        up_g = _on_grid(up, shift_minutes=-tau * f, max_gap_minutes=gap)
        down_g = _on_grid(down, shift_minutes=+tau * (1.0 - f), max_gap_minutes=gap)
        df = pd.concat(
            {"up": up_g, "down": down_g, "obs": target_g}, axis=1, join="inner"
        ).dropna()
        if len(df) < 100:
            continue
        A = np.column_stack([df["up"], df["down"], np.ones(len(df))])
        coef, *_ = np.linalg.lstsq(A, df["obs"].to_numpy(), rcond=None)
        resid = df["obs"].to_numpy() - A @ coef
        rmse = float(np.sqrt(np.mean(resid**2)))
        if best is None or rmse < best[0]:
            fitted = Params(
                **{
                    **asdict(p),
                    "a_up": float(coef[0]),
                    "a_down": float(coef[1]),
                    "offset_cm": float(coef[2]),
                }
            )
            metrics = {
                "rmse_cm": rmse,
                "mae_cm": float(np.mean(np.abs(resid))),
                "bias_cm": float(np.mean(resid)),
                "corr": float(np.corrcoef(A @ coef, df["obs"])[0, 1]),
                "n": int(len(df)),
                "tau_minutes": float(tau),
            }
            best = (rmse, fitted, metrics)
    if best is None:
        raise RuntimeError("Kalibrierung fehlgeschlagen: zu wenig ueberlappende Daten.")
    return best[1], best[2]


def recent_bias_cm(
    prediction: pd.Series,
    observation: pd.Series,
    hours: float = BIAS_WINDOW_H,
    min_coverage: float = 0.9,
) -> float:
    """Mittleres Residuum (Modell - Beobachtung) der letzten Stunden.

    Default ist eine volle M2-Periode, damit Flut und Ebbe gleich gewichtet sind.
    Deckt die Ueberlappung von Modell und Messung weniger als ``min_coverage``
    des Fensters ab (Messluecke, Vorhersage reicht nicht weit genug zurueck),
    waere das Mittel phasenabhaengig: dann NaN, der Aufrufer korrigiert nicht.
    """
    obs_g = _on_grid(observation, max_gap_minutes=OBS_MAX_GAP_MINUTES)
    df = pd.concat(
        {"pred": _on_grid(prediction), "obs": obs_g},
        axis=1,
        join="inner",
    ).dropna()
    if df.empty:
        return float("nan")
    cutoff = df.index.max() - pd.Timedelta(hours=hours)
    df = df[df.index > cutoff]
    if len(df) < min_coverage * hours * 60:
        return float("nan")
    return float((df["pred"] - df["obs"]).mean())


@dataclass
class TideBias:
    """Modellfehler (Modell - Messung) getrennt nach Hoch- und Niedrigwasser."""

    hw_cm: float  # mittlerer Fehler der letzten Hochwasser-Scheitel
    lw_cm: float  # mittlerer Fehler der letzten Niedrigwasser
    hw_level: float  # mittlere Hoehe dieser Hochwasser (cm ueber PNP)
    lw_level: float

    def apply(self, target: pd.Series) -> pd.Series:
        """Bias abziehen: voll am Scheitel, ueber BIAS_FADE des Hubs auf 0 fallend."""
        w = (target - self.lw_level) / (self.hw_level - self.lw_level)
        near_hw = (1 - (1 - w) / BIAS_FADE).clip(0, 1)
        near_lw = (1 - w / BIAS_FADE).clip(0, 1)
        return target - near_hw * self.hw_cm - near_lw * self.lw_cm


def _last_extreme_errors(
    est: pd.Series, obs: pd.Series, n: int
) -> tuple[float, float] | None:
    """(mittlerer Fehler, mittlere Hoehe) der letzten n Hochwasser, sonst None.

    Nur Hochwasser mit lueckenlosem Fenster in Modell und Messung zaehlen; das
    schliesst auch Scheinscheitel am Rand einer Messluecke aus.
    """
    win = pd.Timedelta(minutes=EXTREME_WINDOW_MINUTES)
    full = 2 * EXTREME_WINDOW_MINUTES + 1
    found = []
    for t, level in tidal_highs(obs, min_height_cm=-np.inf)[::-1].items():
        e = est[t - win : t + win]
        if e.count() == full and obs[t - win : t + win].count() == full:
            found.append((e.max() - level, level))
        if len(found) == n:
            error, height = np.mean(found, axis=0)
            return float(error), float(height)
    return None


def tide_bias(
    up: pd.Series,
    down: pd.Series,
    target: pd.Series,
    params: Params,
    n: int = BIAS_TIDES,
) -> TideBias | None:
    """Fehler der letzten n Hoch- und Niedrigwasser aus gemessenen Pegeln.

    up/down/target: Messungen Zollenspieker, St. Pauli, Over. None, wenn nicht
    genug vollstaendig gemessene Tiden vorliegen.
    """
    f, tau, gap = params.frac, params.tau_minutes, OBS_MAX_GAP_MINUTES
    a_up, a_down = params.weights()
    est = (
        a_up * _on_grid(up, shift_minutes=-tau * f, max_gap_minutes=gap)
        + a_down * _on_grid(down, shift_minutes=tau * (1.0 - f), max_gap_minutes=gap)
        + params.offset_cm
    )
    obs = _on_grid(target, max_gap_minutes=gap)
    if est.empty or obs.empty:
        return None
    high = _last_extreme_errors(est, obs, n)
    low = _last_extreme_errors(-est, -obs, n)  # Niedrigwasser = gespiegelt
    if high is None or low is None:
        return None
    return TideBias(high[0], -low[0], high[1], -low[1])


def correct_bias(
    target: pd.Series,
    params: Params,
    obs: dict[str, pd.Series],
    reference: pd.Series | None = None,
) -> tuple[pd.Series, str]:
    """Vorhersage mit den juengsten Messungen korrigieren: (Kurve, Logtext).

    obs: vorhandene Messungen je Pegel (over, zollenspieker, st_pauli). Reichen
    sie nicht fuer den Tide-Bias, gilt das Mittel einer Tideperiode, sonst bleibt
    die Vorhersage unveraendert. Der abgezogene Bias steht fuers Archiv in
    ``attrs`` (``bias_hw_cm``, ``bias_lw_cm``; beim Mittel gleich).

    reference: Kurve fuer das Rueckfall-Mittel (Default ``target``). Fuer die
    astronomische Tide die Vorhersage angeben, sonst wird der Windstau als
    Modellfehler herausgerechnet.
    """
    if "over" not in obs:
        return target, "Bias-Korrektur uebersprungen: keine Messung am Pegel Over"
    if {"zollenspieker", "st_pauli"} <= obs.keys():
        bias = tide_bias(obs["zollenspieker"], obs["st_pauli"], obs["over"], params)
        if bias is not None:
            out = bias.apply(target)
            out.attrs.update(bias_hw_cm=bias.hw_cm, bias_lw_cm=bias.lw_cm)
            return out, (
                f"Bias-Korrektur: Hochwasser {bias.hw_cm:+.1f} cm, Niedrigwasser "
                f"{bias.lw_cm:+.1f} cm (Modell - Messung, letzte {BIAS_TIDES} Tiden)"
            )
    mean = recent_bias_cm(target if reference is None else reference, obs["over"])
    if np.isnan(mean):
        return target, "Bias-Korrektur uebersprungen: zu wenig Messungen"
    out = target - mean
    out.attrs.update(bias_hw_cm=mean, bias_lw_cm=mean)
    return out, (
        f"Bias-Korrektur (Rueckfall): {mean:+.1f} cm "
        f"(Modell - Messung, letzte {BIAS_WINDOW_H:g} h)"
    )
