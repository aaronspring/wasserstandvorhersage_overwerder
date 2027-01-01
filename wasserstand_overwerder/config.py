"""Statische Konfiguration: Orte, Stationsnamen, Modell-Defaults."""

# Elbe-Kilometrierung (km waechst stromab)
ELBE_KM = {
    "zollenspieker": 598.3,
    "over": 605.3,  # Messpegel direkt gegenueber Overwerder
    "overwerder": 605.3,  # Zielort: Overwerder
    "st_pauli": 623.1,
}

# Messluecken: Beobachtungen werden nur ueber Luecken bis zu dieser Laenge auf
# das 1-min-Raster interpoliert. Laengere Luecken (Pegelausfall) bleiben NaN,
# sonst fittet die Kalibrierung gegen eine erfundene Gerade.
OBS_MAX_GAP_MINUTES = 30.0
# Fenster der Bias-Korrektur: eine volle M2-Tideperiode (12,42 h). Ein halber
# Zyklus (6 h) mittelt nur Flut oder nur Ebbe und verschlechtert die Vorhersage.
BIAS_WINDOW_H = 12.42
# Tide-Bias: Fehler der letzten BIAS_TIDES Hoch- und Niedrigwasser getrennt
# gemittelt (model.tide_bias). Ein Mittel ueber die ganze Tide traegt den
# Niedrigwasser-Fehler in den Scheitel. BIAS_WINDOW_H ist nur noch der Rueckfall.
BIAS_TIDES = 2
# Die Korrektur gilt voll am Hoch-/Niedrigwasser und klingt ueber diesen Anteil
# des Tidenhubs auf 0 ab: Der Modellfehler sitzt dicht an den Scheiteln, dazwischen
# ist er klein (docs/CAVEAT.md).
BIAS_FADE = 0.3
# Modell- und Messscheitel werden in diesem Abstand um das Extrem verglichen.
EXTREME_WINDOW_MINUTES = 90

# PEGELONLINE-Stationsnamen (REST-API v2, Zeitreihe "W" in cm ueber PNP)
PEGELONLINE_BASE = "https://www.pegelonline.wsv.de/webservices/rest-api/v2"
PEGELONLINE_STATIONS = {
    "zollenspieker": "ZOLLENSPIEKER",
    "st_pauli": "HAMBURG ST. PAULI",
    "over": "OVER",
}

# PEGELONLINE-Langzeitarchiv ("Download langfristiger Wasserstaende (Rohdaten)
# ab dem 1.1.2000"): minuetliche, ungeprueft Rohdaten seit 2000-01-01 als
# ZIP mit CSV (timestamp;value). Zeitstempel in gesetzlicher Zeit (MEZ/MESZ),
# Werte in cm ueber PNP. Nur fuer WSV-Pegel verfuegbar; HPA-Pegel wie
# HAMBURG ST. PAULI sind NICHT im Archiv (nur rollierende 31 Tage per REST).
PEGELONLINE_WEB_BASE = "https://pegelonline.wsv.de/gast"
PEGELONLINE_HISTORY_PARAMETER = "W"
# Stations-UUIDs (identisch mit REST-API-v2-"uuid") fuer das Langzeitarchiv.
PEGELONLINE_STATION_UUIDS = {
    "zollenspieker": "3de8ea26-ab29-4e46-adad-06198ba2e0b7",
    "over": "b02ce5c0-64e9-4d24-90b9-269a28a1e9f9",
    "st_pauli": "d488c5cc-4de9-4631-8ce1-0db0e700b546",
}
# Zeitzone der gesetzlichen Zeit in den Archiv-CSV (MEZ/MESZ mit Sommerzeit).
PEGELONLINE_HISTORY_TZ = "Europe/Berlin"
# Pegel mit Langzeitarchiv (WSV). HPA-Pegel wie st_pauli haben keins und
# liefern nur die rollierenden 31 Tage der REST-API.
PEGELONLINE_ARCHIVE_STATIONS = ("zollenspieker", "over")
# Hugging-Face-Dataset, in dem das Parquet-Archiv gehostet wird.
PEGELONLINE_HF_REPO = "aaronspring/elbe-pegel-over-zollenspieker-minutely-since-2000"
# Vorhersage-Archiv (fcarchive.py). Eigenes Dataset: anderes Schema, und
# read_parquet auf das Pegel-Dataset liest dort alle Dateien.
FORECAST_HF_REPO = "aaronspring/elbe-overwerder-wasserstandsvorhersagen"
# Messungen St. Pauli dazu: so viele Tage holt jeder Lauf nach. Der Pegel hat kein
# Langzeitarchiv, PEGELONLINE loescht nach 31 Tagen.
FORECAST_OBS_DAYS = 8

