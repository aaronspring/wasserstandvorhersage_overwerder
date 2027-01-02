# Wasserstandsvorhersage Overwerder

[![CI](https://github.com/aaronspring/wasserstandvorhersage_overwerder/actions/workflows/ci.yml/badge.svg)](https://github.com/aaronspring/wasserstandvorhersage_overwerder/actions/workflows/ci.yml)
[![Deploy](https://github.com/aaronspring/wasserstandvorhersage_overwerder/actions/workflows/deploy.yml/badge.svg)](https://github.com/aaronspring/wasserstandvorhersage_overwerder/actions/workflows/deploy.yml)
[![Pegel-Archiv → Hugging Face](https://github.com/aaronspring/wasserstandvorhersage_overwerder/actions/workflows/history.yml/badge.svg)](https://github.com/aaronspring/wasserstandvorhersage_overwerder/actions/workflows/history.yml)

Vorhersage des Elbe-Wasserstands für **Overwerder** (Wochenendhaus­siedlung
Overwerder, Tideelbe bei Elbe-km ≈ 605,3) aus den **BSH-Wasserstandsvorhersagen**
der Pegel **Zollenspieker** (km 598,3) und **Hamburg St. Pauli / Fischmarkt**
(km 623,1) — kalibriert an Beobachtungen des Messpegels **Over** (PEGELONLINE),
der direkt gegenüber liegt.

*English: Water level forecast for Overwerder, a settlement on the tidal Elbe near
Hamburg. It interpolates the official BSH forecasts of two neighbouring gauges,
calibrates against the gauge Over, and shows the result with a flood map in a web app.
Documentation is in German.*

> **Ohne Gewähr, keine amtliche Sturmflutwarnung.** Privates Hobbyprojekt. Bei
> Sturmfluten ist das Modell nur eingeschränkt gültig ([Vorbehalte](docs/CAVEAT.md)).
> Maßgeblich sind die amtlichen Vorhersagen und Warnungen, z. B. des
> [BSH](https://wasserstand.bsh.de).

Plan und Methodik: [PLAN_MWP.md](PLAN_MWP.md)

**Web-App:** <https://aaronspring.github.io/wasserstandvorhersage_overwerder>

**Pegel-Archiv (Hugging Face Dataset):** <https://huggingface.co/datasets/aaronspring/elbe-pegel-over-zollenspieker-minutely-since-2000>

![Screenshot der Web-App vom 2. Januar 2027: links die Tidekurven von Overwerder, Over, Zollenspieker und St. Pauli mit den nächsten Scheiteln, rechts die schräg von der Seite gezeigte 3D-Karte mit den nummerierten Hütten von Overhaken](docs/screenshot.png)

Links steht die Vorhersage, rechts eine 3D-Karte mit der berechneten Wassertiefe zum
gewählten Zeitpunkt (Maus übers Diagramm, sonst „jetzt“). Die Karte startet fast von oben;
ziehen dreht und kippt sie, bis die Hütten wie hier von der Seite zu sehen sind. Über der
Karte lässt sich der Verein auswählen.

**Sturmflut auf der Karte:** Die Animation zeigt die Sturmflut vom **22.12.2023**
([2023-Zoltan in der Web-App abspielen](https://aaronspring.github.io/wasserstandvorhersage_overwerder/#flut=2023-zoltan),
Scheitel 1061 cm über PNP am Pegel Over, ≈ NHN +5,5 m) mit der gemessenen Kurve
aus `web/public/surge_events.json`: Das Wasser läuft über die Gelände-Marke auf,
überflutet die Kolonie, läuft ab und bleibt in den Senken stehen.

Ein Klick auf eine Top-10-, Gelände- oder Sturmflut-Stufen-Linie im Diagramm
spielt ein echtes Ereignis so ab (Klick auf die Karte hält an). Alle zehn
höchsten Sturmfluten seit 2000 mit Direktlinks:
[`docs/TOP_10_STURMFLUTEN.md`](docs/TOP_10_STURMFLUTEN.md), die letzten fünf:
[`docs/LETZTE_STURMFLUTEN.md`](docs/LETZTE_STURMFLUTEN.md).

![Animation: Sturmflut vom 22.12.2023 in der Web-App, links die Tidekurve mit wanderndem Zeitpunkt, rechts das Wasser, das auf der 3D-Karte zwischen den Hütten steigt und wieder fällt](docs/sturmflut_overhaken.gif)

## Web-App (React-Frontend)

Eine schlanke Single-Page-App (`web/`) zeigt die letzten 36 h und die Vorhersage:
Overwerder (hervorgehoben), Messpegel Over, sowie Zollenspieker und St. Pauli
(grau, unterschiedlicher Linienstil), per Legende einblendbar die astronomische
Tide für Over (BSH-Vorausberechnung ohne aktuelles Wetter), dazu senkrechte Marker (jetzt,
Vorhersagebeginn) und die Tide-Kennwerte MThw/MTnw als waagerechte Linien.

Da GitHub Pages statisch ist, gibt es **kein Live-Backend**. Die Datendatei
`web/public/data.json` wird **nicht eingecheckt**, sondern nur erzeugt: In der CI
(`.github/workflows/deploy.yml`) läuft **stündlich** `export_web.py` mit echten
BSH-/PEGELONLINE-Daten, baut das Frontend und deployt nach Pages. Lokal erzeugt
`--demo` synthetische Daten ganz ohne Netz.

```bash
# data.json einmal erzeugen (fuer lokalen Dev, kein Netz):
uv run python scripts/export_web.py --demo --out web/public
# ... oder mit echten Daten (braucht Netz):
uv run python scripts/export_web.py --out web/public

cd web && npm install && npm run dev   # Dev-Server
npm run build                          # Typecheck + Produktions-Build nach web/dist/
```

Einmalige Einrichtung im Repo: **Settings → Pages → Source = „GitHub Actions"**.
Der `base`-Pfad im Frontend (`web/vite.config.ts`) ist der Repo-Name
`/wasserstandvorhersage_overwerder/`.

## Schnellstart (CLI)

Das Projekt nutzt [uv](https://docs.astral.sh/uv/) für Abhängigkeiten und
Umgebung (`pyproject.toml` + `uv.lock`).

```bash
uv sync                       # Abhängigkeiten installieren (+ .venv anlegen)

# Parameter (Tide-Laufzeit, Gewichte, Offset) an Pegel Over kalibrieren:
uv run python scripts/calibrate.py --days 30 --out params.json

# Vorhersage erzeugen (CSV + Plot in out/):
uv run python scripts/forecast.py --params params.json --out out/ --bias-correct
```

Ohne `uv` funktioniert auch `pip install -e .` und dann `python scripts/forecast.py`.
Ohne `params.json` rechnet `forecast.py` mit entfernungsgewichteten Defaults.
Falls sich die BSH-API-Struktur ändert: `uv run python scripts/forecast.py --explore`.

## Tests & Lint

```bash
uv run pytest                 # Tests (kein Netz nötig)
uv run ruff check .           # Lint
uv run ruff format .          # Formatierung
```

## Datenquellen

- [BSH Wasserstandsvorhersage](https://wasserstand.bsh.de) /
  [OGC-API](https://gdi.bsh.de/ldproxy/rest/services/WaterLevelForecast) (CC BY 4.0)
- [PEGELONLINE](https://www.pegelonline.wsv.de) (WSV, Beobachtungen der letzten 31 Tage)
- Gelände (DGM1), Gebäude (LoD2), Luftbild (DOP) und Bodenprofil: © Freie und Hansestadt
  Hamburg, Landesbetrieb Geoinformation und Vermessung (LGV),
  [dl-de/by-2-0](https://www.govdata.de/dl-de/by-2-0), für die Karte bearbeitet
- Flussbett: DGM-W 2022 (WSV, [kuestendaten.de](https://www.kuestendaten.de)),
  [dl-de/zero-2-0](https://www.govdata.de/dl-de/zero-2-0)
- Hüttennummern: © [OpenStreetMap](https://www.openstreetmap.org/copyright)-Mitwirkende, ODbL

## Lizenz

Code: [MIT](LICENSE). Für die Daten gelten die Lizenzen der jeweiligen Quellen.
