import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

// 3D-Ansicht der Overhaken-Karte (three.js, erst beim Einschalten geladen):
// Gelaende (2-m-Raster) mit Luftbild, Wasserflaeche aus derselben Rechnung wie
// die 2D-Karte und die Gebaeude. Hoehen sind nicht ueberhoeht.
// Gebaeude: LoD2-Flaechen (`walls`/`roof` im Asset, `inundation.py`). Fehlen sie,
// steht auf dem echten Grundriss ein PLATZHALTER-Satteldach (EAVES_M, PITCH).

// Lange Brennweite aus grosser Entfernung: parallele Kanten bleiben fast parallel.
// Weitwinkel laesst nahe Huetten gross und schief wirken.
const FOV = 12;
// Start wie die 2D-Karte: ganzer Ausschnitt, Norden oben, Elbe links; nur gekippt.
const TILT = (52 * Math.PI) / 180; // Blickwinkel ueber dem Horizont (90 Grad = 2D)
const PARZ_PX_PER_M = 3; // Parzellen-Nummern erst ab hier, sonst verdecken sie die Haeuser
const FADE_CM = 20; // bis zu dieser Tiefe blendet das Wasser ein
const EAVES_M = 2.3;
const PITCH = Math.tan((35 * Math.PI) / 180);
const WALL = 0xb98d62;
const ROOF = 0x5b4a45;

type P3 = [number, number, number]; // Ost, Nord (m ab Kartenecke), Hoehe m NHN
export interface Building3D {
  alkis_id: string;
  parzelle?: string;
  base_m: number;
  ring: [number, number][];
  walls?: P3[][];
  roof?: P3[][];
}
/** Wasser auf einer Zelle: Spiegel (cm NHN) und Tiefe (cm); null = trocken. */
export type CellWater = (i: number) => { surface: number; depth: number } | null;

interface Props {
  width: number;
  height: number;
  cell: number;
  z: Int16Array;
  nodata: number;
  buildings: Building3D[];
  /** Beschriftungen [Text, Ost, Nord] wie in der 2D-Karte. */
  labels: [string, number, number][];
  photoUrl: string | null;
  cellWater: CellWater;
  /** Wasserstand der Elbe (cm NHN), fuer trockene Zellen als Obergrenze. */
  levelCm: number;
  color: (depthCm: number) => [number, number, number];
  dark: boolean;
}

/** Hat das Asset fuer dieses Gebaeude echte LoD2-Flaechen? */
export const hasLod2 = (b: Building3D) => !!(b.roof?.length && b.walls?.length);

// Haelfte eines Polygons mit s*d(p) >= 0 (Schnitt an der Firstlinie).
function half(ring: [number, number][], d: (p: [number, number]) => number, s: number) {
  const out: [number, number][] = [];
  ring.forEach((p, i) => {
    const q = ring[(i + 1) % ring.length];
    const a = s * d(p);
    const b = s * d(q);
    if (a >= 0) out.push(p);
    if (a * b < 0) {
      const f = a / (a - b);
      out.push([p[0] + f * (q[0] - p[0]), p[1] + f * (q[1] - p[1])]);
    }
  });
  return out;
}