# BSH WaterLevelForecast (OGC API Features, CC BY 4.0)
BSH_BASE = "https://gdi.bsh.de/ldproxy/rest/services/WaterLevelForecast"
# Namensmuster, um die Stationen in den BSH-Features wiederzufinden
# (Feld-/Collectionnamen werden zur Laufzeit per Discovery ermittelt).
BSH_STATION_PATTERNS = {
    "zollenspieker": ("zollenspieker",),
    "st_pauli": ("st. pauli", "st.pauli", "st pauli", "sankt pauli"),
}
# Feature-Felder mit dem Zeitstempel der BSH-Vorhersage (erstes belegtes gilt).
BSH_RUN_TIME_KEYS = ("forecast_timestamp",)
# Falls die BSH-Vorhersage nicht in cm ueber PNP kommt: hier Offset in cm
# eintragen (wert_cm_pnp = wert_roh_cm + datum_offset_cm). Mit
# `python scripts/forecast.py --explore` Rohdaten inspizieren.
BSH_DATUM_OFFSET_CM = {
    "zollenspieker": 0.0,
    "st_pauli": 0.0,
}

# --- Sturmflut-Bezugshoehen am Pegel HAMBURG ST. PAULI ----------------------
# Die amtliche BSH-Sturmflut-Klassifikation und die Overwerder-Marke "Wasser auf
# dem Gelaende" beziehen sich auf den Pegel St. Pauli, NICHT auf Over. Quelle:
# Sturmfluttafel der Siedlung Overwerder (docs/sturmfluttafel_overwerder.jpeg).
ST_PAULI_PNP_NN_M = -5.00  # PNP = NN - 5,00 m (wie bei allen Tideelbe-Pegeln)
ST_PAULI_MThw_NN_M = 2.09  # mittleres Tidehochwasser (MThw) am Pegel St. Pauli
# Marke, ab der bei Overwerder Wasser auf dem Gelaende steht (St.-Pauli-Bezug).
WASSER_AUF_GELAENDE_NN_M = 3.00
# Dieselbe Marke, auf den Pegel Over uebersetzt (cm ueber PNP). Ergebnis der
# St.-Pauli-Ausrichtung ueber Datums-Anker (sturmflut.align_to_stpauli, siehe
# docs/STURMFLUT_EDA.md). Als Referenzlinie im Web-Chart genutzt.
WASSER_AUF_GELAENDE_OVER_CM = 834.0
# BSH-Nordsee-Stufen als Aufschlag auf das St.-Pauli-MThw (m ueber MThw).
BSH_STUFEN_UEBER_MThw_M = {
    "Sturmflut": 1.5,
    "schwere Sturmflut": 2.5,
    "sehr schwere Sturmflut": 3.5,
}
# Dieselben BSH-Klassen, auf den Pegel Over uebersetzt (untere Schwelle je
# Stufe, cm ueber PNP) — analog zu WASSER_AUF_GELAENDE_OVER_CM das Ergebnis der
# St.-Pauli-Ausrichtung (sturmflut.over_thresholds, siehe docs/STURMFLUT_EDA.md).
# Als Referenzlinien im Web-Chart genutzt (Default aus, da weit ueber Normaltide).
STURMFLUT_STUFEN_OVER_CM = {
    "Sturmflut": 888.0,
    "schwere Sturmflut": 979.0,
    "sehr schwere Sturmflut": 1069.0,
}
# Datums-Anker zur Ausrichtung Over <-> St. Pauli: amtliche St.-Pauli-Scheitel
# (m ueber NN) bekannter Sturmfluten aus der Sturmfluttafel. Nur Ereignisse ab
# 2000, die auch in der Over-Langzeitreihe liegen. Zusammen mit dem MThw-Paar
# (St.-Pauli-MThw <-> Over-MThw) ergibt sich ein linearer Zusammenhang, mit dem
# die St.-Pauli-Schwellen in cm ueber PNP am Pegel Over uebersetzt werden.
ST_PAULI_ANKER_NN_M = {
    "2007-11-09": 5.65,  # Tilo
    "2013-12-06": 6.09,  # Xaver
    "2014-10-22": 4.17,  # Sturmflut Okt. 2014
}

