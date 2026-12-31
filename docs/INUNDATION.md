# Overhaken-Karte: Wasser auf dem Gelände zum gewählten Zeitpunkt (DGM1)

Neben dem Wasserstands-Chart zeigt die Web-App eine Karte der Kolonie
Overhaken (Freizeit-, Sport- und Gartenverein Overhaken e. V., Hütten 101–141,
Elbe im Westen). Für jeden Zeitpunkt der Messung oder Vorhersage zeigt sie,
**wo** und **wie tief** Wasser steht. Gerechnet wird im Browser aus einem
statischen Gelände-Asset, das `inundation.py` einmal erzeugt.

## Daten

| | |
|---|---|
| Gelände | **DGM1 2022**, LGV Hamburg (Laserscanning, 1 m, EPSG:25832, m ü. NHN/DHHN2016, ±15 cm) |
| Bezug | Transparenzportal „Geländemodelle Hamburg – DGM“; ZIP (1,3 GB) auf `archiv.transparenz.hamburg.de`, die alten `daten-hamburg.de`-Links liefern 404 |
| Download | per HTTP-Range nur die 1-km-Kacheln des Ausschnitts (`remotezip`), Cache `out/dgm1/`; im ZIP fehlende Kacheln stehen in `out/dgm1/absent.txt` |
| Gebäude | **LoD2-DE 2026**, LGV Hamburg (CityGML-Kacheln, Grundriss aus ALKIS, Bodenhöhe, Hausnummer falls vergeben), Cache `out/lod2/` |
| Flussbett | **DGM-W 2022 Unter- und Außenelbe**, WSV/WSA Elbe-Nordsee (Laserscan + Fächerecholot, 1 m, EPSG:25832, m NHN/DHHN2016); eine 2,4-GB-GeoTIFF auf kuestendaten.de, per HTTP-Range (`/vsicurl/`) nur der Ausschnitt, Cache `out/dgmw/`; dl-de/zero-2.0 |
| Luftbild | **DOP 2024** (belaubt), LGV-WMS `wms_dop_zeitreihe_belaubt`; 2022 ist Pléiades mit geschlossener Lizenz und wird nicht genutzt |
| Lizenz | Datenlizenz Deutschland – Namensnennung 2.0, © LGV Hamburg |
| Wasserstand | Pegel Over (Messung) und Overwerder-Vorhersage aus `data.json`, cm über PNP → m NHN mit **PNP = −5,098 m NHN** (PEGELONLINE `gaugeZero`, nicht −5,00) |

## Auflösung

| | räumlich | Höhe / Wert | Genauigkeit |
|---|---|---|---|
| Gelände DGM1 | gerechnet in 1 m (Überlaufhöhe, 5,5 Mio. Zellen), Karte in 2 m | 1-cm-Schritte | ±15 cm auf eindeutigen Flächen (Straßen), schlechter unter dichter Vegetation und an Böschungen |
| Wasserstand | ein Punkt (Over, km 605,3), gilt für das ganze Vorland | 1 cm | Zeitschritt der Reihe (10 min) |
| Gebäude LoD2 | Grundriss aus dem Kataster (cm-genau) | Bodenhöhe aus dem DGM | ALKIS-Stand je Gebäude |

Was das für den Zeitpunkt heißt: ±15 cm Höhe entsprechen auf dem steigenden
Ast etwa ±10 min, nahe dem Scheitel eher ±15–25 min. Faustregel: 10 cm mehr
Gelände bedeuten rund 6–8 min späteren Beginn. Strukturen schmaler als ~2 m
(Zäune, Mauern, schmale Gräben) sind nur unscharf oder gar nicht abgebildet.

Fallstricke im DGM1:

* Wasserflächen sind mit glatten Platzhaltern gefüllt (Elbe **2,00 m**,
  Hohendeicher See **1,00 m**). Ungefiltert wirkt die Elbe als künstliche
  2-m-Schwelle. `water_fill_mask` setzt sie auf NaN.
* Das niedersächsische Ufer fehlt (NaN). Die größte NaN-Fläche ist der Strom
  und damit die Wasserquelle.
