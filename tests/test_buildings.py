"""Netzfreie Tests fuer die Parzellen-Zuordnung der Overhaken-Gebaeude."""

import json
import os
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from types import SimpleNamespace

import numpy as np

from wasserstand_overwerder import buildings, config


def test_label_parzellen_keeps_only_mapped_and_labels():
    df = pd.DataFrame(
        {"nr": [1, 2, 3], "alkis_id": ["A", "B", "C"], "x": [0.0, 1.0, 2.0]}
    )
    out = buildings.label_parzellen(df, {"A": "101", "C": "Garage"})
    assert list(out["alkis_id"]) == ["A", "C"]
    assert list(out["parzelle"]) == ["101", "Garage"]
    assert list(out["nr"]) == [1, 3]


def test_config_parzellen_plausible():
    p = config.OVERHAKEN_PARZELLEN
    nums = [int(v) for v in p.values() if v.isdigit()]
    assert all(100 <= n <= 141 for n in nums)
    manual = set(config.OVERHAKEN_MANUELLE_GEBAEUDE)
    assert all(k.startswith("DEHHALK") or k in manual for k in p)


def test_manual_buildings_base_from_terrain():
    # 10x10 Raster, 1 m, Ursprung (100, 110) oben links; Hoehe = Zeilenindex.
    z = np.repeat(np.arange(10, dtype=float)[:, None], 10, axis=1)
    terrain = SimpleNamespace(
        z=z, transform=SimpleNamespace(a=1.0, c=100.0, e=-1.0, f=110.0)
    )
    fp = {"manuell-1": ((102.0, 107.0), (105.0, 107.0), (105.0, 104.0), (102.0, 104.0))}
    df = buildings.manual_buildings(fp, terrain)
    row = df.iloc[0]
    assert row["alkis_id"] == "manuell-1"
    assert np.allclose(row["footprint"][0], row["footprint"][-1])  # Ring geschlossen
    # y 104..107 -> Zeilen 3..5 (Zellmitten), tiefste Hoehe = 3
    assert row["base_m"] == 3.0
    assert (row["x"], row["y"]) == (103.5, 105.5)


def test_manual_buildings_closes_ring_at_utm_scale():
    # Grosse UTM-Koordinaten: relative Toleranzen (np.allclose) wuerden die
    # offenen Ecken als "gleich" werten.
    terrain = SimpleNamespace(
        z=np.zeros((400, 400)),
        transform=SimpleNamespace(a=1.0, c=573200.0, e=-1.0, f=5921500.0),
    )
    df = buildings.manual_buildings(config.OVERHAKEN_MANUELLE_GEBAEUDE, terrain)
    for fp in df["footprint"]:
        assert np.array_equal(fp[0], fp[-1]) and len(fp) >= 5


def test_manual_buildings_are_labelled():
    for key in config.OVERHAKEN_MANUELLE_GEBAEUDE:
        assert key in config.OVERHAKEN_PARZELLEN


def test_select_nimmt_nur_schwerpunkte_im_umriss():
    df = pd.DataFrame({"alkis_id": ["in", "bbox"], "x": [1.0, 9.0], "y": [1.0, 9.0]})
    dreieck = ((0, 0), (10, 0), (0, 10))
    assert list(buildings.select(df, dreieck)["alkis_id"]) == ["in"]


