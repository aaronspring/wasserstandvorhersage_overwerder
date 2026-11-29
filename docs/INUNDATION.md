# Überflutungs-Zeitpunkte Overhaken / Overwerder (DGM1)

`inundation.py` berechnet für jede 1-m-Zelle des Overwerder Vorlands, **wann**
sie bei einer Tide nass wird, wie lange sie nass bleibt und wie tief das Wasser
steht. Damit lässt sich direkt ablesen, wie die Geländehöhe einer Parzelle
den Zeitpunkt bestimmt.

![Sturmflut 26.10.2026](inundation_overhaken_2026-10-26.png)

![Gelände](inundation_gelaende.png)

![Querprofil A–B](inundation_profil_2026-10-26.png)

![Verlauf stündlich](inundation_verlauf_2026-10-26.png)

![Gebäude mit Nummern](inundation_gebaeude_2026-10-26.png)

## Daten

| | |
|---|---|
| Gelände | **DGM1 2022**, LGV Hamburg (Laserscanning, 1 m, EPSG:25832, m ü. NHN/DHHN2016, ±15 cm) |
| Bezug | Transparenzportal „Geländemodelle Hamburg – DGM“; ZIP (1,3 GB) auf `archiv.transparenz.hamburg.de`, die alten `daten-hamburg.de`-Links liefern 404 |
| Download | per HTTP-Range nur die 1-km-Kacheln des Ausschnitts (`remotezip`), Cache `out/dgm1/` |
| Lizenz | Datenlizenz Deutschland – Namensnennung 2.0, © LGV Hamburg |
| Wasserstand | Pegel Over, cm über PNP → m NHN mit **PNP = −5,098 m NHN** (PEGELONLINE `gaugeZero`, nicht −5,00) |

| Gebäude | **LoD2-DE 2026**, LGV Hamburg (CityGML-Kacheln, Grundriss aus ALKIS, Bodenhöhe, Hausnummer falls vergeben) |

## Auflösung

| | räumlich | Höhe / Wert | Genauigkeit |
|---|---|---|---|
| Gelände DGM1 | 1 m × 1 m Raster (gerechnet wird voll in 1 m, 5,5 Mio. Zellen; das GIF zeigt 2 m) | gespeichert in 1-cm-Schritten | ±15 cm auf eindeutigen Flächen (Straßen), schlechter unter dichter Vegetation, an Böschungen und unter Brücken |
| Wasserstand Over | ein Punkt (km 605,3), gilt für das ganze Vorland | 1 cm, Rohdaten minütlich → 5-min-Mittel | Zeitauflösung des Ergebnisses 5 min |
| Gebäude LoD2 | Grundriss aus dem Kataster (cm-genau) | Bodenhöhe aus dem DGM | ALKIS-Stand je Gebäude (`Grundrissaktualitaet`) |

Was das für den Zeitpunkt heißt: Eine Höhenunsicherheit von ±15 cm
entspricht auf dem steigenden Ast etwa ±10 min, nahe dem Scheitel eher
±15–25 min. Strukturen schmaler als ~2 m, etwa Gartenzäune, Mauern oder
schmale Gräben, sind im 1-m-Raster nur unscharf oder gar nicht abgebildet.

Fallstricke im DGM1:

* Wasserflächen sind mit glatten Platzhaltern gefüllt (Elbe **2,00 m**,
  Hohendeicher See **1,00 m**). Ungefiltert wirkt die Elbe als künstliche
  2-m-Schwelle. `water_fill_mask` setzt sie auf NaN.
* Das niedersächsische Ufer fehlt (NaN). Die größte NaN-Fläche ist der Strom
  und damit die Wasserquelle.

## Methode

1. **Überlaufhöhe** je Zelle: Das ist der niedrigste Elbe-Wasserstand, bei dem
   die Zelle über einen zusammenhängenden Weg nass wird (Minimax-Pfad,
   morphologische Rekonstruktion durch Erosion, 8er-Nachbarschaft). Senken
   hinter einem Sommerdeich laufen also erst bei dessen Überströmung voll.
   Das Hinterland hinter dem Hauptdeich (Krone ≥ 8 m NHN) bleibt trocken.
