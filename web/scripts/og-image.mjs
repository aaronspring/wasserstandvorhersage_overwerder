// Erzeugt die Social-Preview-Bilder web/public/og-image.jpg (1200x630, og:image) und
// docs/github-social-preview.jpg (1280x640, von Hand unter Settings -> Social preview hochladen).
//
// Rendert die 3D-Karte von Overhaken der laufenden App im Flut-Modus (typische
// Sturmflut 2024-Jitka), haelt die Animation am Scheitel an und zeigt daneben
// die gemessene Ganglinie desselben Ereignisses mit Linie beim Kartenzeitpunkt. Einmalig bzw. bei Design-Aenderung
// ausfuehren, das Ergebnis ist eingecheckt:
//
//   uv run python scripts/export_web.py --demo --out web/public
//   cd web && npm run build && npx vite preview --port 4173 &
//   node scripts/og-image.mjs            # braucht Playwright + Chromium
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
const APP = process.env.APP_URL ?? "http://localhost:4173/wasserstandvorhersage_overwerder/";
// Zwei Formate aus derselben Karte: og:image braucht 1,91:1 (1200x630), GitHubs
// Repo-Vorschau 2:1 (1280x640) und schneidet in den Settings (Box ~1,66:1) links
// und rechts ~110 px ab, daher dort der breitere Rand SAFE.
const OUTPUTS = [
  { out: new URL("../public/og-image.jpg", import.meta.url), W: 1200, H: 630, SAFE: 72 },
  { out: new URL("../../docs/github-social-preview.jpg", import.meta.url), W: 1280, H: 640, SAFE: 130 },
];

// Ereignis und Zeitpunkt fuer Karte UND Ganglinie: typische "Sturmflut" der App,
// angehalten am Scheitel (OFFSET_MIN > 0: danach, < 0: davor; 10-min-Raster).
const EVENT = "2024-Jitka";
const OFFSET_MIN = 0;
const events = JSON.parse(readFileSync(new URL("../public/surge_events.json", import.meta.url), "utf8"));
const ev = [...events.typical, ...events.events].find((e) => e.label === EVENT);
const peak = Date.parse(ev.peak);
const at = peak + OFFSET_MIN * 60e3;
const TZ = { timeZone: "Europe/Berlin" };
const fmt = (ms, o) => new Intl.DateTimeFormat("de-DE", { ...TZ, ...o }).format(ms);
// So beschriftet die App den Zeitpunkt ueber der Karte (format.ts, fmtDateYear).
const label = fmt(at, { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }).replace(",", "");

