// Erzeugt die Social-Preview-Bilder web/public/og-image.jpg (1200x630, og:image) und
// docs/github-social-preview.jpg (1280x640, von Hand unter Settings -> Social preview hochladen).
//
// Zeigt die laufende App: Diagramm- und 3D-Kartenkarte im Startzustand, unter dem
// Titel nebeneinander, oben und unten buendig. Bei Design-Aenderung ausfuehren,
// das Ergebnis ist eingecheckt. Datum und Kurve stammen aus data.json, daher die
// echte Vorhersage nehmen (nicht --demo):
//
//   cd web
//   curl -fo public/data.json https://aaronspring.github.io/wasserstandvorhersage_overwerder/data.json
//   npm run build && npx vite preview --port 4173 &
//   node scripts/og-image.mjs            # braucht Playwright + Chromium
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
const APP = process.env.APP_URL ?? "http://localhost:4173/wasserstandvorhersage_overwerder/";
// og:image braucht 1,91:1 (1200x630), GitHubs Repo-Vorschau 2:1 (1280x640) und
// schneidet in den Settings (Box ~1,66:1) links und rechts ~110 px ab, daher dort
// der breitere Rand SAFE.
const OUTPUTS = [
  { out: new URL("../public/og-image.jpg", import.meta.url), W: 1200, H: 630, SAFE: 48 },
  { out: new URL("../../docs/github-social-preview.jpg", import.meta.url), W: 1280, H: 640, SAFE: 130 },
];
const GAP = 16; // zwischen den Karten
const BOTTOM = 28; // unter den Karten

// SwiftShader: WebGL ohne GPU, sonst faellt die App auf die 2D-Karte zurueck.
const browser = await chromium.launch({
  args: ["--enable-unsafe-swiftshader", "--use-gl=angle", "--use-angle=swiftshader"],
});
const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 });
await page.goto(APP);
await page.waitForSelector(".map-3d canvas");
await page.waitForTimeout(4000); // Luftbild, Schatten und Kurven-Animation
const cards = [];
for (const sel of [".chart-card", ".map-card"]) {
  const card = page.locator(sel);
  const { width, height } = await card.boundingBox();
  cards.push({ ratio: width / height, png: (await card.screenshot()).toString("base64") });
}

const icon = readFileSync(new URL("../index.html", import.meta.url), "utf8").match(
  /rel="icon"\s+href="(data:image\/svg\+xml,[^"]+)"/,
)[1];

for (const { out, W, H, SAFE } of OUTPUTS) {
  // Gleiche Hoehe fuer beide Karten, zusammen so breit wie der Platz zwischen den Raendern.
  const h = (W - 2 * SAFE - GAP) / cards.reduce((s, c) => s + c.ratio, 0);
  const preview = await browser.newPage({ viewport: { width: W, height: H } });
  await preview.setContent(`<!doctype html><html lang="de"><head><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0; }
  body { width: ${W}px; height: ${H}px; overflow: hidden; background: #0b2540; color: #fff;
    font-family: Inter, system-ui, -apple-system, "Segoe UI", sans-serif;
    padding: 0 ${SAFE}px ${BOTTOM}px; display: flex; flex-direction: column; }
  .head { flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 8px; }
  .brand { display: flex; align-items: center; gap: 12px; font-size: 20px;
    letter-spacing: .08em; text-transform: uppercase; color: #8fcaff; font-weight: 600; }
  .brand img { width: 44px; height: 44px; }
  h1 { font-size: 50px; line-height: 1.04; font-weight: 800; letter-spacing: -.02em;
    white-space: nowrap; }
  .cards { display: flex; gap: ${GAP}px; }
  .cards img { height: ${h}px; border-radius: 12px; box-shadow: 0 10px 34px rgba(0,0,0,.4); }
</style></head><body>
  <div class="head">
    <div class="brand"><img src="${icon}" alt="">Tideelbe · Elbe-km 605</div>
    <h1>Wasserstandsvorhersage Overwerder</h1>
  </div>
  <div class="cards">${cards.map((c) => `<img src="data:image/png;base64,${c.png}" alt="">`).join("")}</div>
</body></html>`);
  await preview.waitForLoadState("networkidle");
  writeFileSync(out, await preview.screenshot({ type: "jpeg", quality: 88 }));
  console.log(`Geschrieben: ${out.pathname} (${W}x${H})`);
}
await browser.close();
