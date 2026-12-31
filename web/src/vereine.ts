// Auswaehlbare Vereine der Karte. `key` = Dateiname des Assets (<key>.json, aus
// config.VEREINE) und URL-Parameter (?verein=<key>); der erste ist der Standard
// und steht nicht in der URL.
export interface Verein {
  key: string;
  name: string;
  /** Kurzname fuer die Kartenueberschrift. */
  short: string;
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
  },
  {
    key: "sport-freizeit-overhaken",
    name: "Sport- und Freizeitverein Overhaken",
    short: "Sport- und Freizeitverein Overhaken",
    approx: true,
    osm: true,
  },
  {
    key: "strandvereinigung",
    name: "Strandvereinigung Overwärder von 1925 e. V.",
    short: "Strandvereinigung Overwärder",
    approx: true,
    osm: true,
  },
  {
    key: "fwv-vorwaerts",
    name: "Freier Wassersport-Verein „Vorwärts“ Hamburg e. V.",
    short: "FWV Vorwärts",
    approx: true,
    osm: true,
  },
  {
    key: "awv-09",
    name: "Arbeiter-Wassersport-Verein 09 (AWV 09)",
    short: "AWV 09",
    approx: true,
  },
];

export function vereinFromUrl(): Verein {
  const key = new URLSearchParams(window.location.search).get("verein");
  return VEREINE.find((v) => v.key === key) ?? VEREINE[0];
}

export function vereinToUrl(v: Verein): void {
  const url = new URL(window.location.href);
  if (v === VEREINE[0]) url.searchParams.delete("verein");
  else url.searchParams.set("verein", v.key);
  history.replaceState(null, "", url);
}
