"""Vorhersage-Archiv: Tabellen, Dateien und Fehlermasse (netzwerkfrei)."""

import numpy as np
import pandas as pd
import pytest

from wasserstand_overwerder import fcarchive, hfhub
from wasserstand_overwerder.model import Params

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


def test_run_roundtrip_keeps_schema_when_fields_are_empty(tmp_path):
    up = tide()
    up.attrs["bsh_run_at"] = "2026-06-01T04:19:22+00:00"
    target = tide()
    target.attrs.update(bias_hw_cm=-3.5, bias_lw_cm=7.0)
    known = fcarchive.run_frame(T0, Params(offset_cm=2), target, up, up, "abc")
    empty = fcarchive.run_frame(
        T0 + pd.Timedelta(days=214), Params(), tide(), tide(), tide()
    )
    for run in (known, empty):
        fc = fcarchive.forecast_frame({"overwerder": tide()}, run["issued_at"][0])
        fcarchive.write_run(tmp_path, fc, run)
    names = {p.relative_to(tmp_path).as_posix() for p in tmp_path.glob("runs/*/*")}
    assert names == {
        "runs/year=2026/2026-06-01T000000Z.parquet",
        "runs/year=2027/2027-01-01T000000Z.parquet",
    }
    back = pd.read_parquet(tmp_path / "runs").sort_values("issued_at")
    assert back["bias_hw_cm"].iloc[0] == -3.5 and back["bias_lw_cm"].iloc[0] == 7
    assert back[["bias_hw_cm", "bias_lw_cm"]].iloc[1].isna().all()
    assert back["bsh_st_pauli_at"].iloc[0] == pd.Timestamp("2026-06-01T04:19:22Z")
    assert back["a_up"].iloc[0] + back["a_down"].iloc[0] == pytest.approx(1)


def test_observation_days_only_complete(tmp_path):
    obs = tide()[T0 + pd.Timedelta(hours=5) : T0 + pd.Timedelta(days=3, hours=2)]
    assert fcarchive.write_observation_days(tmp_path, obs, "st_pauli") == 2
    files = sorted(tmp_path.glob("observations/year=2026/*.parquet"))
    assert [f.stem for f in files] == ["2026-06-02_st_pauli", "2026-06-03_st_pauli"]
    assert all(len(pd.read_parquet(f)) == 24 * 60 for f in files)


def test_peak_errors_by_lead():
    issued = T0 + pd.Timedelta(hours=2)
    archive = fcarchive.forecast_frame({"overwerder": tide(-7)}, issued)
    errors = fcarchive.peak_errors(archive, tide(), "overwerder")
    assert errors["error_cm"].to_numpy() == pytest.approx(-7, abs=0.3)
    assert errors["lead_h"].iloc[0] == pytest.approx(M2_H - 2, abs=0.1)
    table = fcarchive.summarize(errors)
    assert table["n"].sum() == len(errors)
    assert table["bias"].to_numpy() == pytest.approx(-7, abs=0.3)


def test_peak_needs_measured_window():
    # Pegelausfall ueber einem Hochwasser und Reihenende auf der Flutflanke:
    # beides darf keinen Scheitel ergeben.
    rng = np.random.default_rng(0)
    obs = (tide() + rng.normal(0, 2, 8 * 24 * 60)).round()
    crest = T0 + pd.Timedelta(hours=2 * M2_H)
    gap = abs(obs.index - crest) < pd.Timedelta(hours=2)
    obs = obs[~gap][: T0 + pd.Timedelta(hours=5 * M2_H - 1.5)]
    highs = fcarchive.observed_highs(obs)
    hours = (highs.index - T0).total_seconds() / 3600 / M2_H
    assert hours.to_numpy() == pytest.approx([1, 3, 4], abs=0.1)


def test_curve_errors_and_monthly():
    issued = T0 + pd.Timedelta(hours=2)
    archive = fcarchive.forecast_frame({"overwerder": tide(4)}, issued)
    obs = tide()[: T0 + pd.Timedelta(days=1)]
    errors = fcarchive.curve_errors(archive, obs, "overwerder")
    assert len(errors) == 22 * 6 + 1  # 2 bis 24 Uhr, beide Enden
    table = fcarchive.summarize(errors, monthly=True)
    assert set(table.index.get_level_values("month")) == {"2026-06"}
    assert table["rmse"].to_numpy() == pytest.approx(4, abs=0.1)
    assert table["n"].sum() == len(errors)  # auch Vorlaufzeit 0 zaehlt


def test_upload_creates_repo_once(monkeypatch, tmp_path):
    hub = pytest.importorskip("huggingface_hub")
    repos, uploads = set(), []

    class Api:
        def repo_exists(self, repo_id, repo_type):
            return repo_id in repos

        def create_repo(self, repo_id, repo_type, exist_ok):
            repos.add(repo_id)

        def upload_folder(self, folder_path, **kw):
            assert "delete_patterns" not in kw
            uploads.append(folder_path)

    monkeypatch.setattr(hub, "HfApi", Api)
    hfhub.upload_forecast_archive(tmp_path, "x", repo_id="a/b")
    hfhub.upload_forecast_archive(tmp_path, "x", repo_id="a/b")
    assert repos == {"a/b"}
    assert len(uploads) == 2
    assert "config_name: runs" in (tmp_path / "README.md").read_text()
