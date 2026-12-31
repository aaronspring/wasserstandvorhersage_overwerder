import { Component, lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState, type MouseEvent as ReactMouseEvent, type ReactNode } from "react";

import PlayButton from "./PlayButton";
import {
  setCursor,
  slug,
  toggleRunning,
  useCursor,
  useRunning,
  useScenarioEnd,
  type Scenario,
} from "./cursor";
import { FLOOD_HALF_MS, findEvent, useEvents, type Events, type SurgeEvent } from "./events";
import { MAX_ZOOM, useZoom } from "./useZoom";
import { fmtDateShort, fmtTime, fmtWeekday } from "./format";
import type { Payload, Point } from "./types";
import type { CellWater, Controls3D, Pick3D } from "./Map3D";
import InfoMenu, { EXPLAINERS } from "./InfoMenu";
import { VEREINE, vereinFromUrl, vereinToUrl, type Verein } from "./vereine";

// Karte der Kolonie Overhaken (bzw. des gewaehlten Vereins, `vereine.ts`)
// zum per Klick fixierten Zeitpunkt (sonst
// Mauszeiger im Chart, sonst "jetzt"). Zelle nass, sobald das laufende Maximum des
// Wasserstands ihre Ueberlaufhoehe erreicht; Spiegel = max(Wasserstand,
// Ueberlaufhoehe - Versickerung seit dem letzten Kontakt zum Strom), Tiefe =
// Spiegel - Gelaende. Stauwasser in Senken versickert also, aber langsam
// (Boden nach der Flut gesaettigt).
// Trockener Boden schluckt beim Auflauf zuerst Wasser: Oberflaechenwasser steht
// erst, wenn der Anstieg die Versickerung uebersteigt (Bodenspeicher, `pondFn`).
// Gelaende-Asset aus `inundation.py` (web/public/<verein>.json),
// Methodik in docs/INUNDATION.md.

// three.js als eigenes Paket, damit Diagramm und Vorhersage nicht darauf warten.
const Map3D = lazy(() => import("./Map3D"));

/** Scheitert 3D (Paket nicht geladen, Grafikfehler), bleibt die Seite stehen. */
class Fallback2D extends Component<{ onFail: () => void; children: ReactNode }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch() {
    this.props.onFail();
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

/** 3D ist Standard; ohne WebGL bleibt es bei der 2D-Karte. */
const hasWebGL = () => {
  const gl = document.createElement("canvas").getContext("webgl2");
  gl?.getExtension("WEBGL_lose_context")?.loseContext(); // Kontexte sind knapp
  return !!gl;
};
const EXAG = 3; // Ueberhoehung von Gelaende und Wasser in 3D

// Animation: Scheitel -12 h ... +12 h in 10-min-Schritten, 144 Bilder in ~15 s,
// dann von vorn.
const ANIM_HALF_MS = FLOOD_HALF_MS;
const ANIM_STEP_MS = 10 * 60_000;
const ANIM_TICK_MS = 100;

const LAND = 0;
const RIVER = 1;
const MAX_DEPTH_CM = 250;

interface Building {
  nr: number;
  alkis_id: string;
  /** Parzellen-Nummer laut Lageplan der Kolonie (z. B. "101", "Garage"). */
  parzelle?: string;
  address: string;
  base_m: number;
  spill_m: number | null;
  ring: [number, number][];
  /** LoD2-Flaechen [Ost, Nord, m NHN]; fehlen in aelteren Assets. */
  walls?: [number, number, number][][];
  roof?: [number, number, number][][];
}

interface Asset {
  extent: [number, number, number, number];
  cell_m: number;
  width: number;
  height: number;
  gauge_zero_m_nhn: number;
  drain_m_per_h?: number;
  nodata: number;
  z_cm: string;
  spill_cm: string;
  cls: string;
  shade: string;
  flow_m_s?: number | null;
  soil?: Soil | null;
  lag_min?: string | null;
  photo?: { file: string; credit: string } | null;
  labels: [string, number, number][];
  buildings: Building[];
}

// Bodenspeicher (config.SOIL_*): Porenraum, Wasserleitfaehigkeit, Saugspannung,
// max. Maechtigkeit ueber dem Grundwasser, Tage fuers Grundwasser-Mittel.
interface Soil {
  porosity: number;
  kf_m_per_h: number;
  suction_m: number;
  max_depth_m: number;
  gw_days: number;
}

interface Grid {
  verein: Verein;
  a: Asset;
  z: Int16Array;
  spill: Int16Array;
  cls: Uint8Array;
  shade: Uint8Array;
  lag: Uint8Array | null; // Fliesszeit vom Strom je Zelle, Minuten
  hasBed: boolean; // Strom mit Sohlhoehen (DGM-W) -> Elbstrand faellt trocken
}

function bytes(b64: string): ArrayBuffer {
  const s = atob(b64);
  const out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out.buffer;
}

function decode(a: Asset, verein: Verein): Grid {
  const z = new Int16Array(bytes(a.z_cm));
  const cls = new Uint8Array(bytes(a.cls));
  return {
    verein,
    a,
    z,
    spill: new Int16Array(bytes(a.spill_cm)),
    cls,
    shade: new Uint8Array(bytes(a.shade)),
    lag: a.lag_min ? new Uint8Array(bytes(a.lag_min)) : null,
    hasBed: cls.some((c, i) => c === RIVER && z[i] !== a.nodata),
  };
}

// Wasserstand am Pegel (cm NHN): Over-Messung, danach Overwerder-Vorhersage.
interface Level {
  t: number[];
  v: number[]; // cm NHN
  runMax: number[];
  obsEnd: number; // letzter Messzeitpunkt (ms), -inf ohne Messung
}

function buildLevel(data: Payload, gaugeZero: number): Level | null {
  const toCm = (p: Point): [number, number] => [
    Date.parse(p[0]),
    p[1] + gaugeZero * 100,
  ];
  const obs = (data.series.over ?? []).map(toCm);
  const obsEnd = obs.length ? obs[obs.length - 1][0] : -Infinity;
  const fc = (data.series.overwerder ?? []).map(toCm).filter(([t]) => t > obsEnd);
  return levelFrom([...obs, ...fc], obsEnd);
}

// Szenario-Kurve: Ereignis (cm ueber PNP); alles gilt als Messung.
function buildEventLevel(ev: SurgeEvent, gaugeZero: number): Level | null {
  const pts = ev.series.map((p): [number, number] => [Date.parse(p[0]), p[1] + gaugeZero * 100]);
  return levelFrom(pts, Infinity);
}

function levelFrom(pts: [number, number][], obsEnd: number): Level | null {
  const all = [...pts].sort((x, y) => x[0] - y[0]);
  if (!all.length) return null;
  const t = all.map((p) => p[0]);
  const v = all.map((p) => p[1]);
  const runMax: number[] = [];
  v.forEach((x, i) => runMax.push(i ? Math.max(runMax[i - 1], x) : x));
  return { t, v, runMax, obsEnd };
}

// Wasserstand und laufendes Maximum zum Zeitpunkt `ms` (linear interpoliert).
interface LevelAt {
  now: number;
  max: number;
  at: number;
  lo: number; // letzter Stuetzpunkt <= at
}

function levelAt(L: Level, ms: number): LevelAt {
  const n = L.t.length;
  const at = Math.min(Math.max(ms, L.t[0]), L.t[n - 1]);
  let lo = 0;
  let hi = n - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (L.t[mid] <= at) lo = mid;
    else hi = mid;
  }
  const f = L.t[hi] > L.t[lo] ? (at - L.t[lo]) / (L.t[hi] - L.t[lo]) : 0;
  const now = L.v[lo] + f * (L.v[hi] - L.v[lo]);
  return { now, max: Math.max(L.runMax[lo], now), at, lo };
}

