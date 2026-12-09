// Erzeugt das Social-Preview-Bild web/public/og-image.jpg (1200x630, og:image).
//
// Rendert die Overhaken-Karte der laufenden App im Flut-Modus (Sturmflut
// 2023-Zoltan), haelt die Animation beim Ablaufen an (Kolonie teils unter
// Wasser) und legt Titel/Text darueber. Einmalig bzw. bei Design-Aenderung
// ausfuehren, das Ergebnis ist eingecheckt:
//
//   uv run python export_web.py --demo --out web/public
//   cd web && npm run build && npx vite preview --port 4173 &
//   node scripts/og-image.mjs            # braucht Playwright + Chromium
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
const APP = process.env.APP_URL ?? "http://localhost:4173/wasserstandvorhersage_overwerder/";
const OUT = new URL("../public/og-image.jpg", import.meta.url);
const W = 1200;
const H = 630;

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 900, height: 1400 }, deviceScaleFactor: 2 });
await page.goto(`${APP}#flut=2023-zoltan`);
await page.waitForSelector(".map-layers canvas");
// Bedienelemente und Parzellen-Nummern sind im kleinen Vorschaubild nur Rauschen.
await page.addStyleTag({
  content: ".map-zoom,.map-badge,.map-parzelle{display:none!important}",
});

// Anteil ueberfluteter Zellen = deckende Pixel des Wasser-Canvas (Luftbild-Modus).
const wet = () =>
  page.$eval(".map-layers canvas", (c) => {
    const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data;
    let n = 0;
    for (let i = 3; i < d.length; i += 4) n += d[i] > 0;
    return n / (d.length / 4);
  });
// Erst den Scheitel abwarten, dann beim Ablaufen anhalten: so steht die Kolonie
// noch im Wasser, Wege und Gaerten sind aber schon wieder sichtbar.
let max = 0;
for (let i = 0; i < 400; i++) {
  const f = await wet();
  max = Math.max(max, f);
  if (max > 0.6 && f < 0.85 * max) break;
  await page.waitForTimeout(40);
}
const frame = page.locator(".map-layers").locator("..");
await frame.click(); // Animation anhalten
await page.mouse.move(0, 0); // kein Hover-Tooltip im Bild
await page.waitForTimeout(300);
const map = (await frame.screenshot()).toString("base64");

const icon = readFileSync(new URL("../index.html", import.meta.url), "utf8").match(
  /rel="icon"\s+href="(data:image\/svg\+xml,[^"]+)"/,
)[1];

const card = await browser.newPage({ viewport: { width: W, height: H } });
await card.setContent(`<!doctype html><html lang="de"><head><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0; }
  body { width: ${W}px; height: ${H}px; overflow: hidden; background: #0b2540;
    font-family: Inter, system-ui, -apple-system, "Segoe UI", sans-serif; color: #fff; }
  .map { position: absolute; top: 0; right: 0; width: 760px; height: ${H}px;
    background: url(data:image/png;base64,${map}) center / cover; }
  .fade { position: absolute; inset: 0;
    background: linear-gradient(90deg, #0b2540 0, #0b2540 470px, rgba(11,37,64,.8) 560px,
      rgba(11,37,64,0) 740px); }
  .text { position: absolute; left: 64px; top: 60px; bottom: 56px; width: 500px;
    display: flex; flex-direction: column; }
  .brand { display: flex; align-items: center; gap: 14px; font-size: 22px;
    letter-spacing: .08em; text-transform: uppercase; color: #8fcaff; font-weight: 600; }
  .brand img { width: 48px; height: 48px; }
  h1 { margin-top: 30px; font-size: 60px; line-height: 1.04; font-weight: 800;
    letter-spacing: -.02em; }
  p { margin-top: 26px; font-size: 25px; line-height: 1.4; color: #d6e6f5; }
  .tag { margin-top: auto; display: flex; gap: 10px; }
  .tag span { font-size: 17px; padding: 6px 13px; white-space: nowrap; border-radius: 999px;
    background: rgba(77,179,255,.16); border: 1px solid rgba(77,179,255,.45); color: #cfe8ff; }
  .scen { position: absolute; right: 24px; bottom: 22px; font-size: 17px; padding: 6px 12px;
    border-radius: 8px; background: rgba(11,37,64,.78); color: #e6f2ff; }
</style></head><body>
  <div class="map"></div><div class="fade"></div>
  <div class="text">
    <div class="brand"><img src="${icon}" alt="">Tideelbe · Elbe-km 605</div>
    <h1>Wasserstands&shy;vorhersage Overwerder</h1>
    <p>Tidekurve für die nächsten Tage aus BSH-Vorhersagen – mit Sturmflut-Karte für Overhaken.</p>
    <div class="tag"><span>Stündlich aktuell</span><span>Sturmflut-Stufen</span><span>Überflutungskarte</span></div>
  </div>
  <div class="scen">Sturmflut 22.12.2023 (Zoltan) auf der Overhaken-Karte</div>
</body></html>`);
await card.waitForLoadState("networkidle");
writeFileSync(OUT, await card.screenshot({ type: "jpeg", quality: 85 }));
await browser.close();
console.log(`Geschrieben: ${OUT.pathname}`);
