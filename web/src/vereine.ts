// Auswaehlbare Vereine der Karte. `key` = Dateiname des Assets (<key>.json, aus
// config.VEREINE) und URL-Parameter (?verein=<key>); der erste ist der Standard,
// auch ohne Parameter.
import type { Home } from "./useZoom";

export interface Verein {
  key: string;
  name: string;
  /** Kurzname fuer die Kartenueberschrift. */
  short: string;
  /** Startausschnitt: Huetten des Vereins im Bild. */
  home: Home;
  /** Marke "Wasser auf Gelände" (cm PNP am Pegel Over): gleicher Flaechenanteil
   *  unter Wasser wie in Overhaken bei dessen Marke (docs/INUNDATION.md, Test
   *  prueft). Fehlt sie, gilt data.json; null = keine Marke. */
  gelaendeCm?: number | null;
  /** Umriss geschaetzt (Luftbild, OSM), nicht vom Verein bestaetigt. */
  approx?: boolean;
  /** Huettennummern stammen aus OpenStreetMap. */
  osm?: boolean;
}

export const VEREINE: Verein[] = [
  {
    key: "overhaken",
    name: "Freizeit-, Sport- und Gartenverein Overhaken e. V.",
    short: "Overhaken",
    home: { k: 1.55, cx: 0.42, cy: 0.532 },
  },
  {
    key: "sport-freizeit-overhaken",
    name: "Sport- und Freizeitverein Overhaken",
    short: "Sport- und Freizeitverein Overhaken",
    home: { k: 1.15, cx: 0.61, cy: 0.54 },
    gelaendeCm: 856,
    approx: true,
    osm: true,
  },
  {
    key: "strandvereinigung",
    name: "Strandvereinigung Overwärder von 1925 e. V.",
    short: "Strandvereinigung Overwärder",
    home: { k: 1.08, cx: 0.59, cy: 0.53 },
    gelaendeCm: 762,
    approx: true,
    osm: true,
  },
  {
    key: "fwv-vorwaerts",
    name: "Freier Wassersport-Verein „Vorwärts“ Hamburg e. V.",
    short: "FWV Vorwärts",
    home: { k: 1.17, cx: 0.52, cy: 0.524 },
    gelaendeCm: 805,
    approx: true,
    osm: true,
  },
  {
    key: "awv-09",
    name: "Arbeiter-Wassersport-Verein 09 (AWV 09)",
    short: "AWV 09",
    home: { k: 1, cx: 0.5, cy: 0.5 },
    gelaendeCm: 825,
    approx: true,
  },
  {
    key: "all",
    name: "Alle Vereine",
    short: "Alle Vereine",
    home: { k: 1, cx: 0.5, cy: 0.516 },
    gelaendeCm: null,
    approx: true,
    osm: true,
  },
];

export function vereinFromUrl(): Verein {
  const key = new URLSearchParams(window.location.search).get("verein");
  return VEREINE.find((v) => v.key === key) ?? VEREINE[0];
}

export function vereinToUrl(v: Verein): void {
  const url = new URL(window.location.href);
  url.searchParams.set("verein", v.key);
  history.replaceState(null, "", url);
}