// Wasserspiegel (cm NHN) einer Zelle mit Ueberlaufhoehe `spill` zum Zeitpunkt
// lv: verbunden -> Strom; sonst Schwelle minus Versickerung seit dem letzten
// Zeitpunkt, an dem der Strom die Schwelle noch erreichte. Ergebnis je
// Schwellenwert gecacht (viele Zellen teilen sich ganze cm).
function surfaceFn(L: Level, lv: LevelAt, drainCmH: number) {
  // back[k] = max(v[lo-k .. lo]): nicht fallend in k -> binaere Suche.
  const back: number[] = [];
  for (let j = lv.lo, m = -Infinity; j >= 0; j--) {
    m = Math.max(m, L.v[j]);
    back.push(m);
  }
  const cache = new Map<number, number>();
  return (spill: number): number => {
    if (lv.now >= spill || drainCmH <= 0) return Math.max(lv.now, spill);
    const hit = cache.get(spill);
    if (hit != null) return hit;
    let lo = 0;
    let hi = back.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (back[mid] >= spill) hi = mid;
      else lo = mid + 1;
    }
    // Letzter Stuetzpunkt mit Wasserstand >= Schwelle; danach faellt er
    // darunter -> Kreuzungszeit linear zwischen ihm und dem Folgewert (bzw.
    // dem aktuellen Wert) interpolieren.
    const j = lv.lo - lo;
    const t2 = j < lv.lo ? L.t[j + 1] : lv.at;
    const v2 = j < lv.lo ? L.v[j + 1] : lv.now;
    const v1 = L.v[j];
    const tLast = v1 > v2 ? L.t[j] + ((v1 - spill) / (v1 - v2)) * (t2 - L.t[j]) : L.t[j];
    const hrs = Math.max(0, (lv.at - tLast) / 3.6e6);
    const s = Math.max(lv.now, spill - drainCmH * hrs);
    cache.set(spill, s);
    return s;
  };
}

// Kumulative Versickerung (cm) nach `hrs` Stunden Wasser auf der Zelle
// (Philip): S*sqrt(t) + kf*t, Sorptivitaet S = sqrt(2*kf*Saugspannung*Porenraum).
function infiltratedCm(s: Soil, hrs: number): number {
  const kf = s.kf_m_per_h * 100;
  const sorp = Math.sqrt(2 * kf * s.suction_m * 100 * s.porosity);
  return sorp * Math.sqrt(hrs) + kf * hrs;
}

// Zeitpunkt (ms), ab dem auf einer Zelle (Ueberlaufhoehe `spill`, Gelaende `z`,
// cm NHN) Wasser steht; Infinity = nie (nicht erreicht oder ganz versickert).
// Ohne Boden: sobald der Wasserstand die Ueberlaufhoehe erreicht. Mit Boden
// schluckt der Porenraum ueber dem Grundwasser erst Wasser: Es steht, sobald die
// Tiefe die bisherige Versickerung (hoechstens den Porenraum) uebersteigt, also
// sobald das Wasser schneller steigt, als der Boden versickert. Gezaehlt wird
// nur Zeit mit Verbindung zum Strom; zwischen Stuetzpunkten linear, der
// Zeitpunkt wird im Intervall per Bisektion bestimmt. Grundwasser = mittlerer
// Wasserstand der `gw_days` Tage vor dem ersten Kontakt (folgt der Elbe
// gedaempft); ist die Kurve dafuer zu kurz (Szenarien, ~3 Tage), das Mittel
// ihres ersten Tages. Zellen, die schon am Anfang der Kurve nass sind, gelten
// als gesaettigt. Haengt nur von der Kurve ab, nicht vom Zeitpunkt; ganzzahlige
// Zellwerte werden je (spill, z) gecacht.
function pondFn(L: Level, soil: Soil | null) {
  const n = L.t.length;
  const pre = [0];
  for (const x of L.v) pre.push(pre[pre.length - 1] + x);
  // sufMax[k] = max(v[k..n-1]), nicht steigend: hoechster kuenftiger Stand.
  const sufMax = new Array<number>(n);
  for (let k = n - 1, m = -Infinity; k >= 0; k--) {
    m = Math.max(m, L.v[k]);
    sufMax[k] = m;
  }
  const firstAtLeast = (arr: number[], x: number) => {
    let lo = 0;
    let hi = arr.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (arr[mid] >= x) hi = mid;
      else lo = mid + 1;
    }
    return lo;
  };
  const day1 = Math.max(firstAtLeast(L.t, L.t[0] + 864e5), 1);
  const baseGw = pre[day1] / day1;

  const compute = (spill: number, z: number): number => {
    const i = firstAtLeast(L.runMax, spill);
    if (i >= n) return Infinity;
    // runMax[i-1] < spill <= v[i] -> Kreuzung linear interpolieren
    const reach =
      i > 0
        ? L.t[i - 1] + ((spill - L.v[i - 1]) / (L.v[i] - L.v[i - 1])) * (L.t[i] - L.t[i - 1])
        : L.t[0];
    if (!soil || i === 0) return reach;
    const from = reach - soil.gw_days * 864e5;
    let gw = baseGw;
    if (from >= L.t[0]) {
      const a = firstAtLeast(L.t, from);
      gw = i > a ? (pre[i] - pre[a]) / (i - a) : L.v[i - 1];
    }
    const cap = soil.porosity * Math.min(Math.max(z - gw, 0), soil.max_depth_m * 100);
    if (cap <= 0) return reach;
    const lost = (wetH: number) => Math.min(infiltratedCm(soil, wetH), cap);
    let wetH = 0;
    let t0 = reach;
    let v0 = spill;
    for (let k = i; k < n; k++) {
      // Der hoechste kuenftige Stand reicht nicht mehr ueber die bisherige
      // Versickerung (die nur waechst) -> hier steht nie Wasser.
      if (sufMax[k] < spill || sufMax[k] - z <= lost(wetH)) return Infinity;
      const t1 = L.t[k];
      const v1 = L.v[k];
      const dh = (t1 - t0) / 3.6e6;
      // Stunden mit Verbindung im Teilintervall [t0, t0 + f*(t1-t0)].
      const above = (f: number): number => {
        if (v0 >= spill && v1 >= spill) return f * dh;
        if (v0 < spill && v1 < spill) return 0;
        const c = (spill - v0) / (v1 - v0);
        return (v0 >= spill ? Math.min(f, c) : Math.max(0, f - c)) * dh;
      };
      const stands = (f: number): boolean => {
        const v = v0 + f * (v1 - v0);
        return v >= spill && v - z > lost(wetH + above(f));
      };
      if (stands(1)) {
        if (stands(0)) return t0;
        let lo = 0;
        let hi = 1;
        for (let it = 0; it < 12; it++) {
          const mid = (lo + hi) / 2;
          if (stands(mid)) hi = mid;
          else lo = mid;
        }
        return t0 + hi * (t1 - t0);
      }
      wetH += above(1);
      t0 = t1;
      v0 = v1;
    }
    return Infinity;
  };

  const cache = new Map<number, number>();
  return (spill: number, z: number): number => {
    if (!Number.isInteger(spill) || !Number.isInteger(z)) return compute(spill, z);
    const key = (spill + 32768) * 65536 + (z + 32768);
    let res = cache.get(key);
    if (res == null) {
      res = compute(spill, z);
      cache.set(key, res);
    }
    return res;
  };
}

