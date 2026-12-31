# Erklärseiten (Archify)

Die Web-App verlinkt drei statische Erklärseiten über je ein ⓘ-Symbol (`web/src/InfoMenu.tsx`): am Seitentitel die App-Übersicht, in der Kopfzeile von „Pegel Over“ das Modell, neben der Vereinsauswahl der Karte die Überflutungskarte. Die App-Übersicht verlinkt die beiden anderen Seiten (absolute GitHub-Pages-URLs, Archify erlaubt keine relativen Links).

| Seite | Entwurf | Ausgabe |
| --- | --- | --- |
| So funktioniert die App | `app.archify.md` | `web/public/explainer/app.html` |
| Das Vorhersagemodell | `modell.archify.md` (+ `sample_day.csv`, `tau_sweep.csv`) | `web/public/explainer/modell.html` |
| So rechnet die Überflutungskarte | `ueberflutung.archify.md` (+ `ueberflutung_nass.csv`, `karte-sturmflut.jpg`) | `web/public/explainer/ueberflutung.html` |

Die Seiten sind ein **Snapshot** (Kalibrierung und Güte der Modellseite vom 30.11.2026, Bias-Test, App und Überflutungskarte
vom 31.12.2026 mit der Vereinsauswahl): Die Zahlen der Modellseite
(Kalibrierung, Fehler, Rückblick-Test) stammen aus 30 Tagen PEGELONLINE-Messung,
die der Überflutungsseite (nasse Fläche und Hütten je Wasserstand) aus
`web/public/overhaken.json`, die Marken je Verein aus `web/src/vereine.ts` und
`docs/INUNDATION.md`. Nach `inundation.py` die Tabellen neu auswerten.
Nichts davon wird automatisch aktualisiert; das Kartenbild zeigt eine
Demo-Sturmflut (`export_web.py --demo --demo-surge-cm 220`). Quellenverweise sind auf einen
Commit gepinnt und zeigen dessen Codezeilen.

Erzeugt mit [Archify](https://github.com/tt-a1i/archify) (Apache-2.0), einem
Agent-Skill, der Markdown-Entwürfe in geprüfte, eigenständige HTML-Seiten
übersetzt. Neu bauen, nachdem der Entwurf geändert wurde (Node ≥ 18):

```bash
git clone --depth 1 https://github.com/tt-a1i/archify /tmp/archify
node /tmp/archify/archify/bin/archify.mjs finalize explainer \
    docs/explainer/modell.archify.md web/public/explainer/modell.html --repo-root . --json
rm web/public/explainer/*.json   # Prüfprotokolle nicht ausliefern
```

Ändern sich Zeilen in `model.py` oder `config.py`, die Angaben `lines=` in den
`@source`-Zeilen der Entwürfe nachziehen.

**Quellen-Commits:** `--repo-root .` pinnt jede Code-Quelle auf den aktuellen
`HEAD`. Diesen Commit vorher pushen und über einen PR mergen: GitHub behält die
Commits eines PRs auch nach Squash-Merge und Löschen des Branches (geprüft an
#92), die Quellenlinks bleiben also gültig.
