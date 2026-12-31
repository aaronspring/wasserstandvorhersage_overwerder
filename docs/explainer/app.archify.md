# Wie funktioniert die Wasserstandsvorhersage Overwerder? {#overwerder-app}

Die App rechnet die BSH-Vorhersagen von **Zollenspieker** und **St. Pauli** zeitversetzt und gewichtet auf Overwerder um. Kalibriert wird stündlich am Messpegel **Over**, der direkt gegenüber liegt.

- Overwerder liegt zwischen zwei BSH-Vorhersagepegeln, hat aber selbst keine Vorhersage.[](source:plan)
- Die Tidewelle läuft stromauf: St. Pauli sieht sie zuerst, Zollenspieker zuletzt.[](source:interpolate)
- Eine GitHub-Action kalibriert, exportiert `data.json` und deployt die statische Web-App jede Stunde.[](source:deploy)
- Bei vorhergesagtem Wasser auf dem Gelände legt die Pipeline ein GitHub-Issue an.[](source:alerts)

@answer scope="Stand: 31.12.2026 · Einheiten cm über PNP · Zeiten intern UTC"
@meta locale=en
@source plan title="PLAN_MWP.md: Methodik" path=PLAN_MWP.md lines=1:60
@source interpolate title="model.interpolate" path=wasserstand_overwerder/model.py lines=109:120
@source calibrate title="model.calibrate" path=wasserstand_overwerder/model.py lines=123:184
@source bias title="model.tide_bias und correct_bias" path=wasserstand_overwerder/model.py lines=253:316
@source deploy title="Deploy-Workflow (stündlich)" path=.github/workflows/deploy.yml lines=1:80
@source alerts title="alerts.detect_events" path=wasserstand_overwerder/alerts.py lines=136:196
@source thresholds title="Schwellen Gelände und Sturmflut (config.py)" path=wasserstand_overwerder/config.py lines=82:120
@source caveat title="CAVEAT.md: Grenzen bei Sturmflut" path=docs/CAVEAT.md lines=1:40
@source inundation title="INUNDATION.md: Überflutungskarte" path=docs/INUNDATION.md lines=1:40
@source vereine title="INUNDATION.md: Weitere Vereine" path=docs/INUNDATION.md lines=273:313

## Woher kommen die Daten und wohin gehen sie? {#datenfluss}

@architecture id=pipeline title="Datenfluss der App"
| role external | Datenquelle |
| role backend | Python-Schritt |
| role database | Datei / Archiv |
| role frontend | Ausgabe |
| bsh | BSH-Vorhersage | external | source:plan |
| pegel | PEGELONLINE | external | source:plan |
| calib | calibrate.py | backend | source:calibrate |
| export | export_web.py | backend | source:interpolate |
| data | data.json | database |
| alert | alert_issues.py | backend | source:alerts |
| web | React-Web-App | frontend |
| bsh > export | Kurven Z + P |
| pegel > calib | Over, 30 Tage |
| pegel > export | Messung Over |
| calib > export | params.json |
| export > data | | emphasis |
| data > web | Chart + Karte | emphasis |
| data > alert | Scheitel |

@steps id=pipeline-steps
| s-bsh | BSH-Vorhersage | Holt die Kurven für Zollenspieker und St. Pauli über die OGC API. Collection- und Feldnamen erkennt `bsh.py` zur Laufzeit. | pipeline | bsh |
| s-pegel | PEGELONLINE | Liefert gemessene Wasserstände der letzten 31 Tage, vor allem vom Pegel Over. | pipeline | pegel |
| s-calib | calibrate.py | Fittet Laufzeit und Gewichte gegen 30 Tage Over-Messung. Schlägt das fehl, rechnet der Export mit Entfernungs-Defaults. | pipeline | calib |
| s-export | export_web.py | Interpoliert auf Overwerder, zieht den Fehler der letzten Hoch- und Niedrigwasser ab und schreibt alles in eine Datei. | pipeline | export |
| s-web | React-Web-App | Lädt nur `data.json`. Es gibt kein Backend; GitHub Pages liefert die Seite statisch aus. | pipeline | web |
| s-alert | alert_issues.py | Prüft den vorhergesagten Scheitel gegen die Gelände-Marke und legt GitHub-Issues an, kommentiert oder schließt sie. | pipeline | alert |

