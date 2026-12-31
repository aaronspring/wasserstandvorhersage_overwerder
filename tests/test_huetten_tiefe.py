"""Netzfreie Tests fuer huetten_tiefe.py."""

import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import huetten_tiefe as ht

HUTS = pd.DataFrame(
    {"base_m": [3.0, 3.0, 3.5], "spill_m": [3.0, 3.4, 3.4]}, index=["a", "b", "c"]
)


def test_depth_waits_for_spill():
    # 820 cm bei PNP -5 m = 3,20 m NHN: b liegt tiefer, ist aber noch geschuetzt.
    assert ht.depth_cm(HUTS, 820, -5.0).tolist() == [20, 0, 0]
    assert ht.depth_cm(HUTS, 860, -5.0).tolist() == [60, 60, 10]


def test_table_onset_and_floor():
    t = ht.build_table(HUTS, -5.0, [860], pd.Series({"a": 70.0}))
    assert t["nass_ab_cm"].to_dict() == {"a": 800, "b": 840, "c": 850}
    assert t.loc["a", "fussboden_860"] == -10
    assert pd.isna(t.loc["b", "fussboden_860"])


def test_floor_stays_dry_behind_spill():
    # 3,20 m NHN liegt ueber dem Fussboden von b (3,10 m), aber unter der Schwelle.
    t = ht.build_table(HUTS, -5.0, [820], pd.Series({"a": 10.0, "b": 10.0, "c": 10.0}))
    assert t["fussboden_820"].to_dict() == {"a": 10, "b": -10, "c": -40}


def test_unknown_parzelle_is_rejected(tmp_path):
    p = tmp_path / "f.csv"
    p.write_text("parzelle,fussboden_cm\n999,30\n")
    with pytest.raises(SystemExit, match="999"):
        ht.load_floors(p, HUTS)


def test_asset_is_readable():
    huts, zero = ht.load_huts()
    assert len(huts) > 30 and huts.index.is_unique and -6 < zero < -4
