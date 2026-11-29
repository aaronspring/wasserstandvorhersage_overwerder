"""Statische Konfiguration: Orte, Stationsnamen, Modell-Defaults."""

# Elbe-Kilometrierung (km waechst stromab)
ELBE_KM = {
    "zollenspieker": 598.3,
    "over": 605.3,  # Messpegel direkt gegenueber Overwerder
    "overwerder": 605.3,  # Zielort: Overwerder
    "st_pauli": 623.1,
}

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
PEGELONLINE_WEB_BASE = "https://www.pegelonline.wsv.de/gast"
PEGELONLINE_HISTORY_PARAMETER = "WASSERSTAND ROHDATEN"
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

# BSH WaterLevelForecast (OGC API Features, CC BY 4.0)
BSH_BASE = "https://gdi.bsh.de/ldproxy/rest/services/WaterLevelForecast"
# Namensmuster, um die Stationen in den BSH-Features wiederzufinden
# (Feld-/Collectionnamen werden zur Laufzeit per Discovery ermittelt).
BSH_STATION_PATTERNS = {
    "zollenspieker": ("zollenspieker",),
    "st_pauli": ("st. pauli", "st.pauli", "st pauli", "sankt pauli"),
}
# Falls die BSH-Vorhersage nicht in cm ueber PNP kommt: hier Offset in cm
# eintragen (wert_cm_pnp = wert_roh_cm + datum_offset_cm). Mit
# `python forecast.py --explore` Rohdaten inspizieren.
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
STURMFLUT_SCHEITEL_CM = {
    1: (1114, "Xaver 2013"),
    3: (1067, "Tilo 2007"),
    5: (1060, "Dez. 2023"),
    10: (1008, "Emma 2008"),
}

HTTP_TIMEOUT = 30  # Sekunden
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
# Modellausschnitt (EPSG:25832): Overwerder Vorland zwischen Hauptdeich und
# Elbe samt Strom als Wasserquelle.
INUNDATION_BBOX = (572400.0, 5919900.0, 574800.0, 5922200.0)
# Auswerteflaeche Kleingarten Overhaken / Siedlung Overwerder (Vorland
# stromseitig des Overwerder Hauptdeichs; grob, per --area-bbox anpassbar).
OVERHAKEN_BBOX = (572900.0, 5920400.0, 574300.0, 5921800.0)
# Zellen mit Ueberlaufhoehe darunter liegen stromseitig des Overwerder
# Hauptdeichs (Kronenhoehe im DGM1 >= 8 m NHN); dahinter gilt als geschuetzt.
VORLAND_MAX_SPILL_M = 7.0
# Kartenausschnitt der Grafiken (EPSG:25832) und Querprofil A -> B senkrecht zum
# Hauptdeich durch Overhaken (Elbe -> Parzellen -> Hauptdeich -> Hohendeicher See).
INUNDATION_VIEW = (572700.0, 5920200.0, 574500.0, 5922000.0)
INUNDATION_PROFILE = ((573224.4, 5920979.6), (573879.6, 5921500.4))
# Beschriftungen: Karte (Text, x, y) und Profil (Text, Distanz ab A in m).
INUNDATION_MAP_LABELS = (
    ("Elbe", 572900.0, 5920250.0),
    ("Overhaken", 573250.0, 5921150.0),
    ("Hauptdeich", 573790.0, 5921450.0),
    ("Hohendeicher See", 573900.0, 5921850.0),
)
INUNDATION_PROFILE_LABELS = (
    ("Elbe", 80),
    ("Sommer-\ndeich", 180),
    ("Senke", 255),
    ("Parzellen\nOverhaken", 420),
    ("Hauptdeich", 555),
    ("Hohendeicher\nSee", 720),
)
# Ablauf von Stauwasser aus Senken (Siele/Versickerung), m/h. 0 = Wasser bleibt
# bis zur Ueberlaufhoehe stehen; unbekannt, per --drain-cm-h variierbar.
INUNDATION_DRAIN_M_PER_H = 0.0
# Bodenspeicher beim Auflauf (inundation.py --soil, Default aus).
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
# 3D-Gebaeudemodell LoD2-DE Hamburg 2026 (CityGML-Kacheln 1x1 km, 630 MB ZIP),
# fuer Grundrisse, Bodenhoehen und (wo vorhanden) Hausnummern der Gebaeude.
LOD2_URL = (
    "https://www.daten-hamburg.de/opendata/3d_stadtmodell_lod2/"
    "LoD2-DE_HH_2026-04-28.zip"
)