// Wasser je Fliesszeit: Eine Zelle, die `lag` Minuten Fliessweg vom Strom
// entfernt liegt, sieht den Wasserstand von vor `lag` Minuten (laufendes
// Maximum, Spiegel, Versickerung). Je Fliesszeit gecacht (ganze Minuten).
interface Water {
  max: number;
  surface: (spill: number) => number;
  /** Steht Wasser auf der Zelle (erreicht und nicht mehr vom Boden geschluckt)? */
  wet: (spill: number, z: number) => boolean;
  /** Mit dem Strom verbunden, aber das Wasser versickert bisher ganz im Boden. */
  soaking: (spill: number, z: number) => boolean;
}

function waterFn(L: Level, when: number, drainCmH: number, pond: (s: number, z: number) => number) {
  const cache = new Map<number, Water>();
  return (lag: number): Water => {
    let w = cache.get(lag);
    if (!w) {
      const lv = levelAt(L, when - lag * 60_000);
      const max = lv.max;
      w = {
        max,
        surface: surfaceFn(L, lv, drainCmH),
        wet: (sp, z) => sp <= max && pond(sp, z) <= lv.at,
        soaking: (sp, z) => lv.now >= sp && pond(sp, z) > lv.at,
      };
      cache.set(lag, w);
    }
    return w;
  };
}

// Wassertiefe (cm) ueber der Sohle einer Strom-Zelle; <= 0 = trockengefallener
// Elbstrand. null ohne Sohlhoehe (alte Assets). Rinnen-Zellen (Wasserquelle,
// ohne Ueberlaufhoehe) sind mit dem Strom verbunden: Spiegel = Wasserstand.
function bedDepth(g: Grid, i: number, wa: Water): number | null {
  const z = g.z[i];
  if (z === g.a.nodata) return null;
  const sp = g.spill[i] === g.a.nodata ? z : g.spill[i];
  return sp <= wa.max ? wa.surface(sp) - z : 0;
}


// Fliesszeit (min) am Gebaeude: Zelle unter dem Grundriss-Schwerpunkt.
function buildingLag(g: Grid, ring: [number, number][]): number {
  if (!g.lag || !ring.length) return 0;
  const cx = ring.reduce((s, p) => s + p[0], 0) / ring.length;
  const cy = ring.reduce((s, p) => s + p[1], 0) / ring.length;
  const col = Math.min(g.a.width - 1, Math.max(0, Math.floor(cx / g.a.cell_m)));
  const row = Math.min(g.a.height - 1, Math.max(0, g.a.height - 1 - Math.floor(cy / g.a.cell_m)));
  return g.lag[row * g.a.width + col];
}

// Blaustufen fuer 0..MAX_DEPTH_CM (hell -> dunkel).
const RAMP: [number, number, number][] = [
  [198, 225, 245],
  [107, 174, 214],
  [33, 113, 181],
  [8, 48, 107],
];
function depthRgb(cm: number): [number, number, number] {
  const x = (Math.min(Math.max(cm, 0), MAX_DEPTH_CM) / MAX_DEPTH_CM) * (RAMP.length - 1);
  const i = Math.min(Math.floor(x), RAMP.length - 2);
  const f = x - i;
  const a = RAMP[i];
  const b = RAMP[i + 1];
  return [0, 1, 2].map((k) => Math.round(a[k] + f * (b[k] - a[k]))) as [
    number,
    number,
    number,
  ];
}
const css = ([r, g, b]: [number, number, number]) => `rgb(${r},${g},${b})`;

// Kartenstile fuer den Gelaende-Hintergrund (Wasser wird immer darueber gelegt).
export type MapStyle = "hoehe" | "luftbild" | "atlas";
export const MAP_STYLES: { key: MapStyle; label: string; title: string }[] = [
  { key: "hoehe", label: "Höhen", title: "Höhenstufen grün → gelb → braun, mit Schummerung" },
  { key: "luftbild", label: "Luftbild", title: "Luftbild (DOP, LGV Hamburg)" },
  { key: "atlas", label: "Atlas", title: "Heller Kartenstil mit 1-m-Höhenlinien" },
];
const isStyle = (v: unknown): v is MapStyle => MAP_STYLES.some((m) => m.key === v);

type Rgb = [number, number, number];

function ramp(stops: [number, Rgb][], x: number): Rgb {
  if (x <= stops[0][0]) return stops[0][1];
  for (let k = 1; k < stops.length; k++) {
    const [x1, c1] = stops[k];
    if (x <= x1) {
      const [x0, c0] = stops[k - 1];
      const f = (x - x0) / (x1 - x0);
      return [0, 1, 2].map((j) => c0[j] + f * (c1[j] - c0[j])) as Rgb;
    }
  }
  return stops[stops.length - 1][1];
}

