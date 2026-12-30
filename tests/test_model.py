"""Synthetik-Test: Kalibrierung findet bekannte Parameter einer M2-Tide wieder.

Ausfuehren mit `python tests/test_model.py` oder `pytest tests/`.
"""

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wasserstand_overwerder.model import (
    Params,
    _on_grid,
    calibrate,
    interpolate,
    load_params,
    recent_bias_cm,
)

M2_MIN = 12.42 * 60.0  # M2-Periode in Minuten


def synthetic_tide(
    t0: pd.Timestamp,
    days: float,
    lag_minutes: float,
    mean_cm: float,
    amp_cm: float,
    freq: str = "5min",
) -> pd.Series:
    """Asymmetrische Tidekurve (M2 + Obertiden M4/M6), um `lag` verschoben.

    Die Obertiden sind wichtig: bei einer reinen Sinuskurve waere die
    Laufzeit in der Kalibrierung nicht identifizierbar.
    """
    idx = pd.date_range(t0, t0 + pd.Timedelta(days=days), freq=freq, tz="UTC")
    minutes = (idx - t0).total_seconds() / 60.0
    phase = 2.0 * np.pi * (minutes - lag_minutes) / M2_MIN
    spring_neap = 1.0 + 0.15 * np.sin(2.0 * np.pi * minutes / (14.77 * 24 * 60))
    shape = (
        np.cos(phase)
        + 0.25 * np.cos(2.0 * phase - 1.0)
        + 0.10 * np.cos(3.0 * phase + 0.5)
    )
    return pd.Series(mean_cm + amp_cm * spring_neap * shape, index=idx)


def build_scenario():
    """St. Pauli fuehrt, Overwerder +45 min, Zollenspieker +70 min."""
    t0 = pd.Timestamp("2026-06-01", tz="UTC")
    p = Params()  # Elbe-km-Defaults: f ~ 0.282
    tau_true = 70.0
    f = p.frac
    down = synthetic_tide(t0, 12, 0.0, 510, 180)  # St. Pauli
    target = synthetic_tide(t0, 12, tau_true * (1 - f), 505, 165)  # Overwerder
    up = synthetic_tide(t0, 12, tau_true, 500, 150)  # Zollenspieker
    return up, down, target, tau_true


def test_calibrate_recovers_lag():
    up, down, target, tau_true = build_scenario()
    params, metrics = calibrate(up, down, target)
    assert abs(params.tau_minutes - tau_true) <= 5.0, params.tau_minutes
    assert metrics["rmse_cm"] < 5.0, metrics
    assert metrics["corr"] > 0.999, metrics
    assert 0.0 < params.a_down < params.a_up  # Zollenspieker liegt naeher


def test_interpolate_matches_target():
    up, down, target, _ = build_scenario()
    params, _ = calibrate(up, down, target)
    est = interpolate(up, down, params)
    both = pd.concat({"est": est, "obs": target}, axis=1, join="inner").dropna()
    rmse = float(np.sqrt(((both["est"] - both["obs"]) ** 2).mean()))
    assert rmse < 5.0, rmse
    assert abs(recent_bias_cm(est, target)) < 3.0


def test_on_grid_keeps_long_gaps_nan():
    """Lange Messluecken bleiben NaN, kurze werden interpoliert."""
    idx = pd.date_range("2026-06-01", periods=10, freq="10min", tz="UTC")
    s = pd.Series(np.arange(10.0), index=idx).drop(idx[[2, 5, 6, 7]])
    g = _on_grid(s, max_gap_minutes=30)
    assert g.notna().loc[idx[1] : idx[3]].all()  # 20-min-Luecke: ueberbrueckt
    inner = g.loc[idx[4] + pd.Timedelta("1min") : idx[8] - pd.Timedelta("1min")]
    assert inner.isna().all()  # 40-min-Luecke: NaN
    assert g.loc[idx[4]] == 4.0 and g.loc[idx[8]] == 8.0  # Messpunkte bleiben
    assert _on_grid(s).notna().all()  # ohne max_gap wie bisher


def test_on_grid_nan_edges_and_duplicates():
    """Fuehrende/abschliessende NaN, nur NaN und doppelte Zeitstempel: kein Fehler."""
    idx = pd.date_range("2026-06-01", periods=10, freq="10min", tz="UTC")
    s = pd.Series(np.arange(10.0), index=idx)
    for bad in (s.where(s.index != idx[-1]), s.where(s.index != idx[0])):
        g = _on_grid(bad, max_gap_minutes=30)
        assert g.notna().all() and len(g) == 81  # 80 min Spanne, Rand-NaN gekappt
    assert _on_grid(s * np.nan, max_gap_minutes=30).empty
    dup = pd.concat([s, s.iloc[[3]] + 100.0])  # Doppelter Zeitstempel (Archiv)
    assert _on_grid(dup, max_gap_minutes=30).loc[idx[3]] == 103.0


