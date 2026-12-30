"""Vorhersage-Archiv: Tabelle, Dateipfad und Scheitelfehler (netzwerkfrei)."""

import numpy as np
import pandas as pd
import pytest

from wasserstand_overwerder import fcarchive, hfhub

M2_H = 12.42
T0 = pd.Timestamp("2026-06-01", tz="UTC")


def tide(offset_cm: float = 0.0) -> pd.Series:
    idx = pd.date_range(T0, periods=8 * 24 * 60, freq="1min")
    hours = (idx - T0).total_seconds() / 3600
    return pd.Series(600 + 150 * np.cos(2 * np.pi * hours / M2_H) + offset_cm, idx)


def test_forecast_frame_only_future_every_10_min():
    issued = T0 + pd.Timedelta(hours=5, minutes=3)
    df = fcarchive.forecast_frame({"overwerder": tide(), "st_pauli": tide(5)}, issued)
    assert list(df.columns) == fcarchive.COLUMNS
    assert set(df["station"]) == {"overwerder", "st_pauli"}
    assert df["time"].min() == T0 + pd.Timedelta(hours=5, minutes=10)
    assert (df["time"].dt.minute % 10 == 0).all()
    row = df[df["station"] == "overwerder"].iloc[0]
    assert row["w_cm_pnp"] == round(tide()[row["time"]], 1)  # Wert, kein Mittel


def test_slot_path_groups_six_hours():
    first = fcarchive.slot_path(pd.Timestamp("2026-12-31 18:20", tz="UTC"))
    assert first == "year=2026/2026-12-31T18Z.parquet"
    assert fcarchive.slot_path(pd.Timestamp("2026-12-31 23:59", tz="UTC")) == first
    # 00:30 MEZ gehoert noch ins UTC-Vorjahr
    berlin = pd.Timestamp("2027-01-01 00:30", tz="Europe/Berlin")
    assert fcarchive.slot_path(berlin) == first


def test_peak_errors_by_lead():
    issued = T0 + pd.Timedelta(hours=2)
    archive = fcarchive.forecast_frame({"overwerder": tide(-7)}, issued)
    errors = fcarchive.peak_errors(archive, tide(), "overwerder")
    assert errors["error_cm"].to_numpy() == pytest.approx(-7, abs=0.3)
    assert errors["lead_h"].iloc[0] == pytest.approx(M2_H - 2, abs=0.1)
    table = fcarchive.summarize(errors)
    assert table["n"].sum() == len(errors)
    assert table["bias"].to_numpy() == pytest.approx(-7, abs=0.3)


def test_upload_forecast_skips_existing(monkeypatch):
    hub = pytest.importorskip("huggingface_hub")
    files, calls = {"README.md"}, []

    class Api:
        def file_exists(self, repo_id, filename, repo_type):
            return filename in files

        def upload_file(self, path_in_repo, **kw):
            calls.append(path_in_repo)
            files.add(path_in_repo)

    monkeypatch.setattr(hub, "HfApi", Api)
    assert hfhub.upload_forecast("x.parquet", "year=2026/a.parquet")
    assert not hfhub.upload_forecast("x.parquet", "year=2026/a.parquet")
    assert calls == ["year=2026/a.parquet"]