// Hoehenstufen in cm NHN (Vorland ~1-4 m, Sommerdeich ~4-5 m, Hauptdeich ~8 m).
const HYPSO: [number, Rgb][] = [
  [0, [62, 134, 92]],
  [200, [118, 176, 104]],
  [350, [196, 214, 136]],
  [450, [232, 214, 150]],
  [600, [196, 150, 100]],
  [850, [150, 112, 84]],
];
const CONTOUR_CM = 100;
const SAND: Rgb = [226, 204, 150];

function landRgb(style: MapStyle, z: number, s: number, edge: boolean): Rgb {
  const light = s / 255;
  if (style === "atlas") {
    const k = 0.9 + 0.12 * light;
    const c: Rgb = edge ? [196, 184, 160] : [243, 239, 228];
    return [c[0] * k, c[1] * k, c[2] * k];
  }
  const base = ramp(HYPSO, z);
  const k = 0.55 + 0.6 * light;
  return [base[0] * k, base[1] * k, base[2] * k];
}

function paint(
  ctx: CanvasRenderingContext2D,
  g: Grid,
  water: (lag: number) => Water,
  dark: boolean,
  style: MapStyle,
): void {
  const { width: w, height: h, nodata } = g.a;
  const img = ctx.createImageData(w, h);
  const px = img.data;
  const atlas = style === "atlas";
  // Luftbild: nur das Hochwasser auf das Luftbild legen, Rest transparent.
  const photo = style === "luftbild";
  const river: number[] = atlas ? [170, 211, 223] : [120, 172, 214];
  const other: number[] = atlas ? [190, 222, 232] : [150, 190, 220];
  const sand: number[] = atlas ? [240, 226, 190] : SAND;
  const dim = dark ? 0.62 : 1;
  const band = (v: number) => Math.floor(v / CONTOUR_CM);
  for (let i = 0; i < w * h; i++) {
    const o = i * 4;
    let rgb: number[];
    let alpha = 255;
    const bed =
      g.cls[i] === RIVER ? bedDepth(g, i, water(g.lag ? g.lag[i] : 0)) : null;
    if (bed != null) {
      // Strom mit Sohle: nass -> Tiefe ueber der Sohle auf derselben Blauskala
      // wie das Gelaende (sonst wirkt ein tiefer Priel flacher als die
      // ueberflutete Wiese), trocken -> Strand (auch auf dem Luftbild, das
      // einen anderen Tidestand zeigt).
      let ground = sand;
      if (!atlas && !photo) {
        const k = 0.75 + 0.35 * (g.shade[i] / 255);
        ground = sand.map((c) => Math.min(255, c * k));
      }
      if (bed < 1) {
        rgb = ground;
        if (photo) alpha = 210;
      } else if (photo) {
        rgb = depthRgb(bed);
        alpha = 200;
      } else {
        const c = depthRgb(bed);
        rgb = [0, 1, 2].map((j) => c[j] * 0.8 + ground[j] * 0.2);
      }
    } else if (photo) {
      alpha = 0;
      rgb = [0, 0, 0];
      const sp = g.spill[i];
      const wa = water(g.lag ? g.lag[i] : 0);
      if (g.cls[i] === LAND && sp !== nodata && wa.wet(sp, g.z[i])) {
        const d = wa.surface(sp) - g.z[i];
        if (d >= 1) {
          rgb = depthRgb(d);
          alpha = 200;
        }
      }
    } else if (g.cls[i] === RIVER) rgb = river;
    else if (g.cls[i] !== LAND) rgb = other;
    else {
      const s = g.shade[i];
      const z = g.z[i];
      let edge = false;
      if (atlas) {
        const r = i % w < w - 1 ? g.z[i + 1] : nodata;
        const d = i + w < w * h ? g.z[i + w] : nodata;
        edge =
          (r !== nodata && band(r) !== band(z)) || (d !== nodata && band(d) !== band(z));
      }
      rgb = landRgb(style, z, s, edge);
      const sp = g.spill[i];
      const wa = water(g.lag ? g.lag[i] : 0);
      if (sp !== nodata && wa.wet(sp, z)) {
        const d = wa.surface(sp) - z;
        if (d >= 1) {
          const c = depthRgb(d);
          const k = 0.8;
          rgb = [0, 1, 2].map((j) => c[j] * k + rgb[j] * (1 - k));
        }
      }
    }
    px[o] = rgb[0] * dim;
    px[o + 1] = rgb[1] * dim;
    px[o + 2] = rgb[2] * dim;
    px[o + 3] = alpha;
  }
  ctx.putImageData(img, 0, 0);
}

const fmtDateYear = (ms: number) =>
  new Intl.DateTimeFormat("de-DE", {
    timeZone: "Europe/Berlin",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  })
    .format(ms)
    .replace(",", "");

interface ScenarioLevel {
  ev: SurgeEvent;
  level: Level;
  peak: number;
  badge: string;
}

// Top- oder letzte Sturmflut bzw. typisches echtes Ereignis der Schwelle: Over-Messkurve.
function scenarioLevel(s: Scenario | null, ev: Events, gaugeZero: number): ScenarioLevel | null {
  const e = findEvent(s, ev);
  const level = e && buildEventLevel(e, gaugeZero);
  if (!e || !level) return null;
  return {
    ev: e,
    level,
    peak: Date.parse(e.peak),
    badge: [e.rank && `#${e.rank}`, e.stufe && `${e.stufe}:`, e.label].filter(Boolean).join(" "),
  };
}

