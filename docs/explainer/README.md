# Erklärseiten (Archify)

Die Web-App verlinkt über das ⓘ-Symbol oben rechts zwei statische Erklärseiten:

| Seite | Entwurf | Ausgabe |
| --- | --- | --- |
| So funktioniert die App | `app.archify.md` | `web/public/explainer/app.html` |
| Das Vorhersagemodell | `modell.archify.md` (+ `sample_day.csv`, `tau_sweep.csv`) | `web/public/explainer/modell.html` |

Die Seiten sind ein **Snapshot vom 30.11.2026**: Die Zahlen der Modellseite
(Kalibrierung, Fehler, Rückblick-Test) stammen aus 30 Tagen PEGELONLINE-Messung
und werden nicht automatisch aktualisiert. Quellenverweise sind auf einen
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
