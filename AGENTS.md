# AGENTS.md

Wasserstandsvorhersage für **Overwerder** (Tideelbe, km 605,3): BSH-Vorhersagen
der Pegel Zollenspieker (stromauf) und St. Pauli (stromab) werden zeitversetzt
gewichtet interpoliert und am Messpegel Over kalibriert. CLIs liegen in
`scripts/`, Logik in `wasserstand_overwerder/`, das statische
React-Frontend in `web/`. `deploy.yml` erzeugt mehrmals täglich `data.json`,
gleicht die Alarm-Issues ab, archiviert die Vorhersage und deployt nach GitHub Pages.

## Prüfen vor dem Commit

```bash
uv run pytest && uv run ruff check . && uv run ruff format --check .
cd web && npm run build      # bei Änderungen unter web/ (Typecheck + Vite)
```

Tests bleiben netzfrei. `gdi.bsh.de` und `pegelonline.wsv.de` sind in
Remote-Sandboxes oft blockiert; `uv run python scripts/export_web.py --demo --out web/public`
erzeugt eine synthetische `data.json` (mit `--demo-surge-cm 220` als Sturmflut).

## Fehler, die still falsche Ergebnisse liefern

- **Einheiten:** intern immer cm über PNP und tz-aware UTC; Ausgabe zusätzlich in
  Europe/Berlin. Neue Quellen zuerst normieren.
- **Zwei PNP-Werte:** Allgemein gilt PNP = NHN − 5,00 m, für Gelände und Karte aber
  `config.OVER_PNP_NHN_M` (−5,098 m).
- **Sturmflut-Schwellen gelten am Pegel St. Pauli**, nicht an Over. Neue Schwellen
  über `sturmflut.align_to_stpauli` übersetzen, nicht ans Over-MThw hängen.
- **Tide-Richtung:** Die Welle läuft stromauf, Elbe-km wächst stromab. Vorzeichen in
  `model.interpolate` nicht „vereinfachen“.
- **Messlücken** bleiben NaN (`max_gap_minutes`), sonst fittet die Kalibrierung
  gegen eine erfundene Gerade.

## Schreibt nach außen

Nur auf ausdrücklichen Auftrag ausführen:

- `alert_issues.py` ohne `--dry-run` legt echte GitHub-Issues an und taggt Personen.
- `build_history.py --hf-repo` ersetzt das ganze Hugging-Face-Dataset;
  `update_history.py` ersetzt die jüngsten Jahre.
- `archive_forecast.py` lädt einen Lauf ins öffentliche Vorhersage-Archiv.

## Vor der Arbeit lesen

| Thema | Datei |
|---|---|
| Fallstricke zu Modell, BSH, Archiv/HF, Alarm, Gelände/Gebäude, Vereine der Karte | Abschnitt in `AGENT_LEARNINGS.md` |
| Frontend | `web/AGENTS.md` |
| Interpolationsmodell; Grenzen bei Sturmflut | `PLAN_MWP.md`; `docs/CAVEAT.md` |
| Schwellen, Ausrichtung Over ↔ St. Pauli | `docs/STURMFLUT_EDA.md` |
| Überflutungskarte, Boden, Gebäude, Asset neu erzeugen | `docs/INUNDATION.md` |
| Nach einer Sturmflut: letzte 5 und Top 10 aktualisieren | `.claude/skills/update-sturmfluten/SKILL.md` |
| Erklärseiten (`web/public/explainer/*.html` sind generiert) | `docs/explainer/README.md` |

Aufrufe und Optionen der CLIs: `--help` bzw. Docstring am Dateianfang.

## Konventionen

- Doku und CLI-Ausgaben auf Deutsch, Bezeichner im Code auf Englisch.
- Korrekturen und Überraschungen kommen in den passenden Abschnitt von
  `AGENT_LEARNINGS.md` (statt `tasks/lessons.md`).