export default function OverhakenMap({
  data,
  dark,
}: {
  data: Payload;
  dark: boolean;
}) {
  const [grid, setGrid] = useState<Grid | null>(null);
  const [verein, setVerein] = useState(vereinFromUrl);
  const [failed, setFailed] = useState<Verein | null>(null);
  const [threeD, setThreeD] = useState(hasWebGL);
  const [exag, setExag] = useState(1); // 1x: Wasserhoehe an den Huetten stimmt
  const canvas = useRef<HTMLCanvasElement>(null);
  const frame = useRef<HTMLDivElement>(null);
  const cursor = useCursor();
  const [chosenStyle, setStyle] = useState<MapStyle>(() => {
    try {
      const v = localStorage.getItem("overhaken-style");
      if (isStyle(v)) return v;
    } catch {
      // ohne Speicher: Standardstil
    }
    return "luftbild";
  });
  const chooseStyle = (v: MapStyle) => {
    setStyle(v);
    try {
      localStorage.setItem("overhaken-style", v);
    } catch {
      // ignorieren
    }
  };

  // Die alte Karte bleibt stehen, bis das Asset des neuen Vereins da ist.
  const [attempt, setAttempt] = useState(0); // "Erneut versuchen"
  useEffect(() => {
    let stale = false;
    setFailed(null);
    fetch(`${import.meta.env.BASE_URL}${verein.key}.json`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((a: Asset) => {
        if (!stale) setGrid(decode(a, verein));
      })
      .catch(() => {
        if (!stale) setFailed(verein);
      });
    return () => {
      stale = true;
    };
  }, [verein, attempt]);
  // Zurueck/Vor im Browser.
  useEffect(() => {
    const onPop = () => setVerein(vereinFromUrl());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  const chooseVerein = (key: string) => {
    const v = VEREINE.find((x) => x.key === key) ?? VEREINE[0];
    setVerein(v);
    vereinToUrl(v);
  };

  const events = useEvents();

  // Klick auf eine Sturmflut-/Schwellen-Linie im Chart: Ereigniskurve statt der
  // Vorhersage, animiert um den Scheitel; Klick auf die Karte haelt an/spielt weiter.
  const scen = useMemo(
    () => (grid ? scenarioLevel(cursor.scenario, events, grid.a.gauge_zero_m_nhn) : null),
    [cursor.scenario, events, grid],
  );
  const forecastLevel = useMemo(
    () => (grid ? buildLevel(data, grid.a.gauge_zero_m_nhn) : null),
    [data, grid],
  );
  const level = scen?.level ?? forecastLevel;

  const [clock, setClock] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setClock(Date.now()), 60_000);
    return () => clearInterval(id);
  }, []);

  // Ein Klick ins Diagramm fixiert den Zeitpunkt; Hover im Diagramm aendert ihn
  // dann nicht mehr, damit man auf der Karte in Ruhe die Tiefen abfahren kann.
  const source: "hover" | "pinned" | "now" | "scenario" = scen
    ? "scenario"
    : cursor.pinned != null
      ? "pinned"
      : cursor.hover != null
        ? "hover"
        : "now";
  // Animationszeitpunkt samt Ereignis (Scheitel), damit beim Wechsel kein Bild
  // mit der Zeit des alten Ereignisses auf der neuen Kurve entsteht.
  const [anim, setAnim] = useState<{ peak: number; t: number } | null>(null);
  // Klick in die Kurve waehrend des Replays: Karte springt auf den Zeitpunkt der
  // Ablese-Linie und haelt dort an.
  const pinT =
    scen && cursor.pinned != null && Math.abs(cursor.pinned - scen.peak) <= ANIM_HALF_MS
      ? cursor.pinned
      : null;
  const running = useRunning();
  useEffect(() => {
    if (!scen || pinT == null) return;
    // Nach dem Loesen der Linie ab hier weiterspielen.
    setAnim({ peak: scen.peak, t: pinT });
    setCursor({ playing: true });
  }, [scen, pinT]);
  useEffect(() => {
    if (!scen || !running) return;
    const lo = scen.peak - ANIM_HALF_MS;
    const hi = scen.peak + ANIM_HALF_MS;
    const id = setInterval(
      () =>
        setAnim((a) => {
          const t = a?.peak === scen.peak ? a.t + ANIM_STEP_MS : lo;
          return { peak: scen.peak, t: t > hi ? lo : t };
        }),
      ANIM_TICK_MS,
    );
    return () => clearInterval(id);
  }, [scen, running]);
  const animT = scen
    ? (pinT ?? (anim?.peak === scen.peak ? anim.t : scen.peak - ANIM_HALF_MS))
    : null;
  // Animationszeitpunkt fuer die senkrechte Linie im Chart.
  useEffect(() => setCursor({ anim: animT }), [animT]);
  // Hash ohne passendes Ereignis (#flut=11, Tippfehler): Szenario loesen statt
  // still die Vorhersage mit einem toten Szenario zu zeigen.
  const loaded = events.events.length + events.typical.length > 0;
  useEffect(() => {
    if (grid && loaded && cursor.scenario && !scen) setCursor({ scenario: null });
    // Alter Rang-Link (#flut=1) -> Namens-Hash (#flut=2013-xaver).
    const s = cursor.scenario;
    if (s?.kind === "event" && scen && s.id !== slug(scen.ev.label))
      setCursor({ scenario: { kind: "event", id: slug(scen.ev.label) } });
  }, [grid, loaded, cursor.scenario, scen]);
  // Klick (kein Ziehen/Zoomen) auf die Karte: Animation anhalten/fortsetzen.
  const downAt = useRef<{ x: number; y: number } | null>(null);
  const when = animT ?? cursor.pinned ?? cursor.hover ?? clock;

  // Mauszeiger ueber der Karte: Position in % des Rahmens (fuer die Anzeige)
  // und in % der (gezoomten) Karte (ax/ay, fuer die Rasterzelle).
  const [probe, setProbe] = useState<Pick3D | null>(null);
  const controls3D = useRef<Controls3D | null>(null);
  const lv = level ? levelAt(level, when) : null;
  const drainCmH = (grid?.a.drain_m_per_h ?? 0) * 100;
  const soil = grid?.a.soil ?? null;
  // Zeitunabhaengig je Kurve: wann auf einer Zelle Wasser steht.
  const pond = useMemo(() => (level ? pondFn(level, soil) : null), [level, soil]);
  const water = useMemo(
    () => (level && lv && pond ? waterFn(level, lv.at, drainCmH, pond) : null),
    // lv ist aus level/when abgeleitet; at (ms) reicht als Abhaengigkeit.
    [level, lv?.at, drainCmH, pond],
  );

  // Wasser je Zelle fuer die 3D-Ansicht, gleiche Rechnung wie `paint`.
  const cellWater = useCallback<CellWater>(
    (i) => {
      if (!grid || !water) return null;
      const wa = water(grid.lag ? grid.lag[i] : 0);
      const z = grid.z[i];
      const sp = grid.spill[i];
      const { nodata } = grid.a;
      let depth: number | null = null;
      if (grid.cls[i] === RIVER) depth = bedDepth(grid, i, wa);
      else if (grid.cls[i] === LAND && sp !== nodata && wa.wet(sp, z)) depth = wa.surface(sp) - z;
      return depth != null && depth >= 1 ? { surface: z + depth, depth } : null;
    },
    [grid, water],
  );

  const hasPhoto = !!grid?.a.photo;
  const style: MapStyle = chosenStyle === "luftbild" && grid && !hasPhoto ? "hoehe" : chosenStyle;
  // Boden fuer 3D: dieselbe Zeichnung wie 2D, nur trocken. Beim Luftbild ist das
  // nur der Elbstrand, der Rest bleibt durchsichtig.
  const groundMap = useMemo(() => {
    if (!grid || !threeD) return null;
    const c = document.createElement("canvas");
    c.width = grid.a.width;
    c.height = grid.a.height;
    const dry: Water = { max: -1e4, surface: () => -1e4, wet: () => false, soaking: () => false };
    paint(c.getContext("2d")!, grid, () => dry, false, style);
    return c;
  }, [grid, threeD, style]);

  const zoom = useZoom(frame, !!(grid && level && lv && water), (grid?.verein ?? verein).home);
  // Zurueck zur Vorhersage: Ausschnitt wie beim Start.
  useScenarioEnd(() => {
    zoom.reset();
    controls3D.current?.reset();
  });
  // Anderer Verein: dessen Startausschnitt, Ablesung der alten Karte verwerfen.
  // (Die 3D-Ansicht wird per `key` neu aufgebaut.)
  useEffect(() => {
    zoom.reset();
    setProbe(null);
  }, [grid, zoom.reset]);

  // Ohne Luftbild im Asset (WMS beim Erzeugen nicht erreichbar) waere der
  // Luftbild-Stil leer -> dann Hoehen zeigen.

  // Hoechstens einmal pro Bildschirmbild neu zeichnen (Hover feuert oefter).
  useEffect(() => {
    const ctx = canvas.current?.getContext("2d");
    if (threeD || !ctx || !grid || !water) return;
    const id = requestAnimationFrame(() => paint(ctx, grid, water, dark, style));
    return () => cancelAnimationFrame(id);
  }, [grid, water, dark, style, threeD]);

  const bldg = useMemo(() => {
    if (!grid || !level || !pond) return [];
    return grid.a.buildings.map((b) => ({
      ...b,
      points: b.ring.map(([x, y]) => `${x},${grid.a.height * grid.a.cell_m - y}`).join(" "),
      // Schwerpunkt (Eckenmittel ohne Schlusspunkt) fuer die Parzellen-Nummer.
      cx: b.ring.slice(0, -1).reduce((s, [x]) => s + x, 0) / Math.max(b.ring.length - 1, 1),
      cy:
        grid.a.height * grid.a.cell_m -
        b.ring.slice(0, -1).reduce((s, [, y]) => s + y, 0) / Math.max(b.ring.length - 1, 1),
      lag: buildingLag(grid, b.ring),
      onset:
        b.spill_m == null
          ? null
          : (() => {
              const t = pond(b.spill_m * 100, b.base_m * 100);
              return Number.isFinite(t) ? t + buildingLag(grid, b.ring) * 60_000 : null;
            })(),
    }));
  }, [grid, level, pond]);

  const picker = (
    <div className="card-head">
    <select
      className="map-verein"
      aria-label="Verein"
      value={verein.key}
      onChange={(e) => chooseVerein(e.target.value)}
    >
      {VEREINE.map((x) => (
        <option key={x.key} value={x.key}>
          {x.name}
        </option>
      ))}
    </select>
    <InfoMenu explainer={EXPLAINERS.ueberflutung} />
    </div>
  );
  const loadNote = failed ? (
    <p className="map-note" role="alert">
      Karte „{failed.short}“ konnte nicht geladen werden.{" "}
      <button type="button" className="chart-btn" onClick={() => setAttempt((n) => n + 1)}>
        Erneut versuchen
      </button>
    </p>
  ) : grid?.verein !== verein ? (
    <p className="map-note" role="status">
      Lade Karte „{verein.short}“ …
    </p>
  ) : null;
  if (!grid || !level || !lv || !water) {
    return (
      <section className="map-card">
        {picker}
        {loadNote}
      </section>
    );
  }

  const a = grid.a;
  const wm = a.width * a.cell_m;
  const hm = a.height * a.cell_m;
  const gz = a.gauge_zero_m_nhn;
  const overCm = lv.now - gz * 100;
  const forecast = lv.at > level.obsEnd;
  const status = bldg.map((b) => {
    const wa = water(b.lag);
    if (b.spill_m == null) return null;
    if (!wa.wet(b.spill_m * 100, b.base_m * 100)) return null;
    const d = wa.surface(b.spill_m * 100) - b.base_m * 100;
    return d >= 1 ? d : null;
  });
  const label = scen
    ? scen.badge
    : source === "hover"
      ? "Mauszeiger"
      : source === "pinned"
        ? "fixiert"
        : "jetzt";

  // Zoom: Beschriftungen behalten ihre Bildschirmgroesse. Parzellen-Nummern
  // erst, wenn sie sich nicht mehr ueberdecken (>= 1,4 Pixel je Meter).
  const v = zoom.view;
  const zoomed = v.k > 1.001;
  const pxPerM = (zoom.size.w / wm) * v.k;
  const showParz = pxPerM >= 1.4;
  const parzFont = 11 / Math.max(pxPerM, 1e-6);
  // Sichtbarer Ausschnitt in Metern (entspricht translate/scale der Raster-Ebenen).
  const { w: fw, h: fh } = zoom.size;
  const viewBox =
    fw > 0 && fh > 0
      ? `${(-v.x / (fw * v.k)) * wm} ${(-v.y / (fh * v.k)) * hm} ${wm / v.k} ${hm / v.k}`
      : `0 0 ${wm} ${hm}`;

  const bldgText = (b: (typeof bldg)[number], d: number | null) => [
    `${!b.parzelle ? "Gebäude ohne Nummer" : /^\d/.test(b.parzelle) ? `${grid.verein.osm ? "Hütte" : "Parzelle"} ${b.parzelle}` : b.parzelle}` +
      (b.address ? ` (${b.address})` : ""),
    `Boden ${b.base_m.toFixed(2)} m NHN`,
    d == null ? "trocken" : `Wasser ${Math.round(d)} cm über Boden`,
    b.onset == null
      ? "im Datenzeitraum nicht erreicht"
      : `nass ab ${fmtDateShort(b.onset)} ${fmtTime(b.onset)} Uhr`,
  ];

  // Wert an der Mausposition auf der Karte.
  let probeText: string[] | null = null;
  const hitBldg = probe?.alkisId ? bldg.findIndex((b) => b.alkis_id === probe.alkisId) : -1;
  if (hitBldg >= 0) probeText = bldgText(bldg[hitBldg], status[hitBldg]);
  else if (probe) {
    const col = Math.min(a.width - 1, Math.floor(probe.ax * a.width));
    const row = Math.min(a.height - 1, Math.floor(probe.ay * a.height));
    const i = row * a.width + col;
    const m = (cm: number) => (cm / 100).toFixed(2).replace(".", ",");
    const bed = grid.cls[i] === RIVER ? bedDepth(grid, i, water(grid.lag ? grid.lag[i] : 0)) : null;
    if (bed != null)
      probeText = [
        bed >= 1 ? `Elbe / Priel, Wassertiefe ${m(bed)} m` : "Elbstrand trockengefallen",
        `Sohle ${m(grid.z[i])} m NHN`,
      ];
    else if (grid.cls[i] === RIVER) probeText = ["Elbe / Priel"];
    else if (grid.cls[i] !== LAND) probeText = ["Gewässer"];
    else {
      const z = grid.z[i];
      const sp = grid.spill[i];
      const lag = grid.lag ? grid.lag[i] : 0;
      const wa = water(lag);
      const d = sp !== a.nodata && wa.wet(sp, z) ? wa.surface(sp) - z : 0;
      const soaking = sp !== a.nodata && wa.soaking(sp, z);
      probeText = [
        d >= 1 ? `Wassertiefe ${m(d)} m` : soaking ? "Wasser versickert im Boden" : "trocken",
        `Gelände ${m(z)} m NHN`,
      ];
      if (grid.lag && sp !== a.nodata) probeText.push(`Fließzeit vom Strom ${lag} min`);
    }
  }

  const clickToggle = (e: ReactMouseEvent) => {
    const d = downAt.current;
    if (!scen || !d || (e.target as Element).closest("button")) return;
    if (Math.hypot(e.clientX - d.x, e.clientY - d.y) < 5) toggleRunning();
  };

  const probeBox = probe && probeText && (
      <div
        className={`map-probe${probe.fx > 0.6 ? " left" : ""}`}
        style={{ left: `${probe.fx * 100}%`, top: `${probe.fy * 100}%` }}
      >
        {probeText.map((t, k) => (
          <div key={k} className={k ? "muted" : undefined}>
            {t}
          </div>
        ))}
      </div>
    );

  const photoBadge = style === "luftbild" && a.photo && (
    <span className="map-badge">Luftbild {a.photo.credit.match(/\d{4}/)?.[0] ?? ""}</span>
  );

  return (
    <section className="map-card">
      {picker}
      {loadNote}
      <div className="map-head">
        <div>
          <p className="map-when">
            <span className={`map-src map-src-${source}`}>{label}</span>
            {scen ? (
              <>
                {fmtDateYear(lv.at)} Uhr · {Math.round(overCm)} cm · Messung{" "}
                <PlayButton className="map-back" title="Auch per Klick auf die Karte" />
                <button
                  type="button"
                  className="chart-btn map-back"
                  onClick={() => setCursor({ scenario: null, hover: null })}
                >
                  Zurück zur Vorhersage
                </button>
              </>
            ) : (
              <>
                {fmtWeekday(lv.at)} {fmtDateShort(lv.at)} {fmtTime(lv.at)} Uhr ·{" "}
                {forecast ? "Vorhersage" : "Messung"}
              </>
            )}
          </p>
        </div>
        <div className="map-styles" role="group" aria-label="Kartenstil">
          {MAP_STYLES.map((m) => (
            <button
              type="button"
              key={m.key}
              className={`chart-btn${style === m.key ? " on" : ""}`}
              aria-pressed={style === m.key}
              title={
                m.key === "luftbild" && !hasPhoto ? "Luftbild nicht verfügbar" : m.title
              }
              disabled={m.key === "luftbild" && !hasPhoto}
              onClick={() => chooseStyle(m.key)}
            >
              {m.label}
            </button>
          ))}
          <button
            type="button"
            className={`chart-btn${threeD ? " on" : ""}`}
            aria-pressed={threeD}
            title="Gelände, Wasser und Gebäude räumlich"
            onClick={() => {
              setProbe(null);
              setThreeD((x) => !x);
            }}
          >
            3D
          </button>
          {threeD && (
            <button
              type="button"
              className={`chart-btn${exag > 1 ? " on" : ""}`}
              title="Gelände und Wasser überhöhen (Hütten bleiben in echter Höhe)"
              onClick={() => setExag((x) => (x > 1 ? 1 : EXAG))}
            >
              {exag}× Höhe
            </button>
          )}
        </div>
        <dl className="map-stats">
          <div>
            <dt>Over</dt>
            <dd>
              {Math.round(overCm)} cm{" "}
              <span className="muted">({(lv.now / 100).toFixed(2).replace(".", ",")} m NHN)</span>
            </dd>
          </div>
        </dl>
      </div>
      {threeD && (
        <div
          className="map-frame map-frame-3d"
          onPointerDown={(e) => {
            downAt.current = { x: e.clientX, y: e.clientY };
          }}
          onClick={clickToggle}
        >
          <Fallback2D onFail={() => setThreeD(false)}>
          <Suspense fallback={<p className="status">Lade 3D-Ansicht …</p>}>
            <Map3D
              key={grid.verein.key}
              name={grid.verein.short}
              home={grid.verein.home}
              width={a.width}
              height={a.height}
              cell={a.cell_m}
              z={grid.z}
              nodata={a.nodata}
              buildings={a.buildings}
              labels={a.labels}
              photoUrl={
                style === "luftbild" && a.photo
                  ? `${import.meta.env.BASE_URL}${a.photo.file}`
                  : null
              }
              groundMap={groundMap}
              exag={exag}
              controls={controls3D}
              onPick={setProbe}
              cellWater={cellWater}
              levelCm={lv.now}
              color={depthRgb}
              dark={dark}
            />
          </Suspense>
          </Fallback2D>
          <div className="map-zoom">
            <button
              type="button"
              className="chart-btn"
              aria-label="Hineinzoomen"
              onClick={() => controls3D.current?.zoomBy(1.6)}
            >
              +
            </button>
            <button
              type="button"
              className="chart-btn"
              aria-label="Herauszoomen"
              onClick={() => controls3D.current?.zoomBy(1 / 1.6)}
            >
              −
            </button>
            <button
              type="button"
              className="chart-btn"
              aria-label="Startausschnitt"
              title="Startausschnitt"
              onClick={() => controls3D.current?.reset()}
            >
              ⤢
            </button>
          </div>
          {photoBadge}
          {probeBox}
        </div>
      )}
      <div
        ref={frame}
        hidden={threeD}
        className={`map-frame${zoomed ? " zoomed" : ""}`}
        style={{ aspectRatio: `${wm} / ${hm}`, touchAction: zoom.moved && zoomed ? "none" : "pan-y" }}
        {...zoom.handlers}
        onPointerDown={(e) => {
          downAt.current = { x: e.clientX, y: e.clientY };
          zoom.handlers.onPointerDown(e);
        }}
        onClick={clickToggle}
        onMouseMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          const px = e.clientX - r.left;
          const py = e.clientY - r.top;
          const c = (v: number) => Math.min(Math.max(v, 0), 0.9999);
          setProbe({
            fx: c(px / r.width),
            fy: c(py / r.height),
            ax: c((px - v.x) / (r.width * v.k)),
            ay: c((py - v.y) / (r.height * v.k)),
          });
        }}
        onMouseLeave={() => setProbe(null)}
      >
        <div
          className="map-layers"
          style={{ transform: `translate(${v.x}px, ${v.y}px) scale(${v.k})` }}
        >
          {style === "luftbild" && a.photo && (
            <img src={`${import.meta.env.BASE_URL}${a.photo.file}`} alt="" draggable={false} />
          )}
          <canvas ref={canvas} width={a.width} height={a.height} />
        </div>
        {/* Vektor-Ebene bewusst ausserhalb von .map-layers: Gezoomt wird ueber die
            viewBox statt per CSS-scale, sonst rastert der Browser Gebaeude und
            Nummern in Grundaufloesung und vergroessert die Pixel. */}
        <svg className="map-vector" viewBox={viewBox} preserveAspectRatio="none">
            {bldg.map((b, i) => {
              const d = status[i];
              return (
                <polygon
                  key={b.alkis_id}
                  points={b.points}
                  className={d == null ? "bldg dry" : "bldg wet"}
                  style={d == null ? undefined : { fill: css(depthRgb(d + 60)) }}
                >
                  <title>
                    {bldgText(b, d).join("\n")}
                  </title>
                </polygon>
              );
            })}
            {showParz &&
              bldg.map((b) =>
                b.parzelle ? (
                  <text
                    key={`p-${b.alkis_id}`}
                    x={b.cx}
                    y={b.cy}
                    className="map-parzelle"
                    style={{ fontSize: parzFont, strokeWidth: parzFont * 0.3 }}
                  >
                    {b.parzelle}
                  </text>
                ) : null,
              )}
            {a.labels.map(([txt, x, y]) => (
              <text
                key={txt}
                x={x}
                y={hm - y}
                className="map-label"
                style={{ fontSize: 13 / v.k, strokeWidth: 3 / v.k }}
              >
                {txt}
              </text>
            ))}
        </svg>
        <div className="map-zoom" onPointerDown={(e) => e.stopPropagation()}>
          <button
            type="button"
            className="chart-btn"
            aria-label="Hineinzoomen"
            disabled={v.k >= MAX_ZOOM}
            onClick={() => zoom.zoomBy(1.6)}
          >
            +
          </button>
          <button
            type="button"
            className="chart-btn"
            aria-label="Herauszoomen"
            disabled={!zoomed}
            onClick={() => zoom.zoomBy(1 / 1.6)}
          >
            −
          </button>
          {zoom.moved && (
            <button
              type="button"
              className="chart-btn"
              aria-label="Startausschnitt"
              title="Startausschnitt"
              onClick={zoom.reset}
            >
              ⤢
            </button>
          )}
        </div>
        {photoBadge}
        {probeBox}
      </div>
      {grid.verein.approx && (
        <p className="map-note">
          Auswahl der Gebäude ungefähr, nicht vom Verein bestätigt.
          {grid.verein.osm && (
            <>
              {" "}
              Hüttennummern ©{" "}
              <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
                OpenStreetMap-Mitwirkende
              </a>{" "}
              (ODbL).
            </>
          )}
        </p>
      )}
      <div className="map-foot">
        <span className="map-ramp" aria-hidden="true">
          {[0, 50, 100, 150, 200, 250].map((c) => (
            <i key={c} style={{ background: css(depthRgb(c)) }} />
          ))}
        </span>
        <span>Wassertiefe 0 – 2,5 m</span>
        {grid.hasBed && (
          <span>
            <i className="map-swatch" style={{ background: css(SAND) }} /> Elbstrand
            trocken
          </span>
        )}
        <details className="muted foot-details">
          <summary>Details</summary>
          Mit der Maus über das Diagramm fahren; ein Klick fixiert den
          Zeitpunkt (nächster Klick löst ihn), dann zeigt die Maus auf der Karte die
          Wassertiefe.
          <br />
          3D: Hüttenformen aus dem amtlichen Gebäudemodell{" "}
          <a href="https://suche.transparenz.hamburg.de/dataset/3d-gebaeudemodell-lod2-de-hamburg2" target="_blank" rel="noreferrer">
            LoD2-DE
          </a>{" "}. „3× Höhe“ überhöht nur Gelände und Wasser.
          <br />
          Annahme: Wasser
          fließt mit {String(a.flow_m_s ?? 0).replace(".", ",")} m/s vom Strom über schon
          nasse Flächen;
          Stauwasser in Senken versickert mit {Math.round(drainCmH)} cm/h
          (Boden nach der Flut gesättigt; Beobachtung vor Ort).
          {soil && (
            <>
              {" "}
              Trockener Sandboden schluckt beim Auflauf erst Wasser (
              {String(Math.round(soil.kf_m_per_h * 1000) / 10).replace(".", ",")} cm/h,
              Bodenprofil LGV); dünne Wasserfilme am Rand versickern.
            </>
          )}
          <br />
          Geodaten:{" "}
          <a href="https://suche.transparenz.hamburg.de/dataset/digitales-hoehenmodell-hamburg-dgm-16" target="_blank" rel="noreferrer">
            DGM1 2022
          </a>
          ,{" "}
          <a href="https://suche.transparenz.hamburg.de/dataset/3d-gebaeudemodell-lod2-de-hamburg2" target="_blank" rel="noreferrer">
            LoD2-DE 2026
          </a>
          ,{" "}
          <a href="https://suche.transparenz.hamburg.de/dataset/luftbilder-hamburg-dop-zeitreihe-belaubt3" target="_blank" rel="noreferrer">
            DOP 2024
          </a>{" "}
          © Freie und Hansestadt Hamburg, LGV,{" "}
          <a href="https://www.govdata.de/dl-de/by-2-0" target="_blank" rel="noreferrer">
            dl-de/by-2.0
          </a>
          , verändert
          {grid.hasBed && (
            <>
              ; Flussbett{" "}
              <a href="https://www.portal-tideelbe.de/" target="_blank" rel="noreferrer">
                DGM-W 2022
              </a>{" "}
              © WSV,{" "}
              <a href="https://www.govdata.de/dl-de/zero-2-0" target="_blank" rel="noreferrer">
                dl-de/zero-2.0
              </a>
            </>
          )}
          .
        </details>
      </div>
    </section>
  );
}
