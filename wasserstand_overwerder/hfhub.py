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
  - config_name: default
    data_files: "year=*/*.parquet"
---

# Archivierte Wasserstandsvorhersagen Overwerder

Nicht amtlich. Quellcode: [{GITHUB_REPO_URL}]({GITHUB_REPO_URL})

Etwa alle 6 h ein Lauf mit der BSH-Kurvenvorhersage fuer `zollenspieker`,
`st_pauli` und `dove_elbe` (Quelle: BSH, CC BY 4.0) und der Vorhersage
`overwerder`, interpoliert aus `zollenspieker` und `st_pauli`.

| Spalte | Bedeutung |
|--------|-----------|
| `issued_at` | Zeitpunkt des Abrufs (UTC), nicht der BSH-Modelllauf |
| `time` | Vorhersagezeitpunkt (UTC), alle 10 min |
| `station` | `overwerder`, `zollenspieker`, `st_pauli`, `dove_elbe` (Einfahrt) |
| `w_cm_pnp` | Wasserstand in cm ueber PNP |
"""


def upload_forecast(
    file: str | Path, path_in_repo: str, repo_id: str = FORECAST_HF_REPO
) -> bool:
    """Einen Vorhersagelauf ablegen; False, wenn ``path_in_repo`` schon existiert.

    Legt Dataset und Dataset-Card beim ersten Mal an. Auth ueber ``HF_TOKEN``.
    """
    from huggingface_hub import HfApi  # optionale Abhaengigkeit

    api = HfApi()
    if api.file_exists(repo_id, path_in_repo, repo_type="dataset"):
        return False
    if not api.file_exists(repo_id, _DATASET_CARD, repo_type="dataset"):
        api.create_repo(repo_id, repo_type="dataset", exist_ok=True)
        api.upload_file(
            path_or_fileobj=forecast_card().encode(),
            path_in_repo=_DATASET_CARD,
            repo_id=repo_id,
            repo_type="dataset",
        )
    api.upload_file(
        path_or_fileobj=str(file),
        path_in_repo=path_in_repo,
        repo_id=repo_id,
        repo_type="dataset",
        commit_message=f"Vorhersage {path_in_repo}",
    )
    return True