# Plausibler Wertebereich fuer Tideelbe-Wasserstaende in cm ueber PNP
# (PNP = NHN - 5,00 m): grob 100..1100 cm. Dient der Einheiten-Pruefung.
PLAUSIBLE_CM_PNP = (50.0, 1300.0)

# GitHub-Repo mit Quellcode und Pipeline (Doku-Links, HF-Dataset-Card).
GITHUB_REPO_URL = "https://github.com/aaronspring/wasserstandvorhersage_overwerder"

# Historische Sturmflut-Scheitel am Pegel Over (cm ueber PNP), Raenge 1/3/5/10.
# Einzige Quelle fuer Plot (plot.py) und Web-Export (webexport.py); die volle
# Tabelle samt Methodik steht in docs/TOP_10_STURMFLUTEN.md.
STURMFLUT_DOC = "docs/TOP_10_STURMFLUTEN.md"
STURMFLUT_DOC_URL = f"{GITHUB_REPO_URL}/blob/main/{STURMFLUT_DOC}"
# Sturmflut-EDA (Haeufigkeit/Saison/Trend + "Wasser auf dem Gelaende"); im
# Web-Chart als Link hinter der Gelaende-Linie verknuepft.
STURMFLUT_EDA_DOC = "docs/STURMFLUT_EDA.md"
STURMFLUT_EDA_DOC_URL = f"{GITHUB_REPO_URL}/blob/main/{STURMFLUT_EDA_DOC}"
# Die juengsten Sturmfluten mit Replay-Links; im Web-Chart neben Top-10 verlinkt.
LETZTE_STURMFLUTEN_DOC = "docs/LETZTE_STURMFLUTEN.md"
LETZTE_STURMFLUTEN_DOC_URL = f"{GITHUB_REPO_URL}/blob/main/{LETZTE_STURMFLUTEN_DOC}"
WEB_APP_URL = "https://aaronspring.github.io/wasserstandvorhersage_overwerder/"
STURMFLUT_SCHEITEL_CM = {
    1: (1114, "2013-Xaver"),
    3: (1067, "2007-Tilo"),
    5: (1060, "2023-Zoltan"),
    10: (1008, "2008-Emma"),
}
# Alle Top-10-Ereignisse mit Scheitelzeit (gesetzliche Zeit Europe/Berlin, aus
# docs/TOP_10_STURMFLUTEN.md) und Name nach der Konvention Jahr-Sturmname
# (deutsche Tiefnamen); fuer die Ereignis-Kurven der Overhaken-Karte
# (export_surge_events.py -> web/public/surge_events.json) und die
# Animations-Links der Doku (Web-App-URL mit #flut=<Name klein>, z. B. 2013-xaver;
# alte Rang-Links #flut=<Rang> gehen weiter).
STURMFLUT_TOP10 = {
    1: ("2013-12-06 06:31", "2013-Xaver"),
    2: ("2022-02-19 05:41", "2022-Zeynep"),
    3: ("2007-11-09 15:51", "2007-Tilo"),
    4: ("2017-10-29 09:38", "2017-Herwart"),
    5: ("2023-12-22 11:05", "2023-Zoltan"),
    6: ("2002-01-29 04:01", "2002-Jennifer"),
    7: ("2000-01-30 09:54", "2000-Kerstin"),
    8: ("2015-01-11 07:25", "2015-Felix"),
    9: ("2022-01-30 00:49", "2022-Nadia"),
    10: ("2008-03-01 19:50", "2008-Emma"),
}
# Ein echtes, typisches Ereignis je Schwelle (Klick auf die Linie im Chart bzw.
# #flut=<Schluessel>): ein benannter Sturm mit Over-Scheitel knapp ueber der
# Schwelle (Archiv-Auswertung tidal_highs, Over 2000-2026).
STURMFLUT_TYPISCH = {
    "Wasser auf Gelände": ("2018-01-18 05:03", "2018-Friederike"),  # 845 cm
    "Sturmflut": ("2024-01-24 16:30", "2024-Jitka"),  # 912 cm
    "schwere Sturmflut": ("2020-02-10 17:20", "2020-Sabine"),  # 996 cm
    "sehr schwere Sturmflut": ("2022-02-19 05:41", "2022-Zeynep"),  # 1110 cm
}
# Namen fuer docs/LETZTE_STURMFLUTEN.md (update_recent_surges.py): Tag des
# Scheitels (gesetzliche Zeit) -> Jahr-Sturmname. Ohne Eintrag heisst das
# Ereignis nach seinem Datum. Namen muessen eindeutig sein (Replay-Link): zwei
# Sturmfluten desselben Sturms durchnummerieren.
STURMFLUT_NAMEN = {
    "2025-10-05": "2025-Detlef",
    "2025-10-24": "2025-Joshua-1",
    "2025-10-26": "2025-Joshua-2",
    "2026-10-26": "2026-Manja",
}
# Ausschnitt je Ereignis: so lange vor dem Scheitel, dass Vortiden und
# Versickerung in der Karte stimmen; danach so lang, dass die Animation
# (Scheitel -12 h ... +12 h) Ablaufen und Versickern zeigt.
SURGE_EVENT_BEFORE_H = 72
SURGE_EVENT_AFTER_H = 12