* Das Flussbett und der Elbstrand unterhalb der Wasserlinie bei der Befliegung
  fehlen. Die Lücke endet am Ufer im Median bei +1,3 m NHN (etwa halbe Tide;
  MThw Over +2,36, MTnw −0,81, NTnw −1,88 m NHN). Gefüllt wird sie aus dem
  **DGM-W 2022** (`inundation.fill_riverbed`, nur im Strom, Seen bleiben NaN).
  Im Überlappungsbereich weicht es im Median um −2 cm vom DGM1 ab
  (5–95 %: −15…+5 cm).

## Elbstrand bei Niedrigwasser

Mit Sohle ist der Strom nicht mehr die Wasserquelle, sondern nur die
**Rinne**: die größte zusammenhängende Fläche des Flussbetts unter
`config.ELBE_RINNE_MAX_M_NHN` (−2,5 m NHN, unter NTnw; `inundation.channel_mask`).
Alle übrigen Zellen des Flussbetts bekommen eine Überlaufhöhe wie das Land.
Die Karte zeigt sie als Elbe, solange Wasser darüber steht, sonst als
**trockenen Elbstrand** (Sand; auch über dem Luftbild, das einen anderen
Tidestand zeigt). Abgeschnittene Kolke und der Priel behalten Stauwasser wie
Senken an Land. Trockenfallende Fläche des Flussbetts im Kartenausschnitt:
etwa 3.000 m² bei +1 m, 8.600 m² bei 0 m, 13.400 m² bei MTnw, 28.300 m² bei
NTnw (NHN). Die Fließzeit über das Flussbett zählt nicht (wie bisher die
Lücke), daher bleiben Überlaufhöhen, Fließzeiten und Gebäude an Land
unverändert; nur 41 Uferzellen unter 1,2 m NHN laufen jetzt bis zu 28 cm
später voll. Grenzen: Peilung 2022, Sandbänke und Priel verlagern sich;
`--no-riverbed` erzeugt das Asset ohne DGM-W.

## Methode

1. **Überlaufhöhe** je Zelle (`inundation.spill_elevation`, Python): Das ist
   der niedrigste Elbe-Wasserstand, bei dem die Zelle über einen
   zusammenhängenden Weg nass wird (Minimax-Pfad, morphologische
   Rekonstruktion durch Erosion, 8er-Nachbarschaft). Senken hinter einem
   Sommerdeich laufen also erst bei dessen Überströmung voll. Das Hinterland
   hinter dem Hauptdeich (Krone ≥ 8 m NHN) bleibt trocken. Gerechnet wird auf
   dem großen Modellausschnitt `INUNDATION_BBOX`, damit die Wasserwege stimmen.
2. **Fließweg** je Zelle (`inundation.travel_distance`, Python): der kürzeste
   Weg vom Strom über Zellen, die zu dem Zeitpunkt schon nass sind. Eine Zelle
   mit Überlaufhöhe *s* wird nur über Zellen mit Überlaufhöhe ≤ *s* erreicht
   (0,1-m-Stufen, 8er-Nachbarschaft, Weg im Strom zählt nicht). Geteilt durch
   v = 0,3 m/s (`config.INUNDATION_FLOW_M_S`) ergibt das die **Fließzeit**.
3. **Wasser zum Zeitpunkt *T*** (im Browser, `web/src/OverhakenMap.tsx`): Eine
   Zelle mit Fließzeit *t* sieht den Wasserstand von *T − t*.
   * **Auflauf:** Das Wasser erreicht die Zelle, sobald das laufende Maximum
     des Wasserstands ihre Überlaufhöhe erreicht hat. Trockener Boden schluckt
     dann zuerst Wasser (**Bodenspeicher**, siehe unten): Es steht erst, wenn
     der Anstieg die Versickerung übersteigt.
   * **Ablauf:** Fällt der Strom, sinkt der Spiegel einer Zelle nur bis auf ihre
     Überlaufhöhe. Was über Priele mit dem Strom verbunden ist, läuft mit der
     Tide ab. Abflusslose Mulden behalten **Stauwasser**, das mit 1 cm/h
     versickert (`config.INUNDATION_DRAIN_M_PER_H`). Nach der Flut ist der Sand
     gesättigt und das Grundwasser steht hoch, das Wasser kommt kaum noch nach
     unten weg. Der Wert ist an eine Beobachtung vor Ort angepasst: In Senken
     stehen nach 12 h meist noch 10–20 cm (Senken im Kartenausschnitt im Median
     26 cm tief). Vorher waren 10 cm/h angenommen; damit waren sie nach knapp
     3 h leer.
     Unter den Außenwasserstand sinkt es nicht.
   * **Formel:** Spiegel = max(Wasserstand, Überlaufhöhe − Versickerung ·
     Stunden seit dem letzten Kontakt zum Strom), Tiefe = Spiegel − Gelände.

