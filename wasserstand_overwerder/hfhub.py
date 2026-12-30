"""Upload des Parquet-Archivs zu einem Hugging-Face-Dataset-Repo.

``huggingface_hub`` ist eine optionale Abhaengigkeit (Gruppe ``hf`` in
``pyproject.toml``) und wird erst beim Aufruf importiert. Authentifizierung ueber
das Argument ``token`` oder die Umgebungsvariable ``HF_TOKEN`` (bzw. einen zuvor
per ``huggingface-cli login`` hinterlegten Token).
"""

from __future__ import annotations

import os
from pathlib import Path

from .config import FORECAST_HF_REPO, GITHUB_REPO_URL, PEGELONLINE_HF_REPO

# Dateien, die zusaetzlich zu den year=YYYY/-Partitionen ins Repo gehoeren.
_DATASET_CARD = "README.md"


def _upload_patterns(replace_years: list[int] | None) -> tuple[list[str], list[str]]:
    """(allow_patterns, delete_patterns) fuer upload_folder bestimmen.

    ``replace_years=None`` -> voller Spiegel (Glob ``year=*``). Sonst nur die
    genannten Jahres-Partitionen ersetzen, uebrige unberuehrt lassen
    (inkrementelles Update). ``delete_patterns`` entfernt die alten Fragmente im
    selben Commit, sodass keine Duplikate entstehen.
    """
    globs = (
        ["year=*/*.parquet"]
        if replace_years is None
        else [f"year={y}/*.parquet" for y in sorted(set(replace_years))]
    )
    return globs + [_DATASET_CARD], globs


def dataset_card(repo_id: str, stations: list[str]) -> str:
    """Minimaler Dataset-Card-Text (YAML-Front-Matter + Beschreibung)."""
    station_list = ", ".join(stations)
    return f"""---
license: cc-by-4.0
language:
  - de
tags:
  - hydrology
  - tide
  - elbe
  - water-level
  - germany
pretty_name: Tideelbe-Pegel (minuetlich, cm ueber PNP)
configs:
  - config_name: default
    data_files: "year=*/*.parquet"
---

# Tideelbe-Pegel Overwerder (minuetliche Wasserstaende)

**Quellcode & Pipeline:** [{GITHUB_REPO_URL}]({GITHUB_REPO_URL})

Minuetliche Rohdaten des Wasserstands **W in cm ueber PNP** fuer die
Tideelbe-Pegel **{station_list}**, seit 2000-01-01.

Quelle: PEGELONLINE-Langzeitarchiv der WSV
(<https://www.pegelonline.wsv.de>), "Download langfristiger Wasserstaende
(Rohdaten) ab dem 1.1.2000". Ungeprueft Rohdaten (koennen Ausreisser/Luecken
enthalten). Lizenz: DL-DE->Zero-2.0 / CC BY 4.0.

## Schema

| Spalte | Typ | Bedeutung |
|--------|-----|-----------|
| `time` | timestamp (UTC) | Messzeitpunkt, tz-aware UTC |
| `station` | string | Pegel-Schluessel ({station_list}) |
| `w_cm_pnp` | int | Wasserstand in cm ueber PNP |
| `year` | int | UTC-Jahr (Hive-Partition `year=YYYY/`) |

Partitionierung jaehrlich (`year=YYYY/`), Kompression zstd.

## Laden

```python
import pandas as pd

# einzelnes Jahr (laedt nur diese Partition)
df = pd.read_parquet("hf://datasets/{repo_id}/year=2015")

# gesamtes Archiv
df = pd.read_parquet("hf://datasets/{repo_id}")
```

## Aktualisierung

Erzeugt und aktualisiert von der Pipeline im GitHub-Repo
[aaronspring/wasserstandvorhersage_overwerder]({GITHUB_REPO_URL})
(`build_history.py` fuer den vollen Backfill, `update_history.py` fuer das
monatliche inkrementelle Update).
"""


def upload_dataset(
    local_dir: str | Path,
    repo_id: str = PEGELONLINE_HF_REPO,
    token: str | None = None,
    stations: list[str] | None = None,
    private: bool = False,
    commit_message: str = "Update Pegel-Archiv",
    replace_years: list[int] | None = None,
) -> str:
    """Lokales Parquet-Dataset zu einem HF-Dataset-Repo hochladen.

    Legt das Repo bei Bedarf an und schreibt eine Dataset-Card (README.md).
    ``replace_years=None`` spiegelt das gesamte Dataset (voller Backfill);
    eine Liste von Jahren ersetzt nur diese ``year=YYYY/``-Partitionen und
    laesst die uebrigen unangetastet (inkrementelles Update). Rueckgabe: URL.
    """
    from huggingface_hub import HfApi  # optionale Abhaengigkeit

    token = token or os.environ.get("HF_TOKEN")
    api = HfApi(token=token)
    api.create_repo(repo_id, repo_type="dataset", private=private, exist_ok=True)

    local = Path(local_dir)
    card = local / _DATASET_CARD
    card.write_text(
        dataset_card(repo_id, stations or ["over", "zollenspieker"]), encoding="utf-8"
    )

    allow, delete = _upload_patterns(replace_years)
    api.upload_folder(
        repo_id=repo_id,
        repo_type="dataset",
        folder_path=str(local),
        allow_patterns=allow,
        delete_patterns=delete,
        commit_message=commit_message,
    )
    return f"https://huggingface.co/datasets/{repo_id}"