def test_vereine_assets_und_web_liste_passen_zusammen():
    web = Path(__file__).resolve().parents[1] / "web"
    keys = re.findall(
        r'^    key: "([^"]+)"', (web / "src/vereine.ts").read_text(), re.M
    )
    assert keys == list(config.VEREINE)
    assert keys[0] == "overhaken"  # Standard der Karte
    seen: set[str] = set()
    for key, v in config.VEREINE.items():
        xmin, ymin, xmax, ymax = v["view"]
        w, h = xmax - xmin, ymax - ymin
        assert w / h == 540 / 420  # Layout steht beim Wechsel
        asset = json.loads((web / f"public/{key}.json").read_text())
        assert asset["extent"] == list(v["view"])
        assert (web / "public" / asset["photo"]["file"]).exists()
        xy = [[round(x - xmin, 1), round(y - ymin, 1)] for _, x, y in v["labels"]]
        assert [lab[1:] for lab in asset["labels"]] == xy  # Asset aktuell
        ids = {b["alkis_id"] for b in asset["buildings"]}
        if key == "all":
            assert ids == seen  # Uebersicht = Summe der Vereine
            continue
        assert ids and not ids & seen  # kein Gebaeude bei zwei Vereinen
        seen |= ids
        nummern = [b["parzelle"] for b in asset["buildings"] if b["parzelle"]]
        assert len(nummern) == len(set(nummern)), key  # sonst Umriss falsch
        for b in asset["buildings"]:  # ganz im Kartenausschnitt
            assert all(0 <= x <= 540 and 0 <= y <= 420 for x, y in b["ring"])


def test_gelaende_marke_je_verein():
    """Gleicher Flaechenanteil erreicht wie in Overhaken bei dessen Marke."""
    from matplotlib.path import Path as MplPath

    from wasserstand_overwerder.inundation_web import decode

    public = Path(__file__).resolve().parents[1] / "web/public"
    src = (public.parent / "src/vereine.ts").read_text().split("VEREINE: Verein[]")[1]
    marken = {
        block.split('"')[0]: re.search(r"gelaendeCm: (\w+)", block)
        for block in src.split('    key: "')[1:]
    }

    def spill_over_cm(key):  # Landzellen im Umriss, cm PNP am Pegel Over
        a = json.loads((public / f"{key}.json").read_text())
        spill = decode(a, "spill_cm").astype(float)
        spill[spill == a["nodata"]] = np.inf
        yy, xx = np.mgrid[: a["height"], : a["width"]] + 0.5
        x = a["extent"][0] + xx * a["cell_m"]
        y = a["extent"][3] - yy * a["cell_m"]
        area = MplPath(np.asarray(config.VEREINE[key]["area"]))
        inside = area.contains_points(np.c_[x.ravel(), y.ravel()])
        land = inside.reshape(spill.shape) & (decode(a, "cls") == 0)
        return spill[land] - config.OVER_PNP_NHN_M * 100

    anteil = (spill_over_cm("overhaken") <= config.WASSER_AUF_GELAENDE_OVER_CM).mean()
    assert marken.pop("overhaken") is None  # Marke aus data.json
    assert marken.pop("all").group(1) == "null"
    for key, marke in marken.items():
        soll = np.sort(spill_over_cm(key))
        assert abs(int(marke.group(1)) - soll[int(anteil * len(soll))]) <= 1, key


def test_parse_lod2_reads_walls_and_roof(tmp_path):
    def surface(kind, pos):
        return (
            f"<bldg:boundedBy><bldg:{kind}><gml:Polygon><gml:exterior>"
            f"<gml:LinearRing><gml:posList>{pos}</gml:posList></gml:LinearRing>"
            f"</gml:exterior></gml:Polygon></bldg:{kind}></bldg:boundedBy>"
        )

    ground = "0 0 4 4 0 4 4 3 4 0 3 4 0 0 4"
    p = tmp_path / "t.gml"
    p.write_text(
        '<root xmlns:bldg="http://www.opengis.net/citygml/building/1.0" '
        'xmlns:gml="http://www.opengis.net/gml"><bldg:Building gml:id="A">'
        + surface("GroundSurface", ground)
        + surface("WallSurface", "0 0 4 4 0 4 4 0 6 0 0 6 0 0 4")
        + surface("RoofSurface", "0 0 6 4 0 6 4 3 7 0 3 7 0 0 6")
        + "</bldg:Building></root>"
    )
    row = buildings.parse_lod2([p]).iloc[0]
    assert row["base_m"] == 4.0
    assert [f.shape for f in row["walls"]] == [(4, 3)]
    assert row["roof"][0][:, 2].tolist() == [6, 6, 7, 7]