2. **Auflauf**: In der Sturmtide (Tnw vor bis Tnw nach dem Scheitel) wird
   eine Zelle nass, sobald `h(t) ≥ Überlaufhöhe` gilt. Daraus ergeben sich
   Beginn und maximale Tiefe. Die Berechnung ist vektorisiert (laufendes
   Maximum + `searchsorted`), ~10 s für 5,5 Mio. Zellen.
3. **Ablauf**: Fällt der Strom, sinkt der Spiegel einer Zelle nur bis auf ihre
   Überlaufhöhe (Spiegel = `max(h, Überlaufhöhe − Ablaufrate · Δt)`). Was über
   Priele mit dem Strom verbunden ist, läuft mit der Tide ab. Abflusslose
   Mulden behalten **Stauwasser** bis zu ihrer Schwelle (`residual_depth`).
   `--drain-cm-h` lässt es mit fester Rate sinken (Siele/Versickerung,
   Default 0). Unter den Außenwasserstand sinkt es nicht, weil das Siel dann
   geschlossen ist. `depth_at` liefert die Tiefenkarte für einen beliebigen
   Zeitpunkt.
4. **Auswertung** über `OVERHAKEN_BBOX` (Vorland: Überlaufhöhe < 7 m),
   gruppiert in 0,1-m-Höhenklassen → `hoehe_zeitpunkt.csv`.

Grenzen: Es ist ein Badewannenmodell ohne Fließwiderstand und Einströmzeit, der
Beginn ist also der **früheste** mögliche Zeitpunkt. Der Ablauf über Priele
erfolgt ebenfalls sofort, und die Ablaufrate von Stauwasser ist unbekannt und
deshalb nur ein Parameter. Die Wasserspiegellage
von Over gilt für das ganze Vorland (Over liegt gegenüber, km 605,3). Zäune,
Lauben und Sandsäcke sind nicht im DGM enthalten. Archivdaten vor 2019-11
könnten einen anderen PNP haben (`--gauge-zero`).

## Bodenspeicher beim Auflauf (optional, `--soil`)

Läuft die Flut über trockenes Land, schluckt der Boden zuerst Wasser. Das
Badewannenmodell ignoriert das. Mit `--soil` steht Oberflächenwasser erst, wenn
das Wasser schneller steigt, als der Boden versickern kann (Ponding-Kriterium),
höchstens bis der Porenraum über dem Grundwasser voll ist. Danach speist die
Elbe nach, die Tiefe ist wieder die der Badewanne. Erreicht das Wasser eine
Zelle nur kurz und flach, versickert alles: Die Zelle bleibt an der
Oberfläche trocken (`soaked`).

* Versickerung (Philip): `I(t) = S·√t + kf·t`, Sorptivität
  `S = √(2·kf·ψ·n)` (Green-Ampt, Saugspannung ψ = 5 cm, Sand)
* Speicher: `n · min(z − Grundwasser, 2 m)`
* Grundwasser folgt der Elbe gedämpft: Mittel des Over-Wasserstands der
  3 Tage vor der Sturmtide (`--gw-days`, oder fest per `--groundwater`).
  Im Sand ist die Tide nach wenigen Metern weggedämpft, mehrtägiger Windstau
  nicht. Ein einheitlicher Wert für das ganze Vorland.

### Boden Overhaken: Profil 3488 (LGV Hamburg)

**Quelle:** WFS „Bodenkunde Horizonte Profile“ des LGV Hamburg,
`https://geodienste.hamburg.de/HH_WFS_Bodenkunde`, Feature-Typen
`app:bodenkunde_profil` (Bohrpunkt) und `app:bodenkunde_horizont`
(Schichten). Abfrage für den Modellausschnitt:

```text
https://geodienste.hamburg.de/HH_WFS_Bodenkunde?SERVICE=WFS&VERSION=2.0.0
  &REQUEST=GetFeature&TYPENAMES=app:bodenkunde_horizont
  &NAMESPACES=xmlns(app,http://www.deegree.org/app)
  &BBOX=571500,5919000,575500,5923000,urn:ogc:def:crs:EPSG::25832
  &OUTPUTFORMAT=text/csv
```