**Warum 0,3 m/s:** Gemeint ist flaches Überströmen von Wiese und Parzellen. Nach
Manning *v = h^(2/3) · S^(1/2) / n* mit Wassertiefe h ≈ 0,3 m, Gefälle
S ≈ 1 ‰ und Rauheit n ≈ 0,05 (Gras, Büsche, Zäune) ergibt sich v ≈ 0,28 m/s.
Die übliche Spanne ist 0,1–0,5 m/s, in Prielen bis ~1 m/s. Die Tidewelle in
der Elbe selbst (~5–7 m/s) steckt schon im Pegel Over. Im Kartenausschnitt
liegt die Fließzeit im Median bei 6 min, bei 90 % der Fläche unter 20 min,
höchstens bei 32 min. Da die Tide vor dem Scheitel um 30–70 cm/h steigt,
verschiebt das den Beginn nur leicht.

## Bodenspeicher beim Auflauf

Läuft die Flut über trockenes Land, schluckt der Sandboden zuerst Wasser. Die
Karte rechnet je Zelle (`pondFn` in `OverhakenMap.tsx`), wann Wasser **steht**:

* Versickerung seit dem ersten Kontakt (Philip):
  `I(t) = S·√t + kf·t`, Sorptivität `S = √(2·kf·ψ·n)` (Green-Ampt).
  Gezählt wird nur Zeit mit Verbindung zum Strom (zwischen Stützpunkten
  linear). Der Zeitpunkt, ab dem Wasser steht, wird innerhalb des
  Messintervalls interpoliert (Bisektion), nicht auf Stützpunkte gerundet.
* Speicher: `n · min(Gelände − Grundwasser, 2 m)`. Das Grundwasser folgt der
  Elbe gedämpft: mittlerer Wasserstand der 3 Tage vor dem ersten Kontakt
  (`SOIL_GW_DAYS`). Im Sand ist die Tide nach wenigen Metern weggedämpft,
  mehrtägiger Windstau nicht. Fehlen in diesem Fenster Messwerte (Lücke), gilt
  der letzte Wert vor dem Kontakt.
* Wasser steht, sobald die Tiefe `min(I(t), Speicher)` erreicht, also sobald
  der Anstieg schneller ist als die Versickerung. Danach speist die Elbe nach,
  die Tiefe ist wieder die der Badewanne.
* Erreicht das Wasser eine Zelle nur kurz und flach, versickert alles. Die
  Zelle bleibt an der Oberfläche trocken. Gebäude gelten erst als erreicht, wenn dort Wasser steht.
* Zellen, die schon am Anfang der Kurve nass sind, gelten als gesättigt.
* **Szenarien** (Top-Sturmfluten, Stufen) haben nur ~3 Tage Kurve. Reicht sie
  für das Grundwasser-Fenster nicht, gilt das Mittel ihres ersten Tages; das
  ist schon leicht vom Windstau angehoben, der Speicher also eher zu klein und
  der Effekt eher unterschätzt.
* Der Hover zeigt „Wasser versickert im Boden“ nur, solange der Strom die
  Zelle noch erreicht. Danach heißt es wieder „trocken“.