// SwiftShader: WebGL ohne GPU, sonst faellt die App auf die 2D-Karte zurueck.
const browser = await chromium.launch({
  args: ["--enable-unsafe-swiftshader", "--use-gl=angle", "--use-angle=swiftshader"],
});
const page = await browser.newPage({ viewport: { width: 1300, height: 900 }, deviceScaleFactor: 2 });
// Parzellen-Nummern und Ortsschilder sind im kleinen Vorschaubild nur Rauschen
// (in 3D Teil der Szene, daher schon aus dem Asset nehmen).
await page.route("**/overhaken.json", async (route) => {
  const json = await (await route.fetch()).json();
  for (const b of json.buildings) delete b.parzelle;
  json.labels = [];
  await route.fulfill({ json });
});
// Typische Ereignisse erreicht die App ueber ihre Stufe (#flut=sturmflut), Top-10 per Name.
const slug = (x) => x.toLowerCase().replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/\s+/g, "-");
await page.goto(`${APP}#flut=${slug(ev.stufe ?? EVENT)}`);
await page.waitForSelector(".map-3d canvas");
// Animation genau bei "at" anhalten: im Browser beobachten, von aussen waere der Klick zu spaet.
await page.evaluate(
  (l) =>
    new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error(`Zeitpunkt ${l} nicht getroffen`)), 30_000);
      const check = () => {
        if (!document.querySelector(".map-when").textContent.includes(l)) return;
        document.querySelector(".play-btn").click();
        clearTimeout(timer);
        seen.disconnect();
        resolve();
      };
      const seen = new MutationObserver(check);
      seen.observe(document.body, { subtree: true, childList: true, characterData: true });
      check();
    }),
  label,
);
// Karte auf Bildgroesse ziehen, ohne Bedienelemente.
const [MW, MH] = [760, 630];
await page.addStyleTag({
  content: `.map-zoom,.map-badge,.map-probe{display:none!important}
    .map-frame-3d{position:fixed!important;inset:0 auto auto 0;width:${MW}px!important;
      height:${MH}px!important;aspect-ratio:auto!important;border-radius:0!important;z-index:9999}`,
});
await page.waitForTimeout(800);
// Rechts ziehen verschiebt: Huetten nach oben, ueber die Ganglinien-Karte.
await page.mouse.move(MW / 2, MH / 2);
await page.mouse.down({ button: "right" });
await page.mouse.move(MW / 2 - 40, MH / 2 - 50, { steps: 3 });
await page.mouse.up({ button: "right" });
await page.mouse.move(1290, 890); // kein Hover-Tooltip im Bild
await page.waitForTimeout(1500);
const map = (await page.screenshot({ clip: { x: 0, y: 0, width: MW, height: MH } })).toString("base64");

// Ganglinie desselben Ereignisses am Pegel Over (Scheitel +-12 h wie die Animation),
// senkrechte Linie beim Kartenzeitpunkt, Gelaende- und Sturmflut-Marke.
const data = JSON.parse(readFileSync(new URL("../public/data.json", import.meta.url), "utf8"));
const sturmflut = data.sturmflut_lines.find((l) => l.stufe === "Sturmflut").cm;
const t0 = peak - 12 * 3600e3;
const t1 = peak + 12 * 3600e3;
const pts = ev.series.map(([t, v]) => [Date.parse(t), v]).filter(([t, v]) => v != null && t >= t0 && t <= t1);
const [CW, CH, PAD] = [469, 150, 8];
const vs = pts.map(([, v]) => v);
const [y0, y1] = [Math.min(...vs) - 20, Math.max(...vs, sturmflut) + 50];
const sx = (t) => ((t - t0) / (t1 - t0)) * CW;
const sy = (v) => PAD + (1 - (v - y0) / (y1 - y0)) * (CH - 2 * PAD);
const curve = pts.map(([t, v], i) => `${i ? "L" : "M"}${sx(t).toFixed(1)},${sy(v).toFixed(1)}`).join("");
const atV = pts.reduce((a, b) => (Math.abs(b[0] - at) < Math.abs(a[0] - at) ? b : a))[1];
const mark = (cm, color, text, below) => `
  <line x1="0" x2="${CW}" y1="${sy(cm)}" y2="${sy(cm)}" stroke="${color}" stroke-width="1.5"
    stroke-dasharray="6 4"/>
  <text x="2" y="${sy(cm) + (below ? 14 : -4)}" fill="${color}" font-size="12">${text}</text>`;
const chart = `<svg width="${CW}" height="${CH}" viewBox="0 0 ${CW} ${CH}">
  ${mark(data.gelaende_cm, "#e33", "Wasser auf dem Gelände", true)}
  ${mark(sturmflut, "#b45309", "Sturmflut")}
  <line x1="${sx(at)}" x2="${sx(at)}" y1="${sy(atV) + 8}" y2="${CH}" stroke="#94a3b8" stroke-width="1.5"/>
  <path d="${curve}" fill="none" stroke="#1d8fe1" stroke-width="3"/>
  <circle cx="${sx(at)}" cy="${sy(atV)}" r="5.5" fill="#1d8fe1" stroke="#fff" stroke-width="2"/>
  <text x="${sx(at)}" y="${sy(atV) - 10}" text-anchor="middle" fill="#0b2540" font-size="13" font-weight="700">${Math.round(atV)} cm</text>
  <text x="${sx(at) + 5}" y="${CH - 4}" fill="#64748b" font-size="13">${fmt(at, { hour: "2-digit", minute: "2-digit" })} Uhr</text>
</svg>`;
const title = `Sturmflut ${fmt(peak, { day: "2-digit", month: "2-digit", year: "numeric" })} (${EVENT.split("-")[1]})`;

