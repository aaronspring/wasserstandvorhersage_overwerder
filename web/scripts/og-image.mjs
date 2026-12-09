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
// "Priel" laege unter der Vorhersage-Karte und schaute am Rand heraus.
await page.$$eval(".map-label", (ts) => ts.forEach((t) => t.textContent === "Priel" && t.remove()));
await page.mouse.move(0, 0); // kein Hover-Tooltip im Bild
await page.waitForTimeout(300);
const map = (await frame.screenshot()).toString("base64");

// Kleine Vorhersage-Karte: gemessene Over-Kurve bis jetzt, Overwerder-Vorhersage
// danach, Gelaende-Marke rot. Aus data.json (fuer das Bild reicht --demo).
const data = JSON.parse(readFileSync(new URL("../public/data.json", import.meta.url), "utf8"));
const now = Date.parse(data.now);
const t0 = now - 12 * 3600e3;
const t1 = now + 48 * 3600e3;
const [CW, CH, PAD] = [330, 120, 6];
const [y0, y1] = [Math.min(data.reference_lines.MTnw - 150, 300), data.gelaende_cm + 90];
const sx = (t) => ((t - t0) / (t1 - t0)) * CW;
const sy = (v) => PAD + (1 - (v - y0) / (y1 - y0)) * (CH - 2 * PAD);
const path = (series, from, to) =>
  series
    .map(([t, v]) => [Date.parse(t), v])
    .filter(([t, v]) => v != null && t >= from && t <= to)
    .map(([t, v], i) => `${i ? "L" : "M"}${sx(t).toFixed(1)},${sy(v).toFixed(1)}`)
    .join("");
const obs = path(data.series.over, t0, now);
const fc = path(data.series.overwerder, now, t1);
const chart = `<svg width="${CW}" height="${CH}" viewBox="0 0 ${CW} ${CH}">
  <line x1="0" x2="${CW}" y1="${sy(data.gelaende_cm)}" y2="${sy(data.gelaende_cm)}"
    stroke="#e33" stroke-width="2" stroke-dasharray="6 4"/>
  <text x="${CW}" y="${sy(data.gelaende_cm) - 6}" text-anchor="end" fill="#c22"
    font-size="13">Wasser auf dem Gelände</text>
  <line x1="${sx(now)}" x2="${sx(now)}" y1="0" y2="${CH}" stroke="#94a3b8" stroke-width="1.5"/>
  <text x="${sx(now) + 5}" y="${CH - 4}" fill="#64748b" font-size="13">jetzt</text>
  <path d="${obs}" fill="none" stroke="#334155" stroke-width="2.5"/>
  <path d="${fc}" fill="none" stroke="#1d8fe1" stroke-width="3"/>
</svg>`;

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
  .fc { position: absolute; right: 24px; bottom: 66px; padding: 14px 16px 12px;
    border-radius: 14px; background: #fff; color: #0b2540;
    box-shadow: 0 8px 28px rgba(0,0,0,.35); }
  .fc h2 { font-size: 17px; font-weight: 700; margin-bottom: 8px; display: flex; gap: 14px;
    align-items: center; }
  .fc h2 small { font-size: 14px; font-weight: 500; color: #475569; display: flex; gap: 6px;
    align-items: center; }
  .fc h2 i { display: inline-block; width: 16px; height: 3px; border-radius: 2px; }
  .scen { position: absolute; right: 24px; bottom: 22px; font-size: 17px; padding: 6px 12px;
    border-radius: 8px; background: rgba(11,37,64,.78); color: #e6f2ff; }
</style></head><body>
  <div class="map"></div><div class="fade"></div>
  <div class="text">
    <div class="brand"><img src="${icon}" alt="">Tideelbe · Elbe-km 605</div>
    <h1>Wasserstands&shy;vorhersage Overwerder</h1>
    <p>Tidekurve für die nächsten Tage aus BSH-Vorhersagen – mit Sturmflut-Karte für Overhaken.</p>
    <div class="tag"><span>Sturmflut-Stufen</span><span>Überflutungskarte</span></div>
  </div>
  <div class="fc">
    <h2>Vorhersage Overwerder
      <small><i style="background:#334155"></i>Pegel Over<i style="background:#1d8fe1"></i>Vorhersage</small></h2>
    ${chart}
  </div>
  <div class="scen">Sturmflut 22.12.2023 (Zoltan) auf der Overhaken-Karte</div>
</body></html>`);
await card.waitForLoadState("networkidle");
writeFileSync(OUT, await card.screenshot({ type: "jpeg", quality: 85 }));
await browser.close();
console.log(`Geschrieben: ${OUT.pathname}`);