**Wirkung:** Auf dem steigenden Ast steigt eine Sturmflut mit 30–80 cm/h
schneller, als der Boden versickert (~13 cm/h). Dort steht das Wasser fast
sofort, der Beginn verschiebt sich um höchstens einige Minuten. Wichtig wird
der Boden in den obersten 10–30 cm unter dem Scheitel: Dort steigt das Wasser
langsam, und dünne Wasserfilme versickern. Die Badewanne überschätzt also vor
allem, **ob** die höchsten Parzellen nass werden. Eine Python-Studie mit
synthetischer Sturmtide (880 cm am Pegel Over, ohne Fließzeit) ergab: 2,4 ha
versickern ganz; auf 3,6–3,8 m NHN werden 2 % statt 61 % nass; 349 statt 386
Gebäude im Vorland erreicht. Mit 5 cm/h (lehmiger Oberboden wie im Profil)
wären es nur 0,8 ha.

### Boden: Profil 3488 (LGV Hamburg)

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
`config.SOIL_KF_TOP_M_PER_H`/`SOIL_KF_SAND_M_PER_H` (danach Asset neu
erzeugen).


**Grenzen:**
* Es ist ein Badewannenmodell mit Verbindung und konstanter Fließgeschwindigkeit,
  ohne Durchflussmengen: Ein schmaler Durchlass füllt eine große Senke in
  Wirklichkeit langsamer. Dafür bräuchte es ein 2D-Modell (z. B. LISFLOOD-FP).
* Die Versickerungsrate von Stauwasser (1 cm/h) ist an eine Beobachtung
  angepasst, nicht gemessen, und konstant: Wie lange das Grundwasser nach dem
  Windstau hoch bleibt, ändert sie je Ereignis. Die Bodenparameter
  stammen aus einem Profil von 1988 (Kennwerte, keine Messung) und einer
  Beobachtung zur Narbe; sie gelten einheitlich für das ganze Vorland.
  Eingeschlossene Luft unter der Wasserfront kann die Versickerung senken.
* Die Wasserspiegellage von Over gilt für das ganze Vorland (Over liegt
  gegenüber, km 605,3).
* Zäune, Lauben und Sandsäcke sind nicht im DGM enthalten.

## Gebäude

`buildings.py` lädt die LoD2-Kacheln und nimmt die **53 Gebäude** in
`OVERHAKEN_BBOX` mit Überlaufhöhe < 7 m (Vorland). Das sind mehr als die
41 Hütten, weil LoD2 auch Schuppen zählt; dazu kommt Overwerder Bogen 78.
Hausnummern gibt es kaum, die Lauben haben in ALKIS keine. Jedes Gebäude
bekommt deshalb eine **laufende Nummer** (`nr`, entlang des Deichs von NW nach
SO). Über die ALKIS-Kennung (`alkis_id`) sind die Gebäude den
**Parzellen-Nummern** (100–141) des Lageplans am Vereinsgelände zugeordnet
(`config.OVERHAKEN_PARZELLEN`): rosa Häuser des Plans per Farbe erkannt, affin
und per Thin-Plate-Spline auf die LoD2-Schwerpunkte gelegt (Median-Abstand
~2 m) und am Luftbild geprüft. Die Karte zeigt nur diese **37 Gebäude**
(Schuppen samt zweitem Gebäude auf 114 und Garage, Overwerder Bogen 78 und
Häuser außerhalb der Kolonie entfallen), darunter das Pumpenhaus; je ein
Gebäude trägt die Parzellen 102/103 und 130–132. Im Plan eingezeichnete Häuser
ohne LoD2-Gebäude (133, je ein zweites auf 119 und 126) fehlen; das östliche
der beiden LoD2-Gebäude auf 124 ist ein Nebengebäude und entfällt. Der
Wohnwagen auf **136** fehlt in LoD2 und ist aus dem Luftbild 2024 als Grundriss
nachgezeichnet (`config.OVERHAKEN_MANUELLE_GEBAEUDE`, Bodenhöhe = tiefste
DGM1-Zelle darunter). Je Gebäude stehen Bodenhöhe `base_m` und
Überlaufhöhe `spill_m` (niedrigste im Grundriss) im Asset. Die Karte färbt es
nach der Wassertiefe über der Bodenhöhe ein.

## Web-Karte

