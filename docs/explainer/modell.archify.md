# Wie rechnet das Vorhersagemodell für Overwerder? {#overwerder-modell}

Das Modell verschiebt die BSH-Kurven von Zollenspieker und St. Pauli um die Laufzeit der Tidewelle und mischt sie mit drei gefitteten Zahlen. Mit gemessenen Eingangskurven liegt es im Mittel nur **2,7 cm** neben dem Pegel Over.

- Die Welle braucht von St. Pauli bis Zollenspieker etwa 55 min; Overwerder liegt bei 28 % der Strecke.[](source:interpolate)
- Eine Gittersuche über τ plus lineare Regression findet Gewichte und Offset.[](source:calibrate)
- Messlücken über 30 min bleiben bei der Kalibrierung außen vor; vorher hob eine 38-h-Lücke den RMSE von 3,7 auf 25 cm.[](source:grid)
- Die Bias-Korrektur zieht die letzten Fehler am Hoch- und am Niedrigwasser getrennt ab; der RMSE am Hochwasser sank im Dezember 2026 von 4,4 auf 1,6 cm.[](source:biastest)

@answer scope="Kalibrierung: PEGELONLINE 31.10.–30.11.2026 · Bias-Test: Dezember 2026 · Eingänge gemessen, nicht BSH-Vorhersage"
@meta locale=en
@source interpolate title="model.interpolate" path=wasserstand_overwerder/model.py lines=109:120
@source calibrate title="model.calibrate" path=wasserstand_overwerder/model.py lines=123:184
@source grid title="model._on_grid" path=wasserstand_overwerder/model.py lines=80:106
@source params title="Params und Entfernungsgewichte" path=wasserstand_overwerder/model.py lines=35:54
@source bias title="model.tide_bias und correct_bias" path=wasserstand_overwerder/model.py lines=253:316
@source apply title="TideBias.apply" path=wasserstand_overwerder/model.py lines=213:229
@source mean title="model.recent_bias_cm" path=wasserstand_overwerder/model.py lines=187:210
@source biastest title="CAVEAT.md: Bias-Korrektur im Rückblick-Test" path=docs/CAVEAT.md lines=82:105
@source caveat title="CAVEAT.md: Grenzen bei Sturmflut" path=docs/CAVEAT.md lines=42:80
@source tests title="Synthetik-Tests des Modells" path=tests/test_model.py lines=66:82

## Wann kommt die Tidewelle wo an? {#laufzeit}

Elbe-km wächst stromab, die Tidewelle läuft aber stromauf. St. Pauli sieht das Hochwasser zuerst, Zollenspieker zuletzt. Overwerder liegt dazwischen, mit dem Streckenanteil f = (605,3 − 598,3) / (623,1 − 598,3) = 7,0 / 24,8 = 0,28.[](source:params)

@sequence id=welle title="Laufzeit der Tidewelle bei τ = 55 min"
| actor pauli | St. Pauli, km 623,1 | external |
| actor ow | Overwerder, km 605,3 | frontend |
| actor zoll | Zollenspieker, km 598,3 | external |
| pauli | ow | Hochwasser nach (1−f)·τ ≈ 39 min | emphasis |
| ow | zoll | weiter nach f·τ ≈ 16 min | emphasis |

@steps id=welle-steps
| w-pauli | St. Pauli, km 623,1 | Die Kurve von St. Pauli ist für Overwerder 39 min zu früh. Das Modell schiebt sie um diese Zeit in die Zukunft. | welle | pauli |
| w-zoll | Zollenspieker, km 598,3 | Die Kurve von Zollenspieker ist 16 min zu spät. Das Modell zieht sie um diese Zeit zurück. | welle | zoll |
| w-ow | Overwerder, km 605,3 | Beide verschobenen Kurven liegen jetzt in Phase und werden gewichtet addiert. | welle | ow |

## Wie lautet die Formel und was ist gefittet? {#formel}

```text title="model.interpolate"
O(t) = a_up · Z(t + f·τ) + a_down · P(t − (1−f)·τ) + c
```