**Bohrpunkt** (`a_objectid` 3488):

| | |
|---|---|
| Lage | 573225 / 5921586 (EPSG:25832), mitten in den Parzellen Overhaken |
| Datum | 28.09.1988 |
| Aufschluss | Pürckhauer-Linnemann-Bohrung (Bohrstock, keine Grube) |
| Höhe | 4,0 m NN |
| Relief / Nutzung | ebener Tiefenbereich (Senkenbereich) / Wiese |
| Standard | Bodenkundliche Kartieranleitung KA3 (1982–1993) |

**Horizonte** (`SOIL_PROFILE_3488` in `config.py`):

| Tiefe | Horizont | Bodenart | Lagerung | LK | nFK | FK | kf (cm/d) |
|---|---|---|---|---|---|---|---|
| 0–17 cm | M-Ah | Sl2, schwach lehmiger Sand | Ld2 | 18 % | 18 % | 25 % | 98–134 |
| 17–200 cm | Go-M | mSfs, feinsandiger Mittelsand | Ld2 | 32 % | 7 % | 11 % | 340–372 |

LK = Luftkapazität (Poren, die bei Feldkapazität mit Luft gefüllt sind, also
Wasser aufnehmen können), nFK/FK = (nutzbare) Feldkapazität, alle in Vol-%.
kf = gesättigte Wasserleitfähigkeit bei Trockenrohdichte bzw. Lagerungsdichte.

**Gemessen und abgeleitet:** In der Bohrung angesprochen wurden Bodenart,
Horizontgrenzen, Farbe, Feuchte, Lagerung und Durchwurzelung. LK, nFK, FK und
kf sind **Kennwerte**, die der Datensatz nach KA aus Bodenart und
Lagerungsdichte zuordnet (auch als Klassen wie „sehr hoch“ geführt). Sie sind
keine Labor- oder Feldmessung. „M“ markiert umgelagertes Material, „Go“
schwankendes Grundwasser. Einen dauerhaft reduzierten Gr-Horizont gibt es bis
2 m nicht, das Grundwasser steht also meist tiefer als ~2 m NN.

**Beobachtung vor Ort (2026):** Unter der Grasnarbe ist schon nach
**~5 cm** Sand, nicht erst nach 17 cm (`SOIL_TOP_M`). Die Narbe bekommt die
Kennwerte des Ah, darunter gilt der Sand.

**Ableitung der Modellparameter** (`config.py`, über 1 m Befeuchtungstiefe):

| Parameter | Rechnung | Wert |
|---|---|---|
| kf Narbe | Mittel 98–134 cm/d | 4,8 cm/h |
| kf Sand | Mittel 340–372 cm/d | 14,8 cm/h |
| kf wirksam | in Reihe: 1 / (0,05/4,8 + 0,95/14,8) | **13,4 cm/h** |
| Porenraum n | 0,05 · 18 % + 0,95 · 32 % | **0,31** |
| Saugspannung ψ | Literaturwert Sand (Rawls et al. 1983) | 5 cm |
| Speichertiefe max. | Profiltiefe ohne Gr | 2 m |

Die dünne Narbe bremst kaum, der Sand bestimmt die Versickerung.

Die übrigen Profile im Ausschnitt (3776 von 1986, drei von 2017) liegen
hinter dem Hauptdeich in Flusskleimarsch (Ton, Grundwasser 70–80 cm unter
Flur) und gelten nicht für das Vorland.

**Prüfen vor Ort:** Ein einfacher Versickerungstest (Ring oder Rohr ein paar
cm eindrücken, Wasser einfüllen, Absinken pro Zeit messen) auf ein bis zwei
Parzellen würde kf direkt messen. Das Ergebnis gehört nach
`SOIL_KF_M_PER_H` bzw. `--soil-kf-cm-h`.

**Ergebnis** (synthetische Sturmtide wie `--demo`, Grundwasser ≈ 1,1 m NHN):