HTTP_TIMEOUT = 30  # Sekunden
# BSH-Abruf bei Verbindungsfehler oder 5xx wiederholen: sofort, dann nach 10, 20, 40
# und 80 s. Ohne BSH-Kurve bricht der Deploy ab, samt Ueberflutungs-Alarm.
BSH_RETRIES = 5
BSH_BACKOFF_S = 5
USER_AGENT = "wasserstandvorhersage-overwerder/0.1 (github.com/aaronspring)"

# --- Gelaende / Ueberflutungs-Zeitpunkte (inundation.py) --------------------
# PNP des Pegels Over in m ueber NHN (PEGELONLINE gaugeZero, gueltig ab
# 2019-11-01). Nicht -5,00 wie die generische Tideelbe-Konvention: die 9,8 cm
# Unterschied verschieben den Ueberflutungsbeginn um mehrere Minuten.
OVER_PNP_NHN_M = -5.098
# DGM1 2022 (LGV Hamburg, 1-m-Raster, GeoTIFF-Kacheln 1x1 km im ZIP, 1,3 GB).
# Die alten daten-hamburg.de-Links liefern 404; das Transparenzportal verweist
# auf diese Archiv-Kopie. Datenlizenz Deutschland - Namensnennung 2.0.
DGM1_URL = (
    "https://archiv.transparenz.hamburg.de/hmbtgarchive/HMDK/"
    "dgm1_hh_2022-04-30_258334_snap_1.zip"
)
# Flussbett: DGM-W 2022 Unter- und Aussenelbe (WSV/WSA Elbe-Nordsee, Laserscan
# + Faecherecholot, 1-m-Raster, EPSG:25832, m NHN/DHHN2016), eine 2,4-GB-GeoTIFF
# (128er-Bloecke) auf kuestendaten.de; gelesen wird per HTTP-Range nur der
# Ausschnitt. Fuellt die Elbe-Luecke des DGM1 (dort Wasserlinie der Befliegung,
# etwa halbe Tide), damit die Karte bei Niedrigwasser den trockenfallenden
# Elbstrand zeigt. Lizenz: Datenlizenz Deutschland - Zero 2.0.
DGMW_URL = (
    "https://www.kuestendaten.de/media/zdm/portaltideelbe/Allgemeine_Informationen/"
    "Archiv/GIS/DGM-W_Unterelbe_2022_1x1m/Geotiff/"
    "DGM-W_2022_Unter-_und_Aussenelbe_GeoTiff_1x1m.tif"
)
# Wasserquelle der Ueberlaufhoehe: Fahrrinne/Strom = Flussbett unter dieser
# Hoehe (m NHN). Liegt unter NTnw an Over (-1,88 m NHN), fuehrt also bei jeder
# Tide Wasser; alles darueber faellt je nach Wasserstand trocken.
ELBE_RINNE_MAX_M_NHN = -2.5
# Modellausschnitt (EPSG:25832): Overwerder Vorland zwischen Hauptdeich und
# Elbe samt Strom als Wasserquelle.
INUNDATION_BBOX = (572400.0, 5919900.0, 574800.0, 5922200.0)
# Auswerteflaeche: Huetten 100-141 des Freizeit-, Sport- und Gartenvereins
# Overhaken e. V. (zwischen Priel und Overwerder Hauptdeich, um 53.4356 N /
# 10.1067 E). Gebaeude der Web-Karte werden nur hier ausgewertet.
OVERHAKEN_BBOX = (573390.0, 5921160.0, 573600.0, 5921420.0)
# Parzellen-Nummern der Kolonie laut Lageplan-Schild am Vereinsgelaende
# (Foto Nov. 2026), je LoD2-Gebaeude ueber die ALKIS-Kennung (die laufende
# Nummer ``nr`` aendert sich, wenn Gebaeude hinzukommen). Zuordnung: rosa
# Haeuser des Plans per Farbe erkannt, affin + Thin-Plate-Spline auf die
# LoD2-Schwerpunkte gelegt (Median-Abstand ~2 m), am Luftbild geprueft. Nur
# diese Gebaeude zeigt die Web-Karte. Ohne LoD2-Gebaeude (Rasen im DOP 2024 /
# nur Schuppen): 116, 133 und je ein zweites Haus auf
# 119 und 126. Ein Gebaeude kann mehrere Parzellen tragen (102/103, 130-132);
# Schuppen (zweites Gebaeude auf 114, Garage) sind bewusst nicht eingetragen.
# 136 (Wohnwagen) fehlt in LoD2 und ist als Grundriss aus dem DOP 2024
# nachgezeichnet (OVERHAKEN_MANUELLE_GEBAEUDE). Das oestliche der beiden
# LoD2-Gebaeude auf 124 (DEHHALKAn0006JIM) ist ein Nebengebaeude -> entfaellt.
OVERHAKEN_PARZELLEN = {
    "manuell-136": "136",
    "DEHHALKAn0006IVU": "Pumpenhaus",
    "DEHHALKAn0006IAL": "101",
    "DEHHALKAn0006JGI": "102/103",
    "DEHHALKAn0006IjI": "104",
    "DEHHALKAn0006I87": "105",
    "DEHHALKAn0006HzK": "106",
    "DEHHALKAn0006I9p": "107",
    "DEHHALKAn0006HyW": "108",
    "DEHHALKAn0006I5I": "109",
    "DEHHALKAn0006Il7": "110",
    "DEHHALKAn0006Isn": "111",
    "DEHHALKAn0006JBq": "112",
    "DEHHALKAn0006J0u": "113",
    "DEHHALKAn0006I8G": "114",
    "DEHHALKAn0006IFR": "115",
    "DEHHALKAn0006IuD": "117",
    "DEHHALKAn0006JAw": "118",
    "DEHHALKAn0006J2K": "119",
    "DEHHALKAn0006Imp": "120",
    "DEHHALKAn0006IlO": "121",
    "DEHHALKAn0006JIP": "122",
    "DEHHALKAn0006I5b": "123",
    "DEHHALKAn0006ItW": "124",
    "DEHHALKAn0006JGG": "125",
    "DEHHALKAn0006IvS": "126",
    "DEHHALKAn0006IGC": "100",
    "DEHHALKAn0006J7b": "128",
    "DEHHALKAn0006JHu": "129",
    "DEHHALKAn0006Igh": "130-132",
    "DEHHALKAn0006J50": "134",
    "DEHHALKAn0006I8U": "135",
    "DEHHALKAn0006I22": "137",
    "DEHHALKAn0006IyH": "138",
    "DEHHALKAn0006Idn": "139",
    "DEHHALKAn0006JBD": "140",
    "DEHHALKAn0006Ip9": "141",
}
# Gebaeude ohne LoD2-Grundriss, aus dem Luftbild (DOP 2024) nachgezeichnet:
# Kennung -> Ecken (EPSG:25832). Bodenhoehe = tiefste DGM1-Zelle im Grundriss.
OVERHAKEN_MANUELLE_GEBAEUDE = {
    "manuell-136": (  # Wohnwagen suedlich von 137
        (573428.6, 5921319.6),
        (573431.8, 5921320.6),
        (573433.0, 5921317.4),
        (573429.8, 5921316.4),
    ),
}
# Zellen mit Ueberlaufhoehe darunter liegen stromseitig des Overwerder
# Hauptdeichs (Kronenhoehe im DGM1 >= 8 m NHN); dahinter gilt als geschuetzt.
VORLAND_MAX_SPILL_M = 7.0
# Ausschnitt der Web-Karte (EPSG:25832): Kolonie plus Elbe im Westen. Der
# Modellausschnitt (INUNDATION_BBOX) bleibt gross, damit die Wasserwege stimmen.
INUNDATION_VIEW = (573180.0, 5921080.0, 573720.0, 5921500.0)
# Beschriftungen der Web-Karte (Text, x, y).
INUNDATION_MAP_LABELS = (
    ("Elbe", 573270.0, 5921230.0),
    ("Priel", 573400.0, 5921190.0),
    ("Overhaken", 573420.0, 5921440.0),
    ("Hauptdeich", 573660.0, 5921330.0),
)


