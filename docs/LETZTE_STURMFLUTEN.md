# Die letzten fünf Sturmfluten am Pegel Over

Die jüngsten Ereignisse ab der Stufe **Sturmflut** (≥ 888 cm über PNP am Pegel
Over, direkt gegenüber Overwerder), neueste zuerst. Scheitelzeiten in
gesetzlicher Zeit (MEZ/MESZ), m NHN = cm PNP / 100 − 5,00.

> **Siehe auch:** [`TOP_10_STURMFLUTEN.md`](TOP_10_STURMFLUTEN.md) — die zehn
> höchsten Sturmfluten seit 2000. [`STURMFLUT_EDA.md`](STURMFLUT_EDA.md) —
> Häufigkeit, Saisonalität und Herleitung der Schwellen.

<!-- letzte-sturmfluten:start -->
| Scheitel (Europe/Berlin) | cm ü. PNP | m NHN | Stufe | Sturm | Animation |
|---|---|---|---|---|---|
| 2026-10-26 03:42 | 957 | +4,57 | Sturmflut | Manja | [▶ Karte](https://aaronspring.github.io/wasserstandvorhersage_overwerder/#flut=2026-manja) |
| 2026-01-02 02:45 | 904 | +4,04 | Sturmflut | – | [▶ Karte](https://aaronspring.github.io/wasserstandvorhersage_overwerder/#flut=2026-01-02) |
| 2025-10-26 19:16 | 926 | +4,26 | Sturmflut | Joshua-2 | [▶ Karte](https://aaronspring.github.io/wasserstandvorhersage_overwerder/#flut=2025-joshua-2) |
| 2025-10-24 18:52 | 914 | +4,14 | Sturmflut | Joshua-1 | [▶ Karte](https://aaronspring.github.io/wasserstandvorhersage_overwerder/#flut=2025-joshua-1) |
| 2025-10-05 16:03 | 921 | +4,21 | Sturmflut | Detlef | [▶ Karte](https://aaronspring.github.io/wasserstandvorhersage_overwerder/#flut=2025-detlef) |
<!-- letzte-sturmfluten:end -->

**Animation:** Der Link öffnet die Web-App; die Overhaken-Karte spielt die
gemessene Over-Kurve von 12 h vor bis 12 h nach dem Scheitel ab (Klick auf die
Karte hält an bzw. spielt weiter).

## Methodik

- **Quelle:** minütliche Rohdaten des Pegels Over aus dem
  [PEGELONLINE](https://www.pegelonline.wsv.de)-Langzeitarchiv der WSV
  (ungeprüft).
- **Ereignis:** Tidehochwasser (`sturmflut.tidal_highs`) ab der Schwelle.
  Scheitel mit weniger als 36 h Abstand zählen als ein Ereignis; angegeben ist
  der höchste.
- **Namen:** von Hand gepflegt in `config.STURMFLUT_NAMEN`; „–" heißt, dass
  kein Name belegt ist. Belege:
  [Manja](https://www.zdfheute.de/panorama/sturmtief-manja-sturmfluten-norden-nordseekueste-100.html),
  [Detlef](https://www.zdfheute.de/panorama/nordsee-kueste-sturmflut-wetter-100.html),
  [Joshua](https://www.wetter.com/news/orkan-live-ticker-sturmtief-joshua-deutschland-donnerstag-freitag_aid_68f8cbb5253977760e06d7c6.html)
  (zwei Sturmfluten im Abstand von zwei Tagen, daher Joshua-1 und Joshua-2).

## Aktualisieren

Nach einer neuen Sturmflut, frühestens 12 h nach dem Scheitel:

```bash
uv run python scripts/update_recent_surges.py
```

Das Skript schreibt die Tabelle oben und die Kurven in
`web/public/surge_events.json` neu; beide Dateien committen. Für einen
Sturmnamen vorher `config.STURMFLUT_NAMEN` ergänzen. Replay-Links von
Ereignissen, die aus der Liste fallen, führen danach zur normalen Vorhersage.