/** Platzhalter: Satteldach auf dem Grundriss, First laengs der langen Seite. */
export function gable(b: Building3D): { walls: P3[][]; roof: P3[][] } {
  const ring = b.ring.slice(0, -1);
  let ux = 1;
  let uy = 0;
  let best = 0;
  ring.forEach((p, i) => {
    const q = ring[(i + 1) % ring.length];
    const l = Math.hypot(q[0] - p[0], q[1] - p[1]);
    if (l > best) [best, ux, uy] = [l, (q[0] - p[0]) / l, (q[1] - p[1]) / l];
  });
  const range = (x: number, y: number) => {
    const v = ring.map((p) => p[0] * x + p[1] * y);
    return [Math.min(...v), Math.max(...v)];
  };
  let [lo, hi] = range(-uy, ux);
  const along = range(ux, uy);
  if (hi - lo > along[1] - along[0]) {
    [ux, uy] = [-uy, ux];
    [lo, hi] = range(-uy, ux);
  }
  const mid = (lo + hi) / 2;
  const d = (p: [number, number]) => -uy * p[0] + ux * p[1] - mid;
  const top = (p: [number, number]) =>
    b.base_m + EAVES_M + ((hi - lo) / 2 - Math.abs(d(p))) * PITCH;
  const walls: P3[][] = [];
  const roof: P3[][] = [];
  for (const s of [1, -1]) {
    const h = half(ring, d, s);
    if (h.length < 3) continue;
    roof.push(h.map((p) => [p[0], p[1], top(p)]));
    h.forEach((p, i) => {
      const q = h[(i + 1) % h.length];
      if (Math.abs(d(p)) < 1e-6 && Math.abs(d(q)) < 1e-6) return; // Firstlinie
      walls.push([
        [p[0], p[1], b.base_m],
        [q[0], q[1], b.base_m],
        [q[0], q[1], top(q)],
        [p[0], p[1], top(p)],
      ]);
    });
  }
  return { walls, roof };
}

// Ebene Polygone -> Dreiecke; Projektion entlang der groessten Normalenachse.
function mesh(faces: P3[][], to: (p: P3) => P3, mat: THREE.Material): THREE.Mesh {
  const pos: number[] = [];
  for (const f of faces) {
    const n = [0, 0, 0];
    f.forEach((p, i) => {
      const q = f[(i + 1) % f.length];
      for (let k = 0; k < 3; k++) {
        const [a, b] = [(k + 1) % 3, (k + 2) % 3];
        // relativ zum ersten Punkt, sonst Ausloeschung bei grossen Koordinaten
        n[k] += (p[a] - f[0][a]) * (q[b] - f[0][b]) - (p[b] - f[0][b]) * (q[a] - f[0][a]);
      }
    });
    const k = n.map(Math.abs).indexOf(Math.max(...n.map(Math.abs)));
    const flat = f.map((p) => new THREE.Vector2(p[(k + 1) % 3], p[(k + 2) % 3]));
    for (const tri of THREE.ShapeUtils.triangulateShape(flat, []))
      for (const j of tri) pos.push(...to(f[j]));
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.computeVertexNormals();
  const m = new THREE.Mesh(g, mat);
  m.castShadow = m.receiveShadow = true;
  return m;
}

function label(text: string): THREE.Sprite {
  const c = document.createElement("canvas");
  c.height = 64;
  const font = "600 44px system-ui, sans-serif";
  let x = c.getContext("2d")!;
  x.font = font;
  c.width = Math.ceil(x.measureText(text).width) + 28;
  x = c.getContext("2d")!;
  x.font = font;
  x.fillStyle = "rgba(20,24,28,.72)";
  x.roundRect(0, 0, c.width, 64, 16);
  x.fill();
  x.fillStyle = "#fff";
  x.textBaseline = "middle";
  x.fillText(text, 14, 34);
  const map = new THREE.CanvasTexture(c);
  map.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map, depthTest: false }));
  s.userData.ratio = c.width / 64;
  s.center.set(0.5, 0);
  s.renderOrder = 10; // nach der transparenten Wasserflaeche
  return s;
}

/** Schild auf Hoehe `m` (Meter) bringen: bleibt beim Zoomen gleich gross. */
const size = (s: THREE.Sprite, m: number) => s.scale.set(s.userData.ratio * m, m, 1);