| Scheitel | kf | Verzögerung des Beginns | an der Oberfläche trocken statt nass |
|---|---|---|---|
| 957 cm (4,47 m NHN) | 5 cm/h | 0 min bis 4,4 m, dort 5 min | 0,2 ha; Klasse 4,4 m: 23 % statt 45 % nass |
| 957 cm | 15 cm/h | ≤ 5 min | Klasse 4,2 m: 87 % statt 100 %; 4,4 m fast ganz trocken |
| 957 cm | 40 cm/h | 5–10 min ab 3,6 m | 3,6 ha; Klasse 4,0 m: 17 % statt 100 % |
| 880 cm (3,70 m NHN) | 5 cm/h | 0 min bis 3,4 m, dort 5 min | 0,8 ha; Klasse 3,6 m: 41 % statt 61 % nass |
| 880 cm | 15 cm/h | ≤ 5 min | 2,9 ha; Klasse 3,6 m: 2 % statt 61 %; 331 statt 386 Gebäude erreicht |
| **880 cm** | **13,4 cm/h (Default, 5 cm Narbe)** | ≤ 5 min | 2,4 ha; Klasse 3,6 m: 2 % statt 61 %; 349 statt 386 Gebäude erreicht |
| **957 cm** | **13,4 cm/h (Default)** | ≤ 5 min | 0,5 ha; Klasse 4,2 m: 94 % statt 100 %; 4,4 m: 1 % statt 45 % |

Auf dem steigenden Ast steigt die Sturmflut mit 30–80 cm/h deutlich schneller,
als der Boden versickert (5–13 cm/h). Dort steht das Wasser sofort, der
Beginn ändert sich kaum. Wichtig wird der Boden nur in den obersten
10–30 cm unter dem Scheitel: Dort steigt das Wasser langsam, und dünne
Wasserfilme versickern. Die Badewanne überschätzt also vor allem, **ob** die
höchsten Parzellen nass werden, kaum **wann**. Bei kf ≥ 15 cm/h (sandiger
Oberboden ohne Lehmanteil, wie mit 5 cm Narbe) wächst dieser Randbereich deutlich:
die Parzellen in den obersten ~20 cm unter dem Scheitel bleiben dann fast
durchweg trocken.

Grenzen: Ein Profil von 1988 (plus die Beobachtung zur Narbe) gilt für das
ganze Vorland, und seine kf- und LK-Werte sind Kennwerte, keine Messungen. Aufschüttungen in den
Gärten, Wege und versiegelte Flächen sind nicht abgebildet. Nachströmen in
dünnen Schichten über Gras (Fließwiderstand) fehlt weiterhin, das würde die
Front zusätzlich bremsen. Eingeschlossene Luft unter der Wasserfront kann die
Versickerung dagegen senken. Zeitauflösung 5 min. Ohne Beobachtungen ist das
nicht kalibriert.

## Gebäude

`buildings.py` lädt die LoD2-Kacheln (Cache `out/lod2/`) und nimmt die
**502 Gebäude im Vorland**, also alle mit Überlaufhöhe < 7 m. Hausnummern
gibt es dort kaum: ALKIS führt nur **4** davon mit Adresse (Overwerder Bogen
32/76/78/80), die Lauben und Wochenendhäuser haben keine. Jedes Gebäude
bekommt deshalb eine **laufende Nummer** (`nr`, entlang des Deichs von NW
nach SO). Wo eine Hausnummer existiert, steht sie zusätzlich in der Karte
(rot) und in `gebaeude.csv`. Die ALKIS-Kennung (`alkis_id`) bleibt für den
Abgleich erhalten, z. B. mit einer Parzellenliste des Vereins.

Je Gebäude (`gebaeude.csv`): Bodenhöhe `base_m`, Überlaufhöhe `spill_m`
(niedrigste im Grundriss), `onset` (Wasser erreicht das Gebäude, MEZ),
`onset_min_rel_peak`, `hours_wet` und `depth_m` (Scheitel über
Bodenhöhe). Die Grafiken zeigen die Grundrisse überall. `gebaeude.png` ist
die nummerierte Detailkarte, eingefärbt nach Beginn, und im Querprofil sind
die geschnittenen Gebäude eingezeichnet.