- **Zeitpunkt:** Hover im Chart; ein Klick fixiert ihn („fixiert“), der nächste
  Klick löst ihn wieder; ohne beides „jetzt“. Auf Touch-Geräten setzt nur das
  Tippen (fixieren) den Zeitpunkt.
- **Hover auf der Karte:** Wassertiefe (oder „Wasser versickert im Boden“),
  Geländehöhe und Fließzeit an der Stelle.
- **Kartenstile:** Luftbild (Default, DOP 2024), Höhen (Höhenstufen mit
  Schummerung), Atlas (hell, 1-m-Höhenlinien). Die Wahl merkt sich der Browser.
  Fehlt das Luftbild im Asset, zeigt die Karte „Höhen“.
- **Asset** `web/public/overhaken.json` (2-m-Raster des Ausschnitts
  `INUNDATION_VIEW`: Gelände, Überlaufhöhe, Klassen Land/Elbe/sonstiges Wasser,
  Schummerung, Fließzeit in Minuten; Gebäude, Beschriftungen, PNP,
  Versickerung, Bodenparameter `soil`) und `web/public/overhaken_dop.jpg`. Beide sind eingecheckt, der
  Deploy braucht kein Python dafür.

### Weitere Vereine

Über der Karte lässt sich der Verein wählen, Standard ist Overhaken. Jeder
Verein hat ein eigenes Asset (`<key>.json`, `<key>_dop.jpg`), das erst bei
Auswahl lädt, und einen direkten Link:

| Verein | Link | Gebäude | mit Nummer |
|---|---|---|---|
| Freizeit-, Sport- und Gartenverein Overhaken | `?verein=overhaken` oder ohne Parameter | 37 | 37 |
| Sport- und Freizeitverein Overhaken | `?verein=sport-freizeit-overhaken` | 57 | 45 |
| Strandvereinigung Overwärder | `?verein=strandvereinigung` | 131 | 127 |
| FWV Vorwärts | `?verein=fwv-vorwaerts` | 120 | 114 |
| AWV 09 | `?verein=awv-09` | 150 | 0 |
| Alle Vereine | `?verein=all` | 495 | 323 |

„Alle Vereine“ rechnet auf einem 4-m-Raster statt 2 m, damit das Asset klein
bleibt; Überlaufhöhen stammen auch dort aus dem 1-m-Modell. Der Link lässt sich mit einer Flut kombinieren:
`?verein=awv-09#flut=2013-xaver`. Außer bei Overhaken sind die Umrisse
(`config.VEREINE`) nach Luftbild, OSM-Hüttennummern und Vereins-Webseiten
geschätzt, und alle LoD2-Gebäude darin sind gezeigt, auch Schuppen und
Vereinshäuser. Die Hüttennummern stammen aus OpenStreetMap
(© OpenStreetMap-Mitwirkende, ODbL) und sind über die Lage den
LoD2-Gebäuden zugeordnet (`osm_huettennummern.json`).

**„Wasser auf Gelände“ je Verein:** Die Linie im Pegel-Diagramm gilt für den
gewählten Verein. Maßstab ist Overhaken: Bei der Marke 834 cm (St. Pauli
NN+3,0 m) sind im Modell 18 % der Landfläche im Umriss erreicht. Für die anderen
Vereine ist es der Pegelstand, bei dem derselbe Anteil erreicht ist
(`gelaendeCm` in `web/src/vereine.ts`):

| Verein | Marke am Pegel Over | erstes Gebäude erreicht ab |
|---|---|---|
| Freizeit-, Sport- und Gartenverein Overhaken | 834 | 844 |
| Sport- und Freizeitverein Overhaken | 856 | 854 |
| Strandvereinigung Overwärder | 762 | 759 |
| FWV Vorwärts | 805 | 781 |
| AWV 09 | 825 | 756 |

Das sind Modellwerte, abhängig von den geschätzten Umrissen und nicht mit
Beobachtungen der Vereine abgeglichen. „Alle Vereine“ hat keine Marke. Der
Überflutungs-Alarm (GitHub-Issues) nutzt weiter 834 cm.

### Abgleich mit Luftbildern: Sportplatz des FWV Vorwärts