Beide Kurven kommen zuerst auf ein 1-Minuten-Raster, dann wird verschoben und gemischt.[](source:interpolate) Nur τ, a_up, a_down und c werden gefittet; f folgt aus der Kilometrierung.

| Parameter | Default | Kalibriert, ohne Lücke |
| --- | --- | --- |
| τ | 60 min | 55 min |
| a_up (Zollenspieker) | 0,72 | 0,52 |
| a_down (St. Pauli) | 0,28 | 0,45 |
| c | 0 cm | +27,9 cm |

Die Defaults sind reine Entfernungsgewichte.[](source:params) Die Gewichte summieren sich nach dem Fit zu 0,98, nicht zu 1. Der Offset c gleicht diesen Rest und Unterschiede der Pegelnullpunkte aus.

## Wie gut trifft das Modell einen ganzen Tag? {#beispieltag}

@chart type=line data=sample_day.csv x=Uhrzeit y="Zollenspieker,St. Pauli,Over (Messung),Modell" unit=cm title="28.11.2026, 01:00–01:00 MEZ, Wasserstand in cm über PNP (gemessen, 30-min-Werte)"

St. Pauli hat den größten Tidenhub und fällt bei Niedrigwasser am tiefsten. Die Modellkurve liegt fast auf der Over-Messung, obwohl keiner der beiden Eingangspegel das allein schafft.

## Wie findet die Kalibrierung τ? {#kalibrierung}

Für jedes τ von 0 bis 180 min in 5-min-Schritten verschiebt `calibrate` beide Kurven und löst eine lineare Regression für a_up, a_down und c. Das τ mit dem kleinsten RMSE gewinnt.[](source:calibrate)

@chart type=line data=tau_sweep.csv x=tau y=rmse unit=cm title="RMSE gegen Over je Laufzeit τ (min), 30 Tage ohne Messlücke"

Das Minimum liegt bei 55 min mit 3,7 cm RMSE. Nach 80 min springt der Fit auf ein falsches Nebenminimum, bei dem fast nur Zollenspieker zählt. Die Synthetik-Tests prüfen, dass die Suche ein bekanntes τ wiederfindet; dafür brauchen die Testtiden Obertiden.[](source:tests)

## Was bringt die Interpolation gegenüber einem Pegel allein? {#nutzen}

```mermaid title="Mittlerer absoluter Fehler gegen Over (cm), 30 Tage ohne Messlücke, gemessene Eingänge"
xychart-beta horizontal
  x-axis ["Nur St. Pauli", "Nur Zollenspieker", "Default-Gewichte", "Kalibriert"]
  y-axis "cm" 0 --> 65
  bar "MAE" [59.9, 28.2, 7.7, 2.7]
```

| Variante | RMSE |
| --- | --- |
| Nur St. Pauli | 68,7 cm |
| Nur Zollenspieker | 30,9 cm |
| Default-Gewichte | 10,4 cm |
| Kalibriert | 3,7 cm {good:Bester} |

Kalibriert liegen 95 % der Minuten innerhalb von 7,7 cm. Der Fehler hängt kaum noch vom Wasserstand ab: von +3,0 cm unter 400 cm bis −2,9 cm über 800 cm.

## Warum zeigte die Kalibrierung bis Ende November 25 cm RMSE? {#luecke}

@callout level=warning title="Messlücke wurde als Gerade gefüllt"
| Pegel Over meldete vom 1.11. 18:52 bis 3.11. 07:08 UTC keine Werte, also 38 h. |
| `_on_grid` interpolierte über diese Lücke und erfand eine flache Linie bei 533 cm. |
| Die Kalibrierung fittete gegen diese Linie. Fehler bis 186 cm trieben den RMSE auf 25 cm und c auf +47 cm. |

| Kennzahl | Alte Kalibrierung | Lücke ausgeschlossen (jetzt) |
| --- | --- | --- |
| τ | 50 min | 55 min |
| a_up / a_down | 0,52 / 0,41 | 0,52 / 0,45 |
| c | +47,1 cm | +27,9 cm |
| RMSE im Fit | 25,0 cm {bad:Verfälscht} | 3,7 cm {good:Echt} |