def test_on_grid_gap_with_shift():
    """Wie in calibrate: Luecke bleibt NaN, auch wenn die Serie verschoben ist."""
    idx = pd.date_range("2026-06-01", periods=10, freq="10min", tz="UTC")
    s = pd.Series(np.arange(10.0), index=idx).drop(idx[[5, 6, 7]])
    g = _on_grid(s, shift_minutes=-17.0, max_gap_minutes=30)
    shift = pd.Timedelta(minutes=-17)
    inner = g.loc[
        idx[4] + shift + pd.Timedelta("1min") : idx[8] + shift - pd.Timedelta("1min")
    ]
    assert inner.isna().all() and g.loc[idx[8] + shift] == 8.0
    assert g.loc[: idx[4] + shift].notna().all()


def test_on_grid_coarse_sampling_not_masked():
    """Stuendliche Werte sind kein Ausfall: Schwelle waechst mit dem Messtakt."""
    idx = pd.date_range("2026-06-01", periods=12, freq="60min", tz="UTC")
    g = _on_grid(pd.Series(np.arange(12.0), index=idx), max_gap_minutes=30)
    assert g.notna().all()


def test_calibrate_ignores_long_gap():
    """Ein 38-h-Pegelausfall in Over darf den Fit nicht verfaelschen."""
    up, down, target, tau_true = build_scenario()
    gap = (target.index > target.index[0] + pd.Timedelta(days=3)) & (
        target.index < target.index[0] + pd.Timedelta(days=3, hours=38)
    )
    params, metrics = calibrate(up, down, target[~gap])
    assert abs(params.tau_minutes - tau_true) <= 5.0, params.tau_minutes
    assert metrics["rmse_cm"] < 5.0, metrics


def test_calibrate_hw_weight_improves_peaks():
    """Ist das HW hoeher als linear erklaerbar, trifft der gewichtete Fit es besser."""
    up, down, target, _ = build_scenario()
    bent = target + 0.0005 * (target - 505).clip(lower=0) ** 2
    _, plain = calibrate(up, down, bent, hw_weight=1.0)
    _, weighted = calibrate(up, down, bent)
    assert weighted["hw_n"] > 15
    assert weighted["hw_rmse_cm"] < 0.7 * plain["hw_rmse_cm"], (plain, weighted)
    assert weighted["rmse_cm"] < plain["rmse_cm"] + 3.0


def test_recent_bias_full_tide_cycle():
    """Default-Fenster = eine M2-Periode: phasenabhaengiger Fehler mittelt sich weg."""
    up, down, target, _ = build_scenario()
    # Modellfehler, der nur von der Tidephase abhaengt (kein echter Versatz)
    minutes = (target.index - target.index[0]).total_seconds() / 60.0
    pred = target + 10.0 * np.sin(2.0 * np.pi * minutes / M2_MIN)
    assert abs(recent_bias_cm(pred, target)) < 0.5


def test_recent_bias_needs_full_window():
    """Ueberlappen Modell und Messung nur 6 h, wird nicht korrigiert (NaN)."""
    up, down, target, _ = build_scenario()
    short = target[target.index > target.index[-1] - pd.Timedelta(hours=6)]
    assert np.isnan(recent_bias_cm(target + 5.0, short))
    assert abs(recent_bias_cm(target + 5.0, target) - 5.0) < 1e-6


def test_default_params_reasonable():
    p = Params()
    assert 0.25 < p.frac < 0.32
    w_up, w_down = p.weights()
    assert abs(w_up + w_down - 1.0) < 1e-9
    assert w_up > w_down  # Zollenspieker ist der naehere Pegel


def test_params_roundtrip(tmp_path=None):
    import tempfile

    p = Params(tau_minutes=72.0, a_up=0.7, a_down=0.3, offset_cm=-2.5)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "params.json")
        p.save(path)
        q = Params.load(path)
    assert q == p


def test_load_params_auto_detects_params_json():
    """Ohne Pfad: ./params.json falls vorhanden, sonst Entfernungs-Defaults."""
    import tempfile

    p = Params(tau_minutes=72.0, a_up=0.7, a_down=0.3, offset_cm=-2.5)
    cwd = os.getcwd()
    with tempfile.TemporaryDirectory() as d:
        try:
            os.chdir(d)
            assert load_params(None) == Params()  # keine Datei -> Defaults
            p.save("params.json")
            assert load_params(None) == p  # auto-erkannt
            Params(tau_minutes=50.0).save("other.json")
            assert load_params("other.json").tau_minutes == 50.0  # expliziter Pfad
        finally:
            os.chdir(cwd)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
    print("Alle Tests bestanden.")
