# Wie rechnet die Overhaken-Karte, wo Wasser steht? {#overhaken-ueberflutung}

Die Karte vergleicht für jede 2-m-Zelle den Wasserstand am Pegel Over mit der **Überlaufhöhe**: dem niedrigsten Elbe-Stand, bei dem Wasser die Zelle über einen zusammenhängenden Weg erreicht. Fließzeit, versickernder Sandboden und Stauwasser in Senken verfeinern das. Zwischen **840 und 900 cm** am Pegel Over kippt die Kolonie von fast trocken zu weitgehend überflutet.

- Python rechnet einmal Gelände, Überlaufhöhe und Fließzeit; der Browser rechnet je Zeitpunkt nur noch die Tiefe.[](source:doc)
- Eine Senke hinter einem Sommerdeich läuft erst voll, wenn dessen niedrigste Stelle überströmt wird.[](source:spill)
- Trockener Sand schluckt anfangs etwa 13 cm/h; Wasser steht erst, wenn die Tide schneller steigt.[](source:pond)
- Ab etwa 844 cm über PNP am Pegel Over erreicht Wasser die ersten Hütten (113 und 121).[](source:asset)

@answer scope="Badewannenmodell mit Verbindung · ein Pegel (Over) für das ganze Vorland · Gelände DGM1 2022, ±15 cm"
@meta locale=en
@source doc title="INUNDATION.md: Methode und Daten" path=docs/INUNDATION.md lines=1:125
@source spill title="inundation.spill_elevation" path=wasserstand_overwerder/inundation.py lines=197:214
@source travel title="inundation.travel_distance" path=wasserstand_overwerder/inundation.py lines=217:244
@source bed title="fill_riverbed und channel_mask" path=wasserstand_overwerder/inundation.py lines=147:168
@source fillmask title="water_fill_mask (Platzhalter im DGM1)" path=wasserstand_overwerder/inundation.py lines=170:183
@source surface title="surfaceFn: Auflauf und Ablauf" path=web/src/OverhakenMap.tsx lines=165:197
@source pond title="pondFn: Bodenspeicher beim Auflauf" path=web/src/OverhakenMap.tsx lines=220:311
@source params title="Parameter: Versickerung, Boden, Fließgeschwindigkeit" path=wasserstand_overwerder/config.py lines=268:310
@source anim title="Flut-Animation: Scheitel ±12 h, Anhalten per Klick" path=web/src/OverhakenMap.tsx lines=624:661
@source events title="Top-10 und typische Ereignisse je Schwelle" path=wasserstand_overwerder/config.py lines=124:155
@source asset title="Karten-Asset overhaken.json (Gelände, Gebäude)" path=web/public/overhaken.json

## Was rechnet Python einmal, was der Browser je Zeitpunkt? {#ablauf}

@workflow id=inund-flow title="Vom Geländemodell zur Wassertiefe"
| lane python | Einmal in Python |
| lane browser | Im Browser je Zeitpunkt |
| dgm | Gelände DGM1 + Flussbett | external | python |
| spill | Überlaufhöhe je Zelle | backend | python |
| travel | Fließzeit je Zelle | backend | python |
| asset | overhaken.json | database | python |
| level | Wasserstand Over | external | browser |
| rise | Auflauf mit Bodenspeicher | backend | browser |
| fall | Ablauf und Stauwasser | backend | browser |
| depth | Tiefe je Zelle | frontend | browser |
| dgm > spill | |
| spill > travel | |
| travel > asset | |
| asset > rise | | emphasis |
| level > rise | |
| rise > fall | |
| fall > depth | | emphasis |

@steps id=inund-steps
| i-dgm | Gelände DGM1 + Flussbett | Laserscan der LGV (2022, 1 m, ±15 cm). Die Elbe ist im DGM1 mit Platzhaltern gefüllt; das DGM-W der WSV liefert die echte Sohle.[](source:bed) | inund-flow | dgm |
| i-spill | Überlaufhöhe je Zelle | Für jede Zelle der niedrigste Elbe-Stand, bei dem ein Weg vom Strom dorthin führt, der nirgends höher liegt (Minimax-Pfad).[](source:spill) | inund-flow | spill |
| i-travel | Fließzeit je Zelle | Kürzester Weg vom Strom über schon nasse Zellen, geteilt durch 0,3 m/s. Median 6 min, höchstens 27 min im Kartenausschnitt.[](source:travel) | inund-flow | travel |
| i-level | Wasserstand Over | Messung, danach Overwerder-Vorhersage, von cm über PNP in m NHN umgerechnet (PNP = −5,098 m NHN). | inund-flow | level |
| i-rise | Auflauf mit Bodenspeicher | Die Zelle sieht den Wasserstand von vor ihrer Fließzeit. Trockener Sand schluckt erst Wasser.[](source:pond) | inund-flow | rise |
| i-fall | Ablauf und Stauwasser | Fällt die Elbe, sinkt der Spiegel nur bis zur Überlaufhöhe. Abflusslose Mulden behalten Stauwasser, das nur mit 1 cm/h versickert: Nach der Flut ist der Boden gesättigt.[](source:surface) | inund-flow | fall |
| i-depth | Tiefe je Zelle | Tiefe = Spiegel − Gelände; Gebäude färben sich nach der Tiefe über ihrer Bodenhöhe. | inund-flow | depth |