def _umriss(*xy: tuple[int, int]) -> tuple[tuple[float, float], ...]:
    """Umriss in m relativ zu 573000/5920000 -> EPSG:25832."""
    return tuple((573000.0 + x, 5920000.0 + y) for x, y in xy)


# Auswaehlbare Vereine der Web-Karte: Schluessel = Dateiname des Assets
# (``<key>.json``, ``<key>_dop.jpg``) und URL (?verein=<key>); Namen in
# ``web/src/vereine.ts``. Alle Ausschnitte haben dasselbe Seitenverhaeltnis
# (9:7, meist 540 x 420 m), damit das Layout beim Wechsel steht.
# Umrisse ausser Overhaken sind von Hand nach Luftbild, OSM-Huettennummern und
# Vereins-Webseiten gezogen, keine amtlichen Grenzen (Issue #91).
VEREINE = {
    "overhaken": {
        "view": INUNDATION_VIEW,
        "area": (
            (OVERHAKEN_BBOX[0], OVERHAKEN_BBOX[1]),
            (OVERHAKEN_BBOX[2], OVERHAKEN_BBOX[1]),
            (OVERHAKEN_BBOX[2], OVERHAKEN_BBOX[3]),
            (OVERHAKEN_BBOX[0], OVERHAKEN_BBOX[3]),
        ),
        "labels": INUNDATION_MAP_LABELS,
    },
    "sport-freizeit-overhaken": {
        "view": (573260.0, 5921020.0, 573800.0, 5921440.0),
        "area": _umriss(
            (478, 1420),
            (560, 1355),
            (585, 1343),
            (668, 1280),
            (703, 1240),
            (705, 1060),
            (690, 1040),
            (640, 1050),
            (610, 1070),
            (558, 1150),
            (555, 1185),
            (562, 1200),
            (545, 1210),
            (566, 1240),
            (560, 1262),
            (548, 1282),
            (530, 1300),
            (486, 1372),
        ),
        "labels": (
            ("Priel", 573400.0, 5921190.0),
            ("Hauptdeich", 573690.0, 5921310.0),
        ),
    },
    "strandvereinigung": {
        "view": (573160.0, 5920740.0, 573700.0, 5921160.0),
        "area": _umriss(
            (357, 1090),
            (434, 1137),
            (520, 1060),
            (520, 1045),
            (570, 1005),
            (603, 960),
            (603, 890),
            (585, 866),
            (575, 858),
            (577, 846),
            (575, 833),
            (563, 815),
            (559, 803),
            (552, 793),
            (536, 768),
            (520, 766),
            (467, 865),
            (450, 940),
        ),
        "labels": (
            ("Elbe", 573280.0, 5920900.0),
            ("Priel", 573560.0, 5921090.0),
        ),
    },
    "fwv-vorwaerts": {
        "view": (573340.0, 5920580.0, 573880.0, 5921000.0),
        "area": _umriss(
            (603, 960),
            (690, 960),
            (712, 900),
            (712, 850),
            (706, 800),
            (706, 740),
            (706, 640),
            (650, 618),
            (530, 752),
            (536, 768),
            (552, 793),
            (559, 803),
            (563, 815),
            (575, 833),
            (577, 846),
            (575, 858),
            (585, 866),
            (603, 890),
        ),
        "labels": (
            ("Elbe", 573440.0, 5920700.0),
            ("Sportplatz", 573618.0, 5920862.0),
        ),
    },
    "awv-09": {
        "view": (573580.0, 5920465.0, 574120.0, 5920885.0),
        "area": _umriss(
            (712, 900),
            (775, 866),
            (794, 872),
            (841, 820),
            (922, 763),
            (1048, 545),
            (980, 495),
            (924, 462),
            (867, 510),
            (890, 543),
            (788, 654),
            (733, 683),
            (706, 640),
            (706, 740),
            (706, 800),
            (712, 850),
        ),
        "labels": (
            ("Elbe", 573660.0, 5920520.0),
            ("Hauptdeich", 574010.0, 5920700.0),
        ),
    },
    # Uebersicht: Gebaeude aller Vereine (daher ohne Umriss), groeberes Raster.
    "all": {
        "view": (573072.0, 5920451.0, 574332.0, 5921431.0),
        "area": None,
        "step": 4,
        "labels": (
            ("Elbe", 573250.0, 5920700.0),
            ("Freizeit-, Sport- und Gartenverein", 573480.0, 5921335.0),
            ("Sport- und Freizeitverein", 573640.0, 5921225.0),
            ("Strandvereinigung", 573440.0, 5920985.0),
            ("FWV Vorwärts", 573625.0, 5920860.0),
            ("AWV 09", 573880.0, 5920640.0),
            ("Hauptdeich", 573860.0, 5921060.0),
        ),
    },
}

