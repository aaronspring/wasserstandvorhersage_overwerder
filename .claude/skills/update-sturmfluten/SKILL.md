---
name: update-sturmfluten
description: Aktualisiert die Listen "Letzte 5" und "Top 10" der Sturmfluten am Pegel Over samt Replay-Kurven der Web-App. Nutzen nach einer Sturmflut (Over >= 888 cm ueber PNP) oder bei "Top 10 aktualisieren", "letzte 5 aktualisieren", "neue Sturmflut eintragen".
---

# Sturmflut-Listen aktualisieren

Frühestens 12 h nach dem Scheitel, sonst fehlt das Ende der Replay-Kurve und
das Skript lässt das Ereignis aus. Netz: `pegelonline.wsv.de`.

## 1. Letzte 5 (immer)

```bash
uv run python scripts/update_recent_surges.py
```

Schreibt die Tabelle in `docs/LETZTE_STURMFLUTEN.md` und `recent` in
`web/public/surge_events.json`. Schwelle: Stufe Sturmflut
(`config.STURMFLUT_STUFEN_OVER_CM`). Die Tabelle nicht von Hand ändern.

**Name:** Steht ein neues Ereignis nur mit Datum da, den deutschen Tiefnamen
suchen. Nur eintragen, wenn eine Quelle Name und Datum zusammen nennt, sonst
beim Datum lassen und das melden. Eintrag in `config.STURMFLUT_NAMEN`
(`"JJJJ-MM-TT": "JJJJ-Name"`; zwei Fluten desselben Sturms mit `-1`, `-2`), Beleg in der Methodik der Doku-Seite verlinken,
Skript erneut starten. Belege weggefallener Ereignisse dort entfernen.

## 2. Top 10 (nur bei Kandidat)

Meldet das Skript keinen `Top-10-Kandidat`, bleibt die Top 10 unverändert.
Sonst das Ereignis nach Scheitelhöhe einsortieren, Platz 11 streichen und
alle Stellen angleichen:

1. `config.STURMFLUT_TOP10`: Rang -> (Scheitel in gesetzlicher Zeit, Name wie
   in `STURMFLUT_NAMEN`, ohne Namen das Datum).
2. `config.STURMFLUT_SCHEITEL_CM`: nur die Ränge 1, 3, 5, 10 (Chart-Linien).
3. `docs/TOP_10_STURMFLUTEN.md`: Tabelle „Ergebnis" mit Link
   `#flut=<Name klein>`, dazu Fließtext und Archivstand. Fällt der Scheitel in
   April, Oktober oder Mai bis September, auch die Saison-Tabelle prüfen
   (dort reicht eine geringere Höhe, also auch ohne Kandidat-Meldung).
4. `grep -rn "<Name von Platz 11>" docs README.md web/public/explainer`:
   Links auf das gestrichene Ereignis ersetzen.
5. Kurven neu erzeugen, aus einem lokalen Archiv, denn der Hugging-Face-Stand
   ist bis zu einem Monat alt:

   ```bash
   uv run python scripts/build_history.py --start 2000-01-01 --end <morgen> \
       --stations over --out out/history
   uv run python scripts/export_surge_events.py --data out/history
   ```

   `recent` bleibt dabei erhalten.

## 3. Prüfen

```bash
uv run pytest && uv run ruff check . && uv run ruff format --check .
uv run python scripts/export_web.py --demo --out web/public
cd web && npm ci && npm run build && npx vite preview
```

Jeden neuen Replay-Link lokal öffnen (`#flut=<Name klein>`): Das Etikett auf der
Karte muss das Ereignis nennen. Springt der Hash weg, fehlt die Kurve.
Links auf die Live-App gehen erst nach Merge und Deploy.
