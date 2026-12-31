# web/AGENTS.md

React + Vite + TypeScript, Charts mit Recharts. Die App hat kein Backend: Sie lädt
`data.json` (nicht eingecheckt, lokal per `export_web.py --demo`) und eingecheckte
Assets aus `public/`. Prüfen mit `npm run build`.

- **Generierte Dateien nicht von Hand ändern:** `<verein>.json` und
  `<verein>_dop.jpg` kommen aus `inundation.py`, `surge_events.json` aus
  `export_surge_events.py` (Netz, Extra `hf`) und `update_recent_surges.py` (`recent`),
  `explainer/*.html` aus `docs/explainer/`, `og-image.jpg` aus `scripts/og-image.mjs`
  (Playwright, nur bei Design-Änderung).
- **Kopplung Chart ↔ Karte** läuft über den Store in `src/cursor.ts`, damit die App
  nicht bei jeder Mausbewegung neu rendert. Zeitpunkt nicht in den App-State heben.
- **Flut-Links sind öffentlich:** README und Doku verlinken `#flut=2013-xaver`,
  `#flut=sturmflut` und `#flut=wasser-auf-gelaende`; alte Rang-Links (`#flut=1`)
  müssen weiter funktionieren. Neue Ereignisse heißen `Jahr-Sturmname`
  (`config.STURMFLUT_TOP10`, `STURMFLUT_TYPISCH`, `STURMFLUT_NAMEN`), ohne Namen
  nach dem Datum (`#flut=2026-01-02`).
- **Vereine:** `config.VEREINE` und `src/vereine.ts` brauchen dieselben Schlüssel in
  derselben Reihenfolge (Test prüft das). Der Schlüssel ist Asset-Name und öffentlicher
  URL-Parameter (`?verein=fwv-vorwaerts`, kombinierbar mit `#flut=...`).
- **Marke „Wasser auf Gelände“** gilt im Chart je Verein (`gelaendeCm`); die
  Alarm-Issues bleiben bei `WASSER_AUF_GELAENDE_OVER_CM` (834 cm).
- **Karten-Zoom:** `.map-layers` (Luftbild, Canvas) zoomt per CSS-Transform,
  `.map-vector` (Gebäude, Nummern) per viewBox, sonst wird sie pixelig.
- **3D ist Standard** (`src/Map3D.tsx`, three.js, lazy geladen), 2D der Rückfall ohne
  WebGL. Beide nutzen dieselbe Wasserrechnung (`cellWater`) und denselben
  Startausschnitt (`home` je Verein in `src/vereine.ts`). „3× Höhe“ überhöht Gelände und Wasser,
  bewusst nicht die Gebäude.
- **Wassertiefe** rechnet der Browser (`pondFn` in `src/OverhakenMap.tsx`), nicht
  Python. Methodik und Bedienung: `docs/INUNDATION.md` im Wurzelverzeichnis.
- **Mondphasen-Leiste:** Die Höhe der Achse `xAxisId="moon"` hält Platz für die
  Zoom-Buttons (`.chart-controls`). Nicht knapper machen.
- **Sturmflut-Stufen** sind im Chart standardmäßig aus (weit über Normaltide), im
  Flut-Modus immer an.