def forecast_card() -> str:
    """Dataset-Card des Vorhersage-Archivs."""
    return f"""---
license: cc-by-4.0
language:
  - de
tags:
  - hydrology
  - tide
  - elbe
  - forecast
pretty_name: Wasserstandsvorhersagen Overwerder (Tideelbe)
configs:
  - config_name: forecasts
    data_files: "forecasts/year=*/*.parquet"
    default: true
  - config_name: runs
    data_files: "runs/year=*/*.parquet"
  - config_name: observations
    data_files: "observations/year=*/*.parquet"
---

# Archivierte Wasserstandsvorhersagen Overwerder

Nicht amtlich. Quellcode: [{GITHUB_REPO_URL}]({GITHUB_REPO_URL})

Mehrmals am Tag ein Lauf mit der BSH-Kurvenvorhersage fuer `zollenspieker`,
`st_pauli` und `dove_elbe` (Quelle: BSH, CC BY 4.0) und der Vorhersage
`overwerder`, interpoliert aus `zollenspieker` und `st_pauli`. Die Abstaende
sind unregelmaessig. Zeiten in UTC, Hoehen in cm ueber PNP. Der Anfang der
BSH-Kurven ist an die letzte Messung angeglichen.

**`forecasts`**: ein Wert je Lauf, Station und 10 min

| Spalte | Bedeutung |
|--------|-----------|
| `issued_at` | Zeitpunkt des Abrufs, Schluessel zu `runs` |
| `time` | Vorhersagezeitpunkt |
| `station` | `overwerder`, `zollenspieker`, `st_pauli`, `dove_elbe` (Einfahrt) |
| `w_cm_pnp` | Wasserstand, `overwerder` wie veroeffentlicht (mit Bias-Korrektur) |

**`runs`**: eine Zeile je Lauf

| Spalte | Bedeutung |
|--------|-----------|
| `issued_at` | Zeitpunkt des Abrufs |
| `bsh_zollenspieker_at`, `bsh_st_pauli_at` | `forecast_timestamp` der BSH-Kurve |
| `tau_minutes`, `a_up`, `a_down`, `offset_cm` | Parameter der Interpolation |
| `bias_hw_cm`, `bias_lw_cm` | an Hoch- und Niedrigwasser abgezogener Bias |
| `git_sha` | Stand des Codes |

Zwischen den Scheiteln laeuft der Bias auf 0 aus. Beide Werte gleich: Mittel einer
Tide, von der ganzen Kurve abgezogen. Leer: keine Korrektur.

**`observations`**: Messung an `st_pauli` und `dove_elbe` (PEGELONLINE-Pegel
Schoepfstelle; `time`, `station`, `w_cm_pnp`),
Quelle: PEGELONLINE, ungepruefte Rohdaten. Over und Zollenspieker liegen im Dataset
[{PEGELONLINE_HF_REPO}](https://huggingface.co/datasets/{PEGELONLINE_HF_REPO}).
"""


def upload_forecast_archive(
    folder: str | Path, message: str, repo_id: str = FORECAST_HF_REPO
) -> None:
    """Archiv-Ordner eines Laufs samt Dataset-Card in einem Commit hochladen.

    Legt das Dataset beim ersten Mal an; vorhandene Dateien anderer Laeufe bleiben.
    Auth ueber ``HF_TOKEN``.
    """
    from huggingface_hub import HfApi  # optionale Abhaengigkeit

    api = HfApi()
    if not api.repo_exists(repo_id, repo_type="dataset"):
        api.create_repo(repo_id, repo_type="dataset", exist_ok=True)
    (Path(folder) / _DATASET_CARD).write_text(forecast_card(), encoding="utf-8")
    api.upload_folder(
        repo_id=repo_id,
        repo_type="dataset",
        folder_path=str(folder),
        allow_patterns=["*.parquet", _DATASET_CARD],
        commit_message=message,
    )


def download_dataset(repo_id: str, patterns: list[str]) -> Path:
    """Dateien eines Datasets lokal spiegeln (Cache, nur Neues wird geladen)."""
    from huggingface_hub import snapshot_download  # optionale Abhaengigkeit

    return Path(
        snapshot_download(repo_id, repo_type="dataset", allow_patterns=patterns)
    )