Auf den sauberen Minuten bewertet, sind beide Parametersätze fast gleich gut (MAE 4,7 gegen 2,7 cm). Die verfälschte Kennzahl täuschte also mehr, als die Vorhersage litt. Jetzt bleiben Lücken über 30 min bei der Kalibrierung leer (`max_gap_minutes`).[](source:grid)

## Wie wird der Bias korrigiert? {#bias}

Das Modell liegt am Hochwasser zu tief und am Niedrigwasser zu hoch. Ein Mittel über eine ganze Tide hebt beides gegeneinander auf. `export_web.py --bias-correct` rechnet deshalb die Fehler der letzten 2 Hochwasser und der letzten 2 Niedrigwasser getrennt aus.[](source:bias)

@steps id=bias-steps
| b-err | Fehler messen | Das Modell rechnet mit den gemessenen Pegeln Zollenspieker und St. Pauli. Der Vergleich mit Over ergibt je einen Fehler für Hoch- und Niedrigwasser.[](source:bias) |
| b-apply | Abziehen | Die Korrektur gilt voll am Scheitel und klingt über 30 % des Tidenhubs auf 0 ab.[](source:apply) |
| b-fallback | Rückfall | Fehlen vollständig gemessene Tiden, gilt das Mittel einer Tideperiode (12,42 h). Deckt die Messung weniger als 90 % davon ab, bleibt die Vorhersage unverändert.[](source:mean) |

Ein Rückblick-Test vergleicht das frühere Mittel über 12,42 h mit der getrennten Korrektur, bis 72 h im Voraus. Die Tabellen zeigen den RMSE.[](source:biastest)

| Dezember 2026, 41 Hochwasser | Mittel (vorher) | Getrennt (jetzt) |
| --- | --- | --- |
| Hochwasser | 4,4 cm | 1,6 cm {good:Besser} |
| Niedrigwasser | 7,7 cm | 2,4 cm {good:Besser} |
| Ganze Kurve | 4,2 cm | 4,5 cm {caution:Etwas schlechter} |

| 10 Zeiträume 2013–2026, 3516 Hochwasser | Mittel (vorher) | Getrennt (jetzt) |
| --- | --- | --- |
| Hochwasser | 4,1 cm | 2,3 cm {good:Besser} |
| Hohe Scheitel ab 888 cm | 5,6 cm | 4,7 cm {good:Besser} |
| Niedrigwasser | 9,3 cm | 5,9 cm {good:Besser} |
| Ganze Kurve | 6,7 cm | 7,1 cm {caution:Etwas schlechter} |

Für die 10 Zeiträume steht der Pegel Cranz anstelle von St. Pauli. Der Test nutzt gemessene Eingänge; der Fehler der BSH-Vorhersage kommt im Betrieb hinzu und wird durch die Korrektur nicht kleiner.

## Wo gilt das Modell nicht? {#grenzen}

@callout level=note title="Normaltide, nicht Sturmflut"
| Die 30 Kalibriertage enthalten meist keine Sturmflut. Bei Sturmflut hebt der Windstau beide Pegel fast gleichzeitig; konstantes τ und feste Gewichte passen dann schlechter.[](source:caveat) |
| Ab etwa 860 cm über PNP ist die BSH-Kurve selbst die maßgebliche Quelle. |

- Alle Fehlerzahlen hier messen nur die Interpolation. Der Fehler der BSH-Vorhersage kommt im Betrieb hinzu.
- τ und Gewichte sind über alle Wasserstände konstant; Oberwasser aus der Mittelelbe geht nicht ein.

## Was ist umgesetzt, was ist offen? {#todo}

- **Umgesetzt:** Lücken über 30 min in den Messungen vor der Kalibrierung ausschließen.
- **Umgesetzt:** Bias getrennt nach Hoch- und Niedrigwasser korrigieren.
- **Offen:** Gütekennzahlen der CI-Kalibrierung in `data.json` mitschreiben, damit eine Verfälschung auffällt.
- **Offen:** Eine Sturmflut-Phase separat kalibrieren, sobald eine im 31-Tage-Fenster liegt.