## Wie wird aus zwei Pegeln eine Vorhersage für Overwerder? {#modell}

Overwerder liegt bei Elbe-km 605,3, etwa 28 % der Strecke von Zollenspieker Richtung St. Pauli.[](source:plan) Ausführlich mit Messwerten: [So rechnet das Vorhersagemodell](https://aaronspring.github.io/wasserstandvorhersage_overwerder/explainer/modell.html). Das Modell verschiebt beide Kurven um die Laufzeit der Tidewelle und mischt sie dann gewichtet:

```text title="Modellgleichung (model.interpolate)"
O(t) = a_up · Z(t + f·τ) + a_down · P(t − (1−f)·τ) + c
```

| Pegel | Elbe-km | Rolle |
| --- | --- | --- |
| Zollenspieker | 598,3 | BSH-Vorhersage stromauf, Z |
| Overwerder | ≈ 605,3 | Zielort, O |
| Over | 605,3 | Messpegel zum Kalibrieren |
| St. Pauli | 623,1 | BSH-Vorhersage stromab, P |

@steps id=model-steps
| m-shift | Zeitversatz | St. Pauli läuft um (1−f)·τ voraus, Zollenspieker um f·τ hinterher. Beide Kurven werden auf ein 1-Minuten-Raster gelegt und verschoben. |
| m-fit | Kalibrierung | Gittersuche über τ von 0 bis 180 min in 5-min-Schritten, je Schritt eine lineare Regression für `a_up`, `a_down` und `c`. Der Fit mit dem kleinsten RMSE gewinnt.[](source:calibrate) |
| m-bias | Bias-Korrektur | Der Fehler Modell minus Over der letzten 2 Hoch- und Niedrigwasser wird getrennt abgezogen. Fehlen Messungen, gilt das Mittel einer Tideperiode (12,42 h).[](source:bias) |

@callout level=note title="Startwerte ohne Kalibrierung"
| τ = 60 min, a_up ≈ 0,72, a_down ≈ 0,28, c = 0. Die kalibrierte Laufzeit liegt bei etwa 50 min.[](source:caveat) |

## Was passiert jede Stunde? {#stuendlich}

@workflow id=hourly title="Deploy-Workflow pro Stunde"
| lane data | Daten |
| lane ship | Ausliefern |
| cron | Cron zur vollen Stunde | external | data |
| cal | Modell kalibrieren | backend | data |
| exp | data.json erzeugen | backend | data |
| al | Alarm prüfen | backend | ship |
| build | Frontend bauen | backend | ship |
| pages | GitHub Pages | frontend | ship |
| cron > cal | |
| cal > exp | params.json |
| exp > al | |
| al > build | |
| build > pages | | emphasis |

Kalibrierung und Alarm laufen mit `continue-on-error`: Ein Ausfall von PEGELONLINE oder GitHub-Issues blockiert den Deploy nicht.[](source:deploy) Scheitert der Alarm-Schritt, legt der Workflow ein eigenes Fehler-Issue an. Ein zweiter Workflow aktualisiert monatlich das minütliche Pegel-Archiv seit 2000 auf Hugging Face.

## Wann schlägt die App Alarm? {#alarm}

Die Sturmflut-Schwellen gelten am Pegel St. Pauli. Die App übersetzt sie über drei bekannte Sturmfluten und das MThw linear auf den Pegel Over.[](source:thresholds)

| Marke am Pegel Over | cm über PNP |
| --- | --- |
| Wasser auf dem Gelände | 834 {caution:Issue} |
| Sturmflut | 888 |
| Schwere Sturmflut | 979 |
| Sehr schwere Sturmflut | 1069 |

- Der Alarm nutzt immer 834 cm (Overhaken), auch wenn die Linie im Diagramm je Verein anders liegt.
- Ein Issue pro Ereignis: Scheitel innerhalb von 36 h zählen als ein Sturm-Cluster.
- Ändert sich die Stufe, kommentiert die Pipeline und taggt erneut.
- Liegt der Scheitel nicht mehr auf dem Gelände oder ist vorbei, wird das Issue geschlossen.
- Der Abgleich ist zustandslos: Der Zustand steht als Marker im Issue-Text.

## Was zeigt die Überflutungskarte? {#karte}

Die Karte zeigt zum gewählten Zeitpunkt, wo Wasser steht und wie tief.[](source:inundation) Standard ist die Kolonie Overhaken. Ausführlich: [So rechnet die Überflutungskarte](https://aaronspring.github.io/wasserstandvorhersage_overwerder/explainer/ueberflutung.html). Python erzeugt je Verein einmal ein statisches Gelände-Asset; die Tiefen rechnet der Browser.

@facts
| Gelände | DGM1 2022 der LGV, 1 m, ±15 cm |
| Flussbett | DGM-W 2022 der WSV füllt die Elbe-Lücke |
| Gebäude | LoD2, 37 Hütten in Overhaken, 495 Gebäude in allen Vereinen |
| Wasserstand | Over bzw. Overwerder, PNP = −5,098 m NHN |
| Physik im Browser | Badewanne mit Verbindung, Fließzeit, Versickerung und Bodenspeicher |

Über der Karte lässt sich der Verein wählen. Karte und Linie **Wasser auf Gelände** im Diagramm wechseln mit, und jede Auswahl hat einen Link.[](source:vereine)

- [Freizeit-, Sport- und Gartenverein Overhaken](https://aaronspring.github.io/wasserstandvorhersage_overwerder/?verein=overhaken) (Standard)
- [Sport- und Freizeitverein Overhaken](https://aaronspring.github.io/wasserstandvorhersage_overwerder/?verein=sport-freizeit-overhaken)
- [Strandvereinigung Overwärder](https://aaronspring.github.io/wasserstandvorhersage_overwerder/?verein=strandvereinigung)
- [FWV Vorwärts](https://aaronspring.github.io/wasserstandvorhersage_overwerder/?verein=fwv-vorwaerts)
- [AWV 09](https://aaronspring.github.io/wasserstandvorhersage_overwerder/?verein=awv-09)
- [Alle Vereine](https://aaronspring.github.io/wasserstandvorhersage_overwerder/?verein=all)

Außer bei Overhaken sind die Umrisse geschätzt.

## Wo geht es weiter? {#weiter}

- [So rechnet das Vorhersagemodell](https://aaronspring.github.io/wasserstandvorhersage_overwerder/explainer/modell.html): Laufzeit der Tidewelle, Kalibrierung, Güte gegen den Pegel Over, Messlücken und Bias-Fenster.
- [So rechnet die Überflutungskarte](https://aaronspring.github.io/wasserstandvorhersage_overwerder/explainer/ueberflutung.html): Überlaufhöhe, Fließzeit, Bodenspeicher und ab welchem Wasserstand welcher Verein nass wird.

## Wo hat das Modell Grenzen? {#grenzen}

@callout level=warning title="Sturmfluten"
| Kalibriert wird an 30 Tagen meist normaler Tide. Bei Sturmflut gilt die lineare Interpolation nur eingeschränkt.[](source:caveat) |
| Die Vorhersage ist nur so gut wie die BSH-Kurven für Zollenspieker und St. Pauli. |

- ±15 cm Geländefehler bedeuten auf dem steigenden Ast etwa ±10 min Zeitfehler beim Überfluten.
- Der Wasserstand eines Punkts (Over) gilt für das ganze Vorland.
- Ändert BSH sein API-Schema, muss `config.py` angepasst werden; `forecast.py --explore` zeigt die neue Struktur.
