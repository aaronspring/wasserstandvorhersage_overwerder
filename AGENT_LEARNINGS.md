# AGENT_LEARNINGS.md

Fallstricke nach Thema. Nur den Abschnitt lesen, der zur Aufgabe passt.

**Pflege:** Ein Eintrag nennt Regel und Grund in höchstens drei Zeilen. Aufnehmen,
was Code, Docstrings und `docs/` nicht zeigen. Vorhandene Einträge ändern statt
doppeln, überholte löschen. Was still falsche Ergebnisse liefert und jede Aufgabe
treffen kann, gehört nach `AGENTS.md`.

## Modell und Kalibrierung

- `interpolate` füllt Lücken der BSH-Vorhersage bewusst durchgehend; nur Messungen
  (`calibrate`, `recent_bias_cm`) lassen Lücken > `OBS_MAX_GAP_MINUTES` als NaN.
  Beim Over-Ausfall 1.–3.11.2026 lag der RMSE sonst bei 25 statt 3,7 cm.
- `correct_bias` korrigiert Hoch- und Niedrigwasser getrennt und braucht dafür
  Messungen aller drei Pegel. `BIAS_FADE` nicht verbreitern: Das überkorrigiert die
  Tidemitte (Test in `docs/CAVEAT.md`).
- Rückfall ist das Mittel über `BIAS_WINDOW_H` = 12,42 h (eine M2-Periode). Nicht
  verkürzen: 6 h mitteln nur Flut oder Ebbe und waren schlechter als keine Korrektur.
- Synthetische Tiden brauchen Obertiden (`synthetic_tide` in `tests/test_model.py`);
  bei reinem Sinus ist die Laufzeit `tau` nicht identifizierbar.

## BSH-API

- Collection- und Feldnamen sind undokumentiert, `bsh.py` erkennt sie heuristisch.
  Bei Schema-Änderungen `forecast.py --explore` nutzen und `BSH_STATION_PATTERNS` /
  `BSH_DATUM_OFFSET_CM` in `config.py` anpassen, keine Namen fest verdrahten.

## Pegel-Archiv und Hugging Face

- Die PEGELONLINE-REST-API reicht nur 31 Tage zurück; Älteres kommt aus dem
  Langzeitarchiv (`history.py`).
- St. Pauli ist ein HPA-Pegel und fehlt im Langzeitarchiv (`ArchiveNotAvailable`).
  `build_history.py` holt ihn nur für die letzten 31 Tage per REST; ältere Werte
  gibt es in dieser Quelle nicht.
- Archiv-Zeitstempel stehen in gesetzlicher Zeit mit Sommerzeit, die täglichen
  `down.csv`-Dateien dagegen in Winterzeit.
- Erneutes Schreiben ins lokale Parquet-Archiv hängt an: Überlappende Zeiträume
  erzeugen Duplikate. `update_history.py` umgeht das, indem es ganze Jahre ersetzt.
- `huggingface_hub` ist optional (`uv sync --extra hf`), der Import bleibt lazy.
  Auth über `HF_TOKEN`. Parquet-Daten nicht ins Git-Repo.
- Vorhersage-Archiv (`FORECAST_HF_REPO`): Vorlaufzeit immer aus `issued_at` rechnen.
  GitHub startet den stündlichen Cron real nur 3–4-mal am Tag.
- Das Archiv speichert keine Fehlermaße; `verify_forecast.py` rechnet sie aus
  Vorhersage und Messung.

## Alarm-Issues

- Der Abgleich ist zustandslos: Der Zustand steht nur als Marker im Issue-Body.
  Marker-Format und Label (`alerts.MARKER_PREFIX`, `alerts.LABEL`) nicht ändern, ohne
  bestehende Issues zu berücksichtigen.
- Ein Event nahe einem geschlossenen Issue öffnet dieses wieder; ein neues Issue gibt
  es erst ab 2 Tagen Abstand (`OVERLAP_TOL`). `LOOKBACK` muss Vorhersagehorizont plus
  `OVERLAP_TOL` abdecken.
- Der Schritt blockiert den Deploy nicht (`continue-on-error`). Ein grüner Workflow
  heißt also nicht, dass der Alarm lief; Fehler meldet ein eigenes Issue.
- Kommentiert wird bei Stufenwechsel oder ab `SCHEITEL_SPRUNG_CM` Änderung seit dem
  letzten Kommentar (`comment_cm` im Marker), nicht seit dem letzten Lauf.

## Gelände und Gebäude

- Das DGM1 füllt Wasserflächen mit Platzhaltern (Elbe 2,00 m, See 1,00 m). Ohne
  `water_fill_mask` wirkt die Elbe als 2-m-Schwelle.
- Nach Änderung von `INUNDATION_*`, `SOIL_*`, `OVERHAKEN_*`, `VEREINE` oder `DOP_*` in
  `config.py` die eingecheckten Karten-Assets mit `inundation.py` neu erzeugen
  (`uv sync --extra gelaende`, Import bleibt lazy).
- Im ZIP fehlende Kacheln merkt sich `out/dgm1/absent.txt`; sie werden danach nicht
  erneut gesucht.
- Gebäude über `alkis_id` ansprechen, nicht über `nr`: Die laufende Nummer verschiebt
  sich, wenn Gebäude hinzukommen.
- Für Overhaken zeigt die Karte nur Gebäude aus `OVERHAKEN_PARZELLEN`. Gebäude ohne LoD2-Grundriss
  brauchen zusätzlich einen Eintrag `manuell-*` in `OVERHAKEN_MANUELLE_GEBAEUDE`.
- Hüttennummern der anderen Vereine stehen in `osm_huettennummern.json` (OSM, ODbL):
  einmalig zugeordnet, von Hand pflegbar. AWV 09 hat in OSM keine Nummern.
- Die Umrisse dieser Vereine in `config.VEREINE` sind geschätzt, keine amtlichen Grenzen.
