"""Synthetik-Tests fuer die Ueberflutungs-Zeitpunkte (netzfrei, ohne DGM1).

Gelaende: Strom (NaN) links, Vorland 2,5 m, Sommerdeich 3,0 m, Senke 2,0 m
dahinter, Hauptdeich 8 m. Prueft Ueberlaufhoehe, Beginn/Dauer und die
Erkennung der DGM1-Wasser-Platzhalter.
"""

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wasserstand_overwerder import inundation


def terrain() -> np.ndarray:
    z = np.full((20, 50), 2.5)
    z[:, :10] = np.nan  # Strom
    z[:, 20] = 3.0  # Sommerdeich
    z[:, 21:30] = 2.0  # Senke hinter dem Sommerdeich
    z[:, 30] = 8.0  # Hauptdeich
    z[:, 31:] = 1.0  # Hinterland, tiefer als alles davor
    return z


def test_spill_elevation_respects_dikes():
    z = terrain()
    spill = inundation.spill_elevation(z, inundation.river_mask(z))
    np.testing.assert_allclose(spill[:, 10:20], 2.5)  # Vorland: eigene Hoehe
    np.testing.assert_allclose(spill[:, 21:30], 3.0)  # Senke: erst ab Deichkrone
    np.testing.assert_allclose(spill[:, 31:], 8.0)  # Hinterland: Hauptdeich
    assert np.isnan(spill[:, :10]).all()


def test_flood_timing_onset_duration_depth():
    z = terrain()
    spill = inundation.spill_elevation(z, inundation.river_mask(z))
    idx = pd.date_range("2026-01-01", periods=7, freq="1h", tz="UTC")
    level = pd.Series([2.0, 2.4, 2.6, 3.2, 2.9, 2.6, 2.0], index=idx)
    out = inundation.flood_timing(spill, z, level)

    # Vorland (2,5 m) nass ab 02:00 bis 05:00, 4 Schritte a 1 h
    assert out["onset"][0, 15] == np.datetime64("2026-01-01T02:00")
    assert out["end"][0, 15] == np.datetime64("2026-01-01T05:00")
    assert out["hours_wet"][0, 15] == 4.0
    np.testing.assert_allclose(out["max_depth"][0, 15], 0.7)
    assert out["residual_depth"][0, 15] == 0.0
    # Senke (2,0 m) erst mit Deichueberstroemung um 03:00, Tiefe 1,2 m; danach
    # bleibt sie bis zur Deichkrone (1,0 m) gefuellt bis zum Reihenende 07:00
    assert out["onset"][0, 25] == np.datetime64("2026-01-01T03:00")
    assert out["inflow_end"][0, 25] == np.datetime64("2026-01-01T04:00")
    assert out["end"][0, 25] == np.datetime64("2026-01-01T07:00")
    assert out["hours_wet"][0, 25] == 4.0
    np.testing.assert_allclose(out["max_depth"][0, 25], 1.2)
    np.testing.assert_allclose(out["residual_depth"][0, 25], 1.0)
    # Hinterland bleibt trocken, obwohl es tiefer liegt
    assert np.isnat(out["onset"][0, 40])
    assert np.isnan(out["hours_wet"][0, 40])