export default function Map3D(p: Props) {
  const host = useRef<HTMLDivElement>(null);
  const api = useRef<{ water: THREE.BufferGeometry; draw: () => void } | null>(null);
  const { width: w, height: h, cell, z, nodata, buildings, labels, photoUrl, dark } = p;

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    const W = w * cell;
    const H = h * cell;
    const to = ([x, y, up]: P3): P3 => [x - W / 2, up, H / 2 - y];

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = true;
    el.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(dark ? 0x1b242c : 0xcfe0ea);
    scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8470, dark ? 1.3 : 2.1));
    const sun = new THREE.DirectionalLight(0xfff1dc, dark ? 1.2 : 2.2);
    sun.position.set(-160, 190, 120);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    Object.assign(sun.shadow.camera, { left: -260, right: 260, top: 260, bottom: -260, far: 600 });
    sun.shadow.bias = -0.0006;
    scene.add(sun);

    const grid = () => {
      const g = new THREE.PlaneGeometry(W - cell, H - cell, w - 1, h - 1);
      g.rotateX(-Math.PI / 2); // Zeile 0 = Norden = -z
      // Stuetzpunkte sind Zellmitten: Luftbild (ganze Kartenflaeche) passend legen,
      // sonst ist es bis zu 1 m gegen die Grundrisse verschoben.
      const uv = g.getAttribute("uv") as THREE.BufferAttribute;
      for (let i = 0; i < w * h; i++)
        uv.setXY(i, ((i % w) + 0.5) / w, 1 - (Math.floor(i / w) + 0.5) / h);
      return g;
    };
    const land = grid();
    const y = land.getAttribute("position") as THREE.BufferAttribute;
    for (let i = 0; i < w * h; i++) y.setY(i, z[i] === nodata ? 1 : z[i] / 100);
    land.computeVertexNormals();
    const landMat = new THREE.MeshLambertMaterial({ color: photoUrl ? 0xffffff : 0xa9bf86 });
    const ground = new THREE.Mesh(land, landMat);
    ground.receiveShadow = true;
    scene.add(ground);

    const water = grid();
    water.setAttribute("color", new THREE.BufferAttribute(new Float32Array(w * h * 4), 4));
    scene.add(
      new THREE.Mesh(
        water,
        new THREE.MeshPhongMaterial({
          vertexColors: true, transparent: true, shininess: 60, specular: 0x334455,
          depthWrite: false,
        }),
      ),
    );

    const wall = new THREE.MeshLambertMaterial({ color: WALL, side: THREE.DoubleSide });
    const roof = new THREE.MeshLambertMaterial({ color: ROOF, side: THREE.DoubleSide });
    const parz: THREE.Sprite[] = [];
    for (const b of buildings) {
      const f = hasLod2(b) ? { walls: b.walls!, roof: b.roof! } : gable(b);
      scene.add(mesh(f.walls, to, wall), mesh(f.roof, to, roof));
      if (!b.parzelle) continue;
      const pts = f.roof.flat();
      const mean = (k: 0 | 1) => pts.reduce((s, q) => s + q[k], 0) / pts.length;
      const s = label(b.parzelle);
      s.position.set(...to([mean(0), mean(1), Math.max(...pts.map((q) => q[2])) + 0.8]));
      parz.push(s);
      scene.add(s);
    }

    const names = labels.map(([text, x, y]) => {
      const s = label(text);
      s.position.set(...to([x, y, 9]));
      scene.add(s);
      return s;
    });

    const c = to([W / 2, H / 2, 3]);
    const viewM = H * Math.sin(TILT) * 0.94; // knapp angeschnitten, kein leerer Rand
    const camera = new THREE.PerspectiveCamera(FOV, 1, 20, 6000);
    const dist = viewM / 2 / Math.tan((FOV * Math.PI) / 360);
    camera.position.set(c[0], c[1] + dist * Math.sin(TILT), c[2] + dist * Math.cos(TILT));
    const ctl = new OrbitControls(camera, renderer.domElement);
    ctl.target.set(...c);
    ctl.maxPolarAngle = Math.PI * 0.48;
    ctl.minDistance = dist / 12;
    ctl.maxDistance = dist * 1.5;

    let raf = 0;
    const draw = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const seen = 2 * ctl.getDistance() * Math.tan((FOV * Math.PI) / 360);
        const pxPerM = (el.clientHeight * camera.zoom) / seen;
        for (const s of parz) {
          s.visible = pxPerM >= PARZ_PX_PER_M;
          size(s, 14 / pxPerM);
        }
        for (const s of names) size(s, 17 / pxPerM);
        renderer.render(scene, camera);
      });
    };
    ctl.addEventListener("change", draw);
    let alive = true;
    if (photoUrl)
      new THREE.TextureLoader().load(photoUrl, (t) => {
        if (!alive) return t.dispose();
        t.colorSpace = THREE.SRGBColorSpace;
        t.anisotropy = renderer.capabilities.getMaxAnisotropy();
        landMat.map = t;
        landMat.needsUpdate = true;
        draw();
      });
    const ro = new ResizeObserver(() => {
      const { clientWidth: cw, clientHeight: ch } = el;
      if (!cw || !ch) return;
      renderer.setSize(cw, ch);
      camera.aspect = cw / ch;
      camera.updateProjectionMatrix();
      draw();
    });
    ro.observe(el);
    ctl.update();
    api.current = { water, draw };

    return () => {
      alive = false;
      api.current = null;
      cancelAnimationFrame(raf);
      ro.disconnect();
      ctl.dispose();
      scene.traverse((o) => {
        const m = o as THREE.Mesh;
        m.geometry?.dispose();
        for (const x of [m.material ?? []].flat()) {
          (x as THREE.MeshLambertMaterial).map?.dispose();
          x.dispose();
        }
      });
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [w, h, cell, z, nodata, buildings, labels, photoUrl, dark]);

  // Wasserflaeche zum Zeitpunkt; trockene Zellen knapp unter dem Gelaende, so
  // schneidet das Gelaende die Uferlinie.
  const { cellWater, levelCm, color } = p;
  useEffect(() => {
    const a = api.current;
    if (!a) return;
    const pos = a.water.getAttribute("position") as THREE.BufferAttribute;
    const col = a.water.getAttribute("color") as THREE.BufferAttribute;
    const rgb = new THREE.Color();
    const cells = Array.from({ length: w * h }, (_, i) => cellWater(i));
    // Trockene Zelle am Ufer: Spiegel des nassen Nachbarn weiterfuehren (hoechstens
    // bis zum Gelaende) und flaches Wasser ausblenden. So laeuft das Ufer weich
    // aus statt in Zacken im 2-m-Raster.
    const shore = (i: number): number | null => {
      if (z[i] === nodata) return null;
      let s: number | null = null;
      for (let dy = -1; dy <= 1; dy++)
        for (let dx = -1; dx <= 1; dx++) {
          const x = (i % w) + dx;
          const y = Math.floor(i / w) + dy;
          if (x < 0 || y < 0 || x >= w || y >= h) continue;
          const n = cells[y * w + x];
          if (n && (s == null || n.surface > s)) s = Math.min(n.surface, z[i]);
        }
      return s;
    };
    for (let i = 0; i < w * h; i++) {
      const c = cells[i];
      const edge = c ? null : shore(i);
      const ground = z[i] === nodata ? levelCm : z[i];
      pos.setY(i, (c ? c.surface : (edge ?? Math.min(ground - 5, levelCm))) / 100);
      const [r, g, b] = color(c?.depth ?? 0);
      rgb.setRGB(r / 255, g / 255, b / 255, THREE.SRGBColorSpace);
      col.setXYZW(i, rgb.r, rgb.g, rgb.b, c ? 0.74 * Math.min(1, c.depth / FADE_CM) : 0);
    }
    pos.needsUpdate = col.needsUpdate = true;
    a.water.computeVertexNormals();
    a.draw();
  }, [cellWater, levelCm, color, w, h, z, nodata, buildings, labels, photoUrl, dark]);

  return <div ref={host} className="map-3d" />;
}