Der Sportplatz liegt in einer Mulde (rund 2,35–2,6 m NHN, Rand 2,95 m). Im Modell
läuft er ab **805 cm** am Pegel Over voll, das sind 59 cm über dem mittleren
Hochwasser. 2016–2025 erreichten das 28 bis 95 Hochwasser im Jahr, meist im
Winter. Danach steht Wasser, bis es mit 1 cm/h versickert ist (höchstens etwa
60 cm, also bis zu 2–3 Tage).

Die Luftbilder der LGV (DOP-Zeitreihen, Flugdatum aus den AdV-Metadaten) bestätigen das:

| Flugdatum | letztes Hochwasser ab 805 cm | Sportplatz im Bild |
|---|---|---|
| 07.04.2018 | 850 cm, 1,6 Tage vorher | **See**, Uferlinie etwa 2,6–2,7 m NHN |
| 30.05.2021 | 817 cm, 3,3 Tage vorher | trocken |
| 11.06.2015 | 815 cm, 7,7 Tage vorher | trocken |
| 01.05.2013, 12.03.2014, 17.03.2016, 31.08.2016, 01.05.2017, 07.06.2019, 18.04.2020, 23.03.2022, 08.05.2024, 19.02.2025, 09.03.2026 | mindestens 15 Tage vorher | trocken |

![Sportplatz am 07.04.2018 unter Wasser, mit Höhenlinien des DGM1](explainer/sportplatz-2018.jpg)

*Luftbild vom 07.04.2018 mit DGM1-Höhenlinien 2,6 m (gelb), 2,7 m (orange) und
2,95 m (rot, Überlaufhöhe). © Freie und Hansestadt Hamburg, LGV, dl-de/by-2.0,
verändert.*

Nicht ausgewertet, weil das Flugdatum fehlt: Bilder von 2011, 2012, Sommer 2013 und 2022
(alle trocken) und 2023 (Platz dunkel, womöglich nass).

Das Modell sagt für den 07.04.2018 2,57 m voraus (2,95 m minus 38 cm). Das
Wasser lief 2018 also nicht schnell ab, sondern etwa mit den angenommenen
1 cm/h oder etwas langsamer. Grenzen: Es ist ein einzelnes Ereignis, das 2,5 h über 805 cm lag, und das
Gelände stammt von 2022. Ob schon ein kurzer Scheitel knapp über 805 cm die Mulde
(rund 1700 m³) ganz füllt, belegen die Bilder nicht; das Modell kennt keine
Durchflussmengen.

## Wassertiefe je Hütte als Tabelle

`scripts/huetten_tiefe.py` rechnet aus `web/public/overhaken.json` (nur
Overhaken, ohne Netz), wie hoch das Wasser bei einem Pegelstand am Pegel Over
(cm über PNP) an jeder Hütte steht:

```bash
uv run python scripts/huetten_tiefe.py                  # Gelände-Marke + BSH-Stufen
uv run python scripts/huetten_tiefe.py 888 930 --csv out/huetten.csv
uv run python scripts/huetten_tiefe.py 930 --fussboden fussboden.csv
```

`--fussboden` nimmt selbst gemessene Fußbodenhöhen (CSV `parzelle,fussboden_cm`,
Höhe über dem Boden an der Hütte) und gibt zusätzlich den Wasserstand über dem
Fußboden aus (negativ = noch Luft). Gerechnet wird statisch am Scheitel: ohne
Fließzeit, Versickerung und Wellen, Gelände ±15 cm.

## Asset erzeugen

Nur nötig, wenn sich Ausschnitt oder Parameter in `config.py` ändern
(`INUNDATION_*`, `SOIL_*`, `OVERHAKEN_BBOX`, `VEREINE`, `DOP_*`):

```bash
uv sync --extra gelaende
uv run python scripts/inundation.py            # einige Minuten, erster Lauf lädt ~35 MB Kacheln
uv run python scripts/inundation.py --no-photo # ohne Luftbild-Download
```

Zum lokalen Testen mit Sturmflut:

```bash
uv run python scripts/export_web.py --demo --demo-surge-cm 220 --out web/public
cd web && npm run dev
```
