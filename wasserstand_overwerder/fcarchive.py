"""Vorhersage-Archiv: Vorhersagen festhalten und spaeter an Messungen pruefen.

Die BSH-API haelt keine alten Laeufe vor. Ohne Archiv laesst sich der Fehler je
Vorlaufzeit nicht bestimmen. Gespeichert wird nur, was sich spaeter nicht mehr
beschaffen laesst; Fehlermasse entstehen beim Auswerten. Netzfrei; Upload und
Download macht ``hfhub``.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .model import Params
from .sturmflut import tidal_highs

COLUMNS = ["issued_at", "time", "station", "w_cm_pnp"]
# Vorhergesagter Scheitel: Maximum im Fenster um das gemessene Hochwasser. Eine
# halbe Tide sind 6,2 h, das Nachbar-Hochwasser liegt also sicher ausserhalb.
PEAK_WINDOW = pd.Timedelta(hours=3)
# Groessere Messluecken im Fenster: das gemessene Hochwasser ist nicht belegt.
PEAK_MAX_GAP = pd.Timedelta(minutes=30)
# Obergrenzen der Vorlaufzeit-Klassen in Stunden, die letzte nach oben offen.
LEAD_BINS_H = (6, 12, 24, 48, 72, 96, np.inf)


def forecast_frame(series: dict[str, pd.Series], issued_at: pd.Timestamp):
    """Vorhersageteil (ab ``issued_at``) aller Reihen, alle 10 min, tidy-long."""
    parts = []
    for station, s in series.items():
        s = s.sort_index().resample("10min").first().dropna()
        s = s[s.index >= issued_at]
        parts.append(
            pd.DataFrame(
                {
                    "issued_at": issued_at,
                    "time": s.index,
                    "station": station,
                    "w_cm_pnp": s.round(1).to_numpy(),
                }
            )
        )
    return pd.concat(parts, ignore_index=True)[COLUMNS]


def run_frame(
    issued_at: pd.Timestamp,
    params: Params,
    target: pd.Series,
    up: pd.Series,
    down: pd.Series,
    git_sha: str | None = None,
) -> pd.DataFrame:
    """Eine Zeile zum Lauf: Parameter, abgezogener Bias (NaN = keiner), Herkunft.

    Bias aus ``target.attrs`` (``model.correct_bias``), BSH-Zeit aus ``up``/``down``.
    """

    def run_at(s: pd.Series) -> pd.Timestamp:
        return pd.to_datetime(s.attrs.get("bsh_run_at"), utc=True)

    a_up, a_down = params.weights()
    row = {
        "issued_at": issued_at,
        "bsh_zollenspieker_at": run_at(up),
        "bsh_st_pauli_at": run_at(down),
        "tau_minutes": float(params.tau_minutes),
        "a_up": a_up,
        "a_down": a_down,
        "offset_cm": float(params.offset_cm),
        "bias_hw_cm": float(target.attrs.get("bias_hw_cm", np.nan)),
        "bias_lw_cm": float(target.attrs.get("bias_lw_cm", np.nan)),
        "git_sha": git_sha,
    }
    # Feste Typen, sonst wechselt das Parquet-Schema, sobald ein Feld leer ist.
    df = pd.DataFrame([row]).astype({"git_sha": "string"})
    for col in ("issued_at", "bsh_zollenspieker_at", "bsh_st_pauli_at"):
        df[col] = pd.to_datetime(df[col], utc=True).astype("datetime64[us, UTC]")
    return df


def _write(root: str | Path, table: str, name: str, df: pd.DataFrame) -> Path:
    """``root/table/year=YYYY/name.parquet``; ``name`` beginnt mit dem Jahr."""
    path = Path(root) / table / f"year={name[:4]}" / f"{name}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def write_run(root: str | Path, forecasts: pd.DataFrame, run: pd.DataFrame) -> None:
    """Vorhersage und Lauf-Zeile als je eine Datei ablegen, benannt nach Abruf (UTC)."""
    issued = run["issued_at"].iloc[0].tz_convert("UTC")
    name = f"{issued:%Y-%m-%dT%H%M%SZ}"
    _write(root, "forecasts", name, forecasts)
    _write(root, "runs", name, run)


def write_observation_days(root: str | Path, obs: pd.Series, station: str) -> int:
    """Messung als eine Datei je vollstaendig abgefragtem UTC-Tag; Anzahl Tage.

    Der angeschnittene erste und der laufende Tag fehlen: sie wuerden eine schon
    vollstaendige Datei ueberschreiben bzw. kommen mit einem spaeteren Lauf.
    """
    days = 0
    first, last = obs.index[0].ceil("D"), obs.index[-1].floor("D")
    s = obs[(obs.index >= first) & (obs.index < last)]
    for day, part in s.groupby(s.index.floor("D")):
        frame = pd.DataFrame(
            {
                "time": part.index,
                "station": station,
                "w_cm_pnp": part.astype(float).to_numpy(),
            }
        )
        _write(root, "observations", f"{day:%Y-%m-%d}_{station}", frame)
        days += 1
    return days


def observed_highs(obs: pd.Series) -> pd.Series:
    """Gemessene Tidehochwasser, deren Fenster lueckenlos gemessen ist.

    Am Rand der Reihe und an Luecken meldet ``tidal_highs`` auch Punkte auf der
    Flanke als Scheitel; die wuerden als grosser Vorhersagefehler zaehlen.
    """
    obs = obs.dropna().sort_index()
    t = obs.index
    highs = tidal_highs(obs)

    def covered(peak: pd.Timestamp) -> bool:
        lo, hi = peak - PEAK_WINDOW, peak + PEAK_WINDOW
        if lo < t[0] or hi > t[-1]:
            return False
        inside = t[(t >= lo) & (t <= hi)]
        edges = pd.DatetimeIndex([lo, *inside, hi])
        return edges.to_series().diff().max() <= PEAK_MAX_GAP

    return highs[[covered(p) for p in highs.index]]


def peak_errors(archive: pd.DataFrame, obs: pd.Series, station: str) -> pd.DataFrame:
    """Fehler je gemessenem Tidehochwasser und Vorhersagelauf.

    ``error_cm`` = Vorhersage - Messung der Scheitelhoehe, ``lead_h`` = Abstand
    vom Lauf zum gemessenen Scheitel. Laeufe, die das Fenster um den Scheitel
    nicht ganz abdecken, fehlen; die kuerzeste Vorlaufzeit ist daher 3 h.
    """
    highs = observed_highs(obs)
    rows = []
    runs = archive[archive["station"] == station].groupby("issued_at")
    for issued, run in runs:
        fc = run.set_index("time")["w_cm_pnp"].sort_index()
        in_run = (highs.index - PEAK_WINDOW >= fc.index[0]) & (
            highs.index + PEAK_WINDOW <= fc.index[-1]
        )
        for t, cm in highs[in_run].items():
            peak = fc[t - PEAK_WINDOW : t + PEAK_WINDOW].max()
            lead = (t - issued).total_seconds() / 3600
            rows.append((issued, t, lead, peak - cm))
    return pd.DataFrame(rows, columns=["issued_at", "time", "lead_h", "error_cm"])


def curve_errors(archive: pd.DataFrame, obs: pd.Series, station: str) -> pd.DataFrame:
    """Fehler der ganzen Kurve: jeder 10-min-Wert mit gleichzeitiger Messung."""
    runs = archive.loc[archive["station"] == station, ["issued_at", "time", "w_cm_pnp"]]
    measured = runs["time"].map(obs)
    out = runs[["issued_at", "time"]].assign(
        lead_h=(runs["time"] - runs["issued_at"]).dt.total_seconds() / 3600,
        error_cm=runs["w_cm_pnp"] - measured,
    )
    return out.dropna(subset="error_cm").reset_index(drop=True)


def summarize(errors: pd.DataFrame, monthly: bool = False) -> pd.DataFrame:
    """Anzahl, Bias, MAE und RMSE je Vorlaufzeit-Klasse, auf Wunsch je Monat (UTC)."""
    keys = [pd.cut(errors["lead_h"], [0, *LEAD_BINS_H], right=False)]
    if monthly:
        keys.append(errors["time"].dt.strftime("%Y-%m").rename("month"))
    return (
        errors.groupby(keys, observed=True)["error_cm"]
        .agg(
            n="size",
            bias="mean",
            mae=lambda e: e.abs().mean(),
            rmse=lambda e: np.sqrt((e**2).mean()),
        )
        .round(1)
    )