def test_pond_drains_with_rate():
    z = terrain()
    spill = inundation.spill_elevation(z, inundation.river_mask(z))
    idx = pd.date_range("2026-01-01", periods=7, freq="1h", tz="UTC")
    level = pd.Series([2.0, 2.4, 2.6, 3.2, 2.9, 2.6, 2.0], index=idx)
    out = inundation.flood_timing(spill, z, level, drain_m_per_h=0.5)
    # 1,0 m Stauwasser / 0,5 m/h = 2 h nach Kontaktende 04:00
    assert out["end"][0, 25] == np.datetime64("2026-01-01T06:00")
    assert out["hours_wet"][0, 25] == 3.0
    assert out["residual_depth"][0, 25] == 0.0

    at = pd.Timestamp("2026-01-01T05:00", tz="UTC")
    d0 = inundation.depth_at(spill, z, level, at)
    np.testing.assert_allclose(d0[0, 15], 0.1)  # Vorland folgt dem Strom
    np.testing.assert_allclose(d0[0, 25], 1.0)  # Senke bis zur Deichkrone voll
    assert np.isnan(d0[0, 40])
    d1 = inundation.depth_at(spill, z, level, at, drain_m_per_h=0.5)
    # 1 h Ablauf seit 04:00 -> 2,5 m, aber nicht unter Strom (2,6 m, Siel zu)
    np.testing.assert_allclose(d1[0, 25], 0.6)
    late = pd.Timestamp("2026-01-01T06:00", tz="UTC")
    assert np.isnan(inundation.depth_at(spill, z, level, late)[0, 15])
    assert np.isnan(inundation.depth_at(spill, z, level, late, 0.5)[0, 25])


def test_higher_ground_floods_later():
    z = np.tile(np.linspace(2.0, 4.0, 21), (3, 1))
    z = np.hstack([np.full((3, 2), np.nan), z])
    spill = inundation.spill_elevation(z, inundation.river_mask(z))
    idx = pd.date_range("2026-01-01", periods=61, freq="5min", tz="UTC")
    level = pd.Series(np.linspace(1.5, 4.5, 61), index=idx)  # 0,6 m/h Anstieg
    onset = inundation.flood_timing(spill, z, level)["onset"][1, 2:]
    minutes = (onset - onset[0]) / np.timedelta64(1, "m")
    # 0,1 m hoeher -> 10 min spaeter bei 0,6 m/h
    np.testing.assert_allclose(np.diff(minutes), 10.0)


def test_water_fill_mask_and_tile_names():
    rng = np.random.default_rng(0)
    z = 2.0 + rng.random((200, 200)).astype("float32") * 0.01 + 0.001
    z[:, :100] = 2.0  # Platzhalter-Wasserflaeche
    z[5, 150] = 3.0  # einzelner ganzzahliger Gelaendewert bleibt
    m = inundation.water_fill_mask(z, min_cells=1000)
    assert m[:, :100].all() and not m[:, 100:].any()

    names = inundation.tile_names((572400.0, 5919900.0, 574800.0, 5922200.0))
    assert "dgm1_32_572_5919_1_hh_2022.tif" in names
    assert "dgm1_32_574_5922_1_hh_2022.tif" in names
    assert len(names) == 3 * 4


def test_cm_pnp_to_m_nhn():
    s = pd.Series([834.0])
    np.testing.assert_allclose(inundation.cm_pnp_to_m_nhn(s, -5.098), 3.242)


# --- Bodenspeicher (Versickerung beim Auflauf) ---------------------------------


def ramp(z0=2.4, rate=0.1, hours=3.0):
    """Linear steigender Wasserstand (m NHN) in 5-min-Schritten."""
    idx = pd.date_range(
        "2026-01-01", periods=int(hours * 12) + 1, freq="5min", tz="UTC"
    )
    hrs = (idx - idx[0]).total_seconds().to_numpy() / 3600.0
    return pd.Series(z0 + rate * hrs, index=idx)


def sand(gw=0.0) -> "inundation.Soil":
    """Feste Testparameter (unabhaengig von den config-Defaults)."""
    return inundation.Soil(gw, porosity=0.3, kf_m_per_h=0.05, suction_m=0.06)


def strip(height=2.5) -> tuple[np.ndarray, np.ndarray]:
    z = np.hstack([np.full((3, 2), np.nan), np.full((3, 5), height)])
    return z, inundation.spill_elevation(z, inundation.river_mask(z))


def test_soil_default_off_is_unchanged():
    z, spill = strip()
    out = inundation.flood_timing(spill, z, ramp())
    assert not out["soaked"].any()
    assert out["onset"][0, 3] == np.datetime64("2026-01-01T01:00")