# Versickerung von Stauwasser aus Senken nach der Flut, m/h (0 = bleibt bis zur
# Ueberlaufhoehe stehen). 1 cm/h: Boden gesaettigt, Grundwasser hoch; vor Ort
# stehen nach 12 h meist noch 10-20 cm (Beobachtung, Senken im Median 26 cm).
INUNDATION_DRAIN_M_PER_H = 0.01
# Bodenspeicher beim Auflauf (Web-Karte): Trockener Boden schluckt erst
# Wasser; Oberflaechenwasser steht, wenn der Anstieg die Versickerung
# uebersteigt (docs/INUNDATION.md).
# Bodenprofil 3488 des LGV Hamburg (WFS HH_WFS_Bodenkunde, Typen
# app:bodenkunde_profil/_horizont): Pürckhauer-Bohrung vom 28.09.1988 mitten
# in Overhaken (573225/5921586, 4,0 m NN, Wiese, Senkenbereich), beschrieben
# nach KA3. Feldansprache: Bodenart, Grenzen. Luftkapazitaet (LK) und kf
# (gesaettigte Wasserleitfaehigkeit, cm/d bei Trockenrohdichte .. Lagerungs-
# dichte) sind Kennwerte aus der Bodenart, keine Labormessung.
# (Horizont, Ober-, Untergrenze m, Bodenart, LK, kf_min cm/d, kf_max cm/d)
SOIL_PROFILE_3488 = (
    ("M-Ah", 0.00, 0.17, "Sl2", 0.18, 98.0, 134.0),
    ("Go-M", 0.17, 2.00, "mSfs", 0.32, 340.0, 372.0),
)
# Vor Ort liegt unter der Grasnarbe schon nach ~5 cm Sand (Beobachtung 2026,
# das Profil nennt 17 cm). Narbe mit den Werten des Ah, darunter der Sand.
SOIL_TOP_M = 0.05
_TOP, _SAND = SOIL_PROFILE_3488
SOIL_KF_TOP_M_PER_H = (_TOP[5] + _TOP[6]) / 2 / 100 / 24  # ~4,8 cm/h
SOIL_KF_SAND_M_PER_H = (_SAND[5] + _SAND[6]) / 2 / 100 / 24  # ~14,8 cm/h
# Ueber 1 m Befeuchtungstiefe: kf in Reihe (harmonisch) ~13,4 cm/h, die duenne
# Narbe bremst kaum; Porenraum = LK dickengewichtet ~0,31.
SOIL_KF_M_PER_H = 1.0 / (
    SOIL_TOP_M / SOIL_KF_TOP_M_PER_H + (1.0 - SOIL_TOP_M) / SOIL_KF_SAND_M_PER_H
)
SOIL_POROSITY = SOIL_TOP_M * _TOP[4] + (1.0 - SOIL_TOP_M) * _SAND[4]
# Saugspannung an der Befeuchtungsfront (Green-Ampt, Sand ~5 cm, Rawls et al.
# 1983); gibt die anfangs hoehere Versickerung (Sorptivitaet).
SOIL_SUCTION_M = 0.05
# Maechtigkeit des Speichers hoechstens bis zur Profiltiefe (2 m, kein Gr).
SOIL_MAX_DEPTH_M = 2.0
# Grundwasser folgt der Elbe gedaempft: Mittel des Over-Wasserstands ueber so
# viele Tage vor der Sturmtide (Tide selbst ist nach wenigen Metern im Sand
# weggedaempft, mehrtaegiger Windstau nicht).
SOIL_GW_DAYS = 3.0
# Fliessgeschwindigkeit beim flachen Ueberstroemen von Wiese/Parzellen (Manning:
# h 0,3 m, n 0,05, Gefaelle 1 promille -> ~0,3 m/s). Verzoegerung je Zelle =
# Fliessweg vom Strom / v (inundation.travel_distance).
INUNDATION_FLOW_M_S = 0.3
# Luftbild (DOP, belaubt) fuer den Luftbild-Stil der Web-Karte: LGV-WMS
# Zeitreihe, Jahr per TIME. 2022 stammt von Pleiades (geschlossene Lizenz) ->
# nur LGV-Befliegungen verwenden. Datenlizenz Deutschland - Namensnennung 2.0.
DOP_WMS_URL = "https://geodienste.hamburg.de/wms_dop_zeitreihe_belaubt"
DOP_WMS_LAYER = "dop_zeitreihe_belaubt"
DOP_YEAR = 2024
# 3D-Gebaeudemodell LoD2-DE Hamburg 2026 (CityGML-Kacheln 1x1 km, 630 MB ZIP),
# fuer Grundrisse, Bodenhoehen und (wo vorhanden) Hausnummern der Gebaeude.
LOD2_URL = (
    "https://www.daten-hamburg.de/opendata/3d_stadtmodell_lod2/"
    "LoD2-DE_HH_2026-04-28.zip"
)