## Was heißt Überlaufhöhe? {#ueberlaufhoehe}

Eine Zelle wird nicht nass, sobald die Elbe höher steht als sie selbst. Das Wasser muss erst einen Weg dorthin finden. Die Überlaufhöhe ist deshalb die **höchste Schwelle auf dem niedrigsten Weg** vom Strom zur Zelle.[](source:spill)

| Zelle | Gelände | Überlaufhöhe |
| --- | --- | --- |
| Wiese direkt am Ufer | 3,2 m NHN | 3,2 m NHN |
| Senke hinter einem 3,6-m-Wall | 2,9 m NHN | 3,6 m NHN |
| Hinterland hinter dem Hauptdeich | 1,5 m NHN | nie (Deichkrone ≥ 8 m) |

Werte der Tabelle sind ein Beispiel. Gerechnet wird mit morphologischer Rekonstruktion durch Erosion auf einem größeren Ausschnitt, damit auch Wege außerhalb der Karte zählen.

@image path=karte-sturmflut.jpg alt="Overhaken-Karte bei 907 cm am Pegel Over: Kolonie weitgehend überflutet, einige Parzellen und der Hauptdeich trocken" caption="Karte bei 907 cm über PNP am Pegel Over (Demo-Sturmflut, synthetisch). Blau = Wassertiefe, dunkler = tiefer; Hütten mit Wasser sind blau umrandet."

## Ab welchem Wasserstand wird die Kolonie nass? {#schwellen}

@chart type=line data=ueberflutung_nass.csv x=over_cm y="Fläche nass" unit=% title="Anteil der Landfläche im Kolonie-Ausschnitt (5,3 ha) mit Überlaufhöhe unter dem Wasserstand, je Stand am Pegel Over (cm über PNP); Badewanne ohne Boden und Fließzeit"

| Stand am Pegel Over | Fläche nass | Hütten erreicht (von 37) |
| --- | --- | --- |
| 746 cm, MThw | 14 % | 0 |
| 834 cm, Wasser auf dem Gelände | 18 % | 0 |
| 888 cm, Sturmflut | 71 % {caution:Kippt} | 29 |
| 979 cm, schwere Sturmflut | 89 % | 37 {bad:Alle} |
| 1069 cm, sehr schwere Sturmflut | 93 % | 37 |

Unter 840 cm füllen sich nur Ufer, Priel und tiefe Mulden. Die niedrigsten Hütten liegen bei 3,34 m NHN, also 844 cm über PNP. Zwischen 860 und 900 cm steigt die nasse Fläche von 46 auf 77 %. Ausgewertet aus dem eingecheckten Karten-Asset.[](source:asset)

## Wie sah eine echte Sturmflut aus? {#vergangene-fluten}

Ein Klick im Diagramm auf die Linie **Wasser auf Gelände**, eine **Sturmflut-Stufe** oder eine **Top-10-Sturmflut** spielt ein gemessenes Ereignis ab. Die Karte rechnet dabei genauso wie für die Vorhersage, nur mit der Over-Messkurve des Ereignisses.[](source:anim)

- Gezeigt wird der Scheitel ±12 h in 10-Minuten-Schritten, etwa 15 s je Durchlauf, dann von vorn.
- Das Diagramm zeigt statt Messung und Vorhersage die Messkurve des Ereignisses mit den drei Sturmflut-Stufen; eine senkrechte Linie markiert den Zeitpunkt der Karte, „jetzt" entfällt.
- Ein Klick auf die Karte oder **Anhalten** stoppt die Animation, ein weiterer Klick spielt weiter. Ein Klick in die Kurve springt zu diesem Zeitpunkt und hält an, der nächste Klick spielt ab dort weiter. **Zurück zur Vorhersage** beendet sie und stellt Diagramm, Legende und Karte wie beim Start der App wieder her.
- Die Kurve beginnt 72 h vor dem Scheitel, damit Vortiden, Bodenspeicher und Stauwasser schon stimmen, wenn die Animation einsetzt.

