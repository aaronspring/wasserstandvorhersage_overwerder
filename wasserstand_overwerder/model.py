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
    BIAS_WINDOW_H,
    ELBE_KM,
    HW_WEIGHT,
    HW_WINDOW_MINUTES,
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


def _hw_weights(index: pd.DatetimeIndex, highs: pd.Series, weight: float) -> np.ndarray:
    """Fit-Gewichte: ``weight`` nahe einem Tidehochwasser, sonst 1."""
    pos = highs.index.get_indexer(
        index, method="nearest", tolerance=pd.Timedelta(minutes=HW_WINDOW_MINUTES)
    )
    return np.where(pos >= 0, weight, 1.0)


def _peak_errors(est: pd.Series, highs: pd.Series) -> np.ndarray:
    """Scheitelhoehe Modell - Messung je Tidehochwasser (Zeitversatz egal)."""
    win = pd.Timedelta(minutes=HW_WINDOW_MINUTES)
    errors = []
    for t, cm in highs.items():
        near = est[t - win : t + win]
        if len(near) >= 2 * HW_WINDOW_MINUTES:  # ohne Luecke im Fenster
            errors.append(near.max() - cm)
    return np.array(errors)


def calibrate(
    up: pd.Series,
    down: pd.Series,
    target: pd.Series,
    base: Params | None = None,
    tau_grid: np.ndarray | None = None,
    hw_weight: float = HW_WEIGHT,
) -> tuple[Params, dict]:
    """Fit (tau, a_up, a_down, c) per Gittersuche + linearer Regression.

    target: Beobachtungen am Pegel Over (cm ueber PNP). Alle drei Serien sind
    Messungen; Luecken > OBS_MAX_GAP_MINUTES gehen nicht in den Fit ein.
    Werte um die Tidehochwasser zaehlen ``hw_weight``-fach (1 = ungewichtet), auch
    bei der Wahl von tau. Rueckgabe: (Params, Metriken des besten Fits); rmse/mae/
    bias/corr sind ungewichtet, ``hw_*`` gelten fuer die Scheitelhoehen.
    """
    base = base or Params()
    if tau_grid is None:
        tau_grid = np.arange(0.0, 181.0, 5.0)
    gap = OBS_MAX_GAP_MINUTES
    target_g = _on_grid(target, max_gap_minutes=gap)
    highs = tidal_highs(target_g)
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
        obs = df["obs"].to_numpy()
        w = _hw_weights(df.index, highs, hw_weight)
        sw = np.sqrt(w)
        coef, *_ = np.linalg.lstsq(A * sw[:, None], obs * sw, rcond=None)
        resid = obs - A @ coef
        score = float(np.average(resid**2, weights=w))
        if best is None or score < best[0]:
            fitted = Params(
                **{
                    **asdict(p),
                    "a_up": float(coef[0]),
                    "a_down": float(coef[1]),
                    "offset_cm": float(coef[2]),
                }
            )
            hw = _peak_errors(pd.Series(A @ coef, index=df.index), highs)
            metrics = {
                "rmse_cm": float(np.sqrt(np.mean(resid**2))),
                "mae_cm": float(np.mean(np.abs(resid))),
                "bias_cm": float(np.mean(resid)),
                "corr": float(np.corrcoef(A @ coef, df["obs"])[0, 1]),
                "n": int(len(df)),
                "tau_minutes": float(tau),
                "hw_n": int(hw.size),
                "hw_rmse_cm": float(np.sqrt(np.mean(hw**2))) if hw.size else np.nan,
                "hw_bias_cm": float(np.mean(hw)) if hw.size else np.nan,
            }
            best = (score, fitted, metrics)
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