def test_soil_slow_rise_delays_onset():
    # 0,1 m/h Anstieg, kf 5 cm/h: Wasser steht, wenn 0,1*t >= S*sqrt(t) + 0,05*t,
    # S = sqrt(2*0,05*0,06*0,3) -> t ~ 0,72 h -> erster 5-min-Schritt 01:45
    z, spill = strip()
    soil = sand()
    level = ramp()
    out = inundation.flood_timing(spill, z, level, soil=soil)
    assert out["onset"][0, 3] == np.datetime64("2026-01-01T01:45")
    np.testing.assert_allclose(out["hours_wet"][0, 3], 2.0 + 1 / 12 - 0.75)
    at = pd.Timestamp("2026-01-01T01:30", tz="UTC")
    assert np.isnan(inundation.depth_at(spill, z, level, at, soil=soil)[0, 3])
    at = pd.Timestamp("2026-01-01T02:00", tz="UTC")
    d = inundation.depth_at(spill, z, level, at, soil=soil)[0, 3]
    np.testing.assert_allclose(d, 0.1)  # danach speist der Strom nach


def test_soil_fast_rise_hardly_delays():
    z, spill = strip()
    soil = sand()
    level = ramp(z0=2.0, rate=0.6, hours=1.5)  # Sturmflut-Anstieg 0,6 m/h
    bare = inundation.flood_timing(spill, z, level)["onset"][0, 3]
    wet = inundation.flood_timing(spill, z, level, soil=soil)["onset"][0, 3]
    assert np.timedelta64(0, "m") <= wet - bare <= np.timedelta64(5, "m")


def test_soil_thin_sheet_soaks_away():
    z, spill = strip()
    idx = pd.date_range("2026-01-01", periods=13, freq="5min", tz="UTC")
    tri = 2.53 - 0.06 * np.abs(np.arange(13) - 6) / 6  # Scheitel 3 cm ueber Gelaende
    level = pd.Series(tri, index=idx)
    out = inundation.flood_timing(spill, z, level, soil=sand())
    assert out["soaked"][0, 3]
    assert np.isnat(out["onset"][0, 3]) and np.isnan(out["hours_wet"][0, 3])
    assert not np.isnat(inundation.flood_timing(spill, z, level)["onset"][0, 3])


def test_soil_below_groundwater_no_delay():
    z, spill = strip()
    level = ramp()
    soil = sand(3.0)  # Boden schon gesaettigt
    out = inundation.flood_timing(spill, z, level, soil=soil)
    assert out["onset"][0, 3] == inundation.flood_timing(spill, z, level)["onset"][0, 3]
    np.testing.assert_allclose(soil.storage(np.array([2.5, 3.5, 9.0])), [0, 0.15, 0.6])


def test_groundwater_from_level():
    idx = pd.date_range("2026-01-01", periods=5 * 24, freq="1h", tz="UTC")
    level = pd.Series(np.where(idx < idx[48], 5.0, 1.0), index=idx)
    gw = inundation.groundwater_from_level(level, idx[-1], days=2.0)
    np.testing.assert_allclose(gw, 1.0)


def test_soil_defaults_from_profile():
    from wasserstand_overwerder import config

    # Narbe (Ah) ueber Sand in Reihe: zwischen beiden, nahe am Sand
    kf = config.SOIL_KF_M_PER_H
    assert config.SOIL_KF_TOP_M_PER_H < kf < config.SOIL_KF_SAND_M_PER_H
    np.testing.assert_allclose(kf, 0.1344, atol=1e-4)
    np.testing.assert_allclose(config.SOIL_POROSITY, 0.313)
    soil = inundation.Soil(groundwater_m_nhn=1.0)
    assert soil.kf_m_per_h == kf and soil.porosity == config.SOIL_POROSITY