Sturmflut 26.10.2026: 491 von 502 Gebäuden erreicht das Wasser, im Median
**115 min vor dem Scheitel** (Spanne 180–15 min), bei einer mittleren
Wassertiefe von **1,0 m** über Bodenhöhe (max. 2,1 m). Trocken bleiben die
höher gelegenen Gebäude am Overwerder Bogen (76/78/80, Bodenhöhe 4,6–4,9 m).

## Ergebnis Sturmflut 26.10.2026

Scheitel 957 cm PNP = 4,47 m NHN um 04:50 MEZ (Over). Auswertefläche 44 ha,
davon 95 % nass. Am Ende der Sturmtide stehen noch auf **6,6 ha** Stauwasser,
meist flache Pfützen (Median 7 cm) und vereinzelt abflusslose Gräben bis
1,8 m. Die nasse Dauer zählt Stauwasser bis zum Ende der Sturmtide mit.

| Gelände [m NHN] | Beginn vor Scheitel | nass | max. Tiefe |
|---|---|---|---|
| 2,0 | 4 h 20 min | 7,6 h | 2,4 m |
| 2,6 | 3 h 45 min | 6,0 h | 1,8 m |
| 3,0 | 3 h 20 min | 5,2 h | 1,4 m |
| 3,4 | 2 h 55 min | 4,0 h | 1,0 m |
| 3,8 | 2 h 25 min | 3,0 h | 0,6 m |
| 4,2 | 1 h 45 min | 1,7 h | 0,2 m |
| 4,4 | 1 h 20 min | 0,7 h | 0,05 m (80 % nass) |

Faustregel: Auf dem steigenden Ast bedeuten **10 cm mehr Gelände rund
6–8 min späteren Beginn und ~15 min weniger nasse Zeit**. Nahe dem Scheitel
steigt das Wasser langsamer, sodass 10 cm dort 10–15 min ausmachen und
darüber entscheiden, ob eine Parzelle überhaupt nass wird. Zum Vergleich
liegt die Marke „Wasser auf dem Gelände“ (834 cm am Pegel Over) bei
3,24 m NHN, also mitten in der typischen Parzellenhöhe von 3,0–3,6 m.

## Aufruf

```bash
uv sync --extra gelaende
uv run python inundation.py --recent --animate          # höchste Tide der letzten 31 Tage + GIF
uv run python inundation.py --recent --drain-cm-h 10    # Stauwasser sinkt 10 cm/h
uv run python inundation.py --data web/public/data.json # aktuelle Vorhersage
uv run python inundation.py --event 2013-12-06          # PEGELONLINE-Archiv
uv run python inundation.py --demo --peak-cm 960        # synthetisch
uv run python inundation.py --demo --peak-cm 957 --soil # mit Bodenspeicher
```

Ausgabe in `out/inundation/`: Grafiken `inundation.png` (Übersicht),
`gelaende.png`, `profil.png` (Querprofil A–B, Auf- und Ablauf), `verlauf.png`
(stündliche Tiefenkarten −3 h … +4 h), mit `--animate` `animation.gif`
(10-min-Schritte, ~1 min Rechenzeit). Daten: `hoehe_zeitpunkt.csv`,
`spill_m_nhn.tif`, `onset_min_rel_peak.tif`, `hours_wet.tif`, `max_depth_m.tif`,
`residual_depth_m.tif`, `gebaeude.csv`; `gebaeude.png` (nummerierte
Gebäudekarte). Mit `--soil` zusätzlich `vergleich_boden.csv` (je
0,2-m-Höhenklasse nasser Anteil und Beginn ohne/mit Boden).
Mit `--soil --animate` außerdem `animation_boden.gif`: Badewanne und
Bodenspeicher nebeneinander, orange = versickert (ohne Boden nass, mit Boden
trocken). `--no-buildings` lässt den LoD2-Teil weg
(GeoTIFF, EPSG:25832, z. B. in QGIS über ein Luftbild legen).