const icon = readFileSync(new URL("../index.html", import.meta.url), "utf8").match(
  /rel="icon"\s+href="(data:image\/svg\+xml,[^"]+)"/,
)[1];

for (const { out, W, H, SAFE } of OUTPUTS) {
const card = await browser.newPage({ viewport: { width: W, height: H } });
await card.setContent(`<!doctype html><html lang="de"><head><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0; }
  body { width: ${W}px; height: ${H}px; overflow: hidden; background: #0b2540;
    font-family: Inter, system-ui, -apple-system, "Segoe UI", sans-serif; color: #fff; }
  .map { position: absolute; top: 0; right: 0; width: ${W - 440}px; height: ${H}px;
    background: url(data:image/png;base64,${map}) center / cover; }
  .fade { position: absolute; inset: 0;
    background: linear-gradient(90deg, #0b2540 0, #0b2540 ${SAFE + 400}px, rgba(11,37,64,.8) ${SAFE + 490}px,
      rgba(11,37,64,0) ${SAFE + 660}px); }
  .text { position: absolute; left: ${SAFE}px; top: 60px; bottom: 56px; width: 470px;
    display: flex; flex-direction: column; }
  .brand { display: flex; align-items: center; gap: 14px; font-size: 22px;
    letter-spacing: .08em; text-transform: uppercase; color: #8fcaff; font-weight: 600; }
  .brand img { width: 48px; height: 48px; }
  h1 { margin-top: 30px; font-size: 60px; line-height: 1.04; font-weight: 800;
    letter-spacing: -.02em; }
  p { margin-top: 26px; font-size: 25px; line-height: 1.4; color: #d6e6f5; }
  .cta { margin-top: auto; align-self: flex-start; font-size: 24px; font-weight: 700;
    padding: 13px 24px; border-radius: 12px; background: #1d8fe1; color: #fff;
    box-shadow: 0 6px 20px rgba(29,143,225,.45); }
  .fc { position: absolute; right: ${SAFE}px; bottom: 24px; padding: 14px 16px 12px;
    border-radius: 14px; background: #fff; color: #0b2540;
    box-shadow: 0 8px 28px rgba(0,0,0,.35); }
  .fc h2 { font-size: 17px; font-weight: 700; margin-bottom: 8px; display: flex; gap: 14px;
    align-items: center; }
  .fc h2 small { font-size: 14px; font-weight: 500; color: #475569; display: flex; gap: 6px;
    align-items: center; }
</style></head><body>
  <div class="map"></div><div class="fade"></div>
  <div class="text">
    <div class="brand"><img src="${icon}" alt="">Tideelbe · Elbe-km 605</div>
    <h1>Wasserstands&shy;vorhersage Overwerder</h1>
    <p>Tidekurve für die nächsten Tage aus BSH-Vorhersagen – mit Sturmflut-Karte für Overhaken.</p>
    <div class="cta">Wasserstand jetzt prüfen →</div>
  </div>
  <div class="fc">
    <h2>${title}<small>Pegel Over, Karte zur selben Zeit</small></h2>
    ${chart}
  </div>
</body></html>`);
await card.waitForLoadState("networkidle");
writeFileSync(out, await card.screenshot({ type: "jpeg", quality: 85 }));
console.log(`Geschrieben: ${out.pathname} (${W}x${H})`);
}
await browser.close();