Je Schwelle steht ein benannter Sturm, dessen Scheitel am Pegel Over knapp über der Schwelle lag.[](source:events)

| Linie im Diagramm | Ereignis | Scheitel am Pegel Over | Link |
| --- | --- | --- | --- |
| Wasser auf Gelände (834 cm) | 2018-Friederike | 845 cm | [abspielen](https://aaronspring.github.io/wasserstandvorhersage_overwerder/#flut=wasser-auf-gelaende) |
| Sturmflut (888 cm) | 2024-Jitka | 912 cm | [abspielen](https://aaronspring.github.io/wasserstandvorhersage_overwerder/#flut=sturmflut) |
| schwere Sturmflut (979 cm) | 2020-Sabine | 996 cm | [abspielen](https://aaronspring.github.io/wasserstandvorhersage_overwerder/#flut=schwere-sturmflut) |
| sehr schwere Sturmflut (1069 cm) | 2022-Zeynep | 1110 cm | [abspielen](https://aaronspring.github.io/wasserstandvorhersage_overwerder/#flut=sehr-schwere-sturmflut) |

Die zehn höchsten Sturmfluten seit 2000 lassen sich ebenso abspielen, von [2013-Xaver](https://aaronspring.github.io/wasserstandvorhersage_overwerder/#flut=2013-xaver) bis [2008-Emma](https://aaronspring.github.io/wasserstandvorhersage_overwerder/#flut=2008-emma); die Liste mit allen Links steht in `docs/TOP_10_STURMFLUTEN.md`. Jeder Link trägt den Namen nach dem Muster Jahr-Sturm (`#flut=2023-zoltan`); ältere Rang-Links wie `#flut=1` werden umgeschrieben.

## Warum steht das Wasser nicht sofort überall? {#verzoegerung}

@facts
| Fließgeschwindigkeit | 0,3 m/s über Wiese (Manning, h 0,3 m, n 0,05, Gefälle 1 ‰) |
| Fließzeit im Ausschnitt | Median 6 min, 90 % unter 15 min, höchstens 27 min |
| Versickerung beim Auflauf | 13,4 cm/h (Sand unter 5 cm Grasnarbe) |
| Bodenspeicher | Porenraum 0,31 bis zum Grundwasser, höchstens 2 m |
| Stauwasser in Senken | versickert mit 1 cm/h (gesättigter Boden; vor Ort nach 12 h meist noch 10–20 cm) |

Die Versickerung folgt Philip: `I(t) = S·√t + kf·t`. Wasser steht, sobald der Anstieg schneller ist als der Boden schluckt.[](source:pond) Eine Sturmflut steigt vor dem Scheitel mit 30–80 cm/h, also deutlich schneller. Der Boden zählt deshalb vor allem in den obersten 10–30 cm unter dem Scheitel: Dort versickern dünne Wasserfilme ganz.[](source:params)

## Woher kommen die Bodenwerte? {#boden}

Die Werte stammen aus dem LGV-Bodenprofil 3488, einer Bohrung von 1988 mitten in Overhaken. Vor Ort liegt der Sand schon nach etwa 5 cm unter der Grasnarbe, nicht erst nach 17 cm.[](source:doc)

| Schicht | Bodenart | kf |
| --- | --- | --- |
| 0–5 cm Narbe | schwach lehmiger Sand | 4,8 cm/h |
| ab 5 cm | feinsandiger Mittelsand | 14,8 cm/h |
| wirksam, in Reihe | Narbe über Sand, 1 m tief | 13,4 cm/h |

Die kf-Werte sind Kennwerte aus der Bodenart, keine Messung. Ein einfacher Ring-Versickerungstest auf ein bis zwei Parzellen würde sie direkt messen.

## Wo liegt das Modell daneben? {#grenzen}

@callout level=warning title="Badewanne, kein Strömungsmodell"
| Das Modell kennt Wege, aber keine Durchflussmengen. Ein schmaler Durchlass füllt eine große Senke in Wirklichkeit langsamer. Dafür bräuchte es ein 2D-Modell wie LISFLOOD-FP. |

- ±15 cm Geländefehler bedeuten auf dem steigenden Ast etwa ±10 min, nahe dem Scheitel ±15–25 min.
- Ein Pegel (Over) gilt für das ganze Vorland.
- Zäune, Mauern, Sandsäcke und Strukturen schmaler als 2 m fehlen im Geländemodell.
- Bodenwerte gelten einheitlich für das ganze Vorland; Sandbänke und Priel verlagern sich seit der Peilung 2022.
