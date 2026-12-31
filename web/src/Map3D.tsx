import { useEffect, useRef, type MutableRefObject } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

import { claimPinch, type Home } from "./useZoom";

// 3D-Ansicht der Overhaken-Karte (three.js, eigenes Paket):
// Gelaende (2-m-Raster) mit Luftbild, Wasserflaeche aus derselben Rechnung wie
// die 2D-Karte und die Gebaeude. `exag` ueberhoeht alle drei gleich, sonst stuende
// das Wasser an den Waenden zu hoch.
// Gebaeude: LoD2-Flaechen (`walls`/`roof` im Asset, `inundation.py`). Fehlen sie,
// steht auf dem echten Grundriss ein PLATZHALTER-Satteldach (EAVES_M, PITCH).

// Lange Brennweite aus grosser Entfernung: parallele Kanten bleiben fast parallel.
// Weitwinkel laesst nahe Huetten gross und schief wirken.
const FOV = 12;
// Start wie die 2D-Karte (`home`): Norden oben, Elbe links; nur gekippt.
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

/** Punkt unter dem Zeiger, in Anteilen von Rahmen (fx/fy) und Karte (ax/ay). */
export interface Pick3D {
  fx: number;
  fy: number;
  ax: number;
  ay: number;
  alkisId?: string;
}
export interface Controls3D {
  zoomBy: (f: number) => void;
  reset: () => void;
}

interface Props {
  /** Verein und dessen Startausschnitt; Wechsel nur mit neuem `key`. */
  name: string;
  home: Home;
  width: number;
  height: number;
  cell: number;
  z: Int16Array;
  nodata: number;
  buildings: Building3D[];
  /** Beschriftungen [Text, Ost, Nord] wie in der 2D-Karte. */
  labels: [string, number, number][];
  photoUrl: string | null;
  /** Bodenfarben (1 Pixel je Zelle); beim Luftbild nur der Elbstrand darueber. */
  groundMap: HTMLCanvasElement | null;
  /** Ueberhoehung von Gelaende, Wasser und Gebaeuden. */
  exag: number;
  controls: MutableRefObject<Controls3D | null>;
  /** Zeiger bzw. Tippen; null = nichts getroffen oder Ansicht bewegt. */
  onPick: (p: Pick3D | null) => void;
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
  const api = useRef<{ water: THREE.BufferGeometry; draw: () => void; stretch: (k: number) => void } | null>(null);
  const start = p.home;
  const { width: w, height: h, cell, z, nodata, buildings, labels, photoUrl, groundMap, exag, dark, controls, onPick } = p;
  // Kamera ueberlebt den Neuaufbau der Szene (Stil- oder Farbwechsel).
  const view = useRef<{ pos: THREE.Vector3; target: THREE.Vector3 } | null>(null);
  const stretched = useRef(1);

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    const W = w * cell;
    const H = h * cell;
    const to = ([x, y, up]: P3): P3 => [x - W / 2, up, H / 2 - y];

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.autoUpdate = false; // nur nach Aufbau und Ueberhoehung (`stretch`)
    el.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(dark ? 0x1b242c : 0xcfe0ea);
    scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8470, dark ? 1.3 : 2.1));
    const sun = new THREE.DirectionalLight(0xfff1dc, dark ? 1.2 : 2.2);
    const far = H / 420; // Schattenbereich waechst mit dem Ausschnitt
    sun.position.set(-160 * far, 190 * far, 120 * far);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    Object.assign(sun.shadow.camera, {
      left: -260 * far, right: 260 * far, top: 260 * far, bottom: -260 * far, far: 600 * far,
    });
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
    const waterMesh = new THREE.Mesh(
      water,
      new THREE.MeshPhongMaterial({
        vertexColors: true, transparent: true, shininess: 60, specular: 0x334455,
        depthWrite: false,
      }),
    );
    scene.add(waterMesh);

    const wall = new THREE.MeshLambertMaterial({ color: WALL, side: THREE.DoubleSide });
    const roof = new THREE.MeshLambertMaterial({ color: ROOF, side: THREE.DoubleSide });
    const parz: THREE.Sprite[] = [];
    const solid: THREE.Object3D[] = [waterMesh, ground]; // Ziele fuer den Zeiger
    const tall: THREE.Object3D[] = [ground, waterMesh]; // werden ueberhoeht
    // Schilder: [Objekt, Hoehe bei 1x, mitwachsender Teil davon (m NHN)]
    const standing: [THREE.Object3D, number, number][] = [];
    for (const b of buildings) {
      const f = hasLod2(b) ? { walls: b.walls!, roof: b.roof! } : gable(b);
      for (const m of [mesh(f.walls, to, wall), mesh(f.roof, to, roof)]) {
        m.userData.alkisId = b.alkis_id;
        scene.add(m);
        solid.push(m);
        tall.push(m);
      }
      if (!b.parzelle) continue;
      const pts = f.roof.flat();
      const mean = (k: 0 | 1) => pts.reduce((s, q) => s + q[k], 0) / pts.length;
      const s = label(b.parzelle);
      const ridge = Math.max(...pts.map((q) => q[2]));
      s.position.set(...to([mean(0), mean(1), ridge + 0.8]));
      standing.push([s, s.position.y, ridge]);
      parz.push(s);
      scene.add(s);
    }

    const names = labels.map(([text, x, y]) => {
      const s = label(text);
      s.position.set(...to([x, y, 9]));
      standing.push([s, 9, 5]);
      scene.add(s);
      return s;
    });

    const c = to([W * start.cx, H * (1 - start.cy), 3]);
    const viewM = H * Math.sin(TILT) * 0.94; // knapp angeschnitten, kein leerer Rand
    const camera = new THREE.PerspectiveCamera(FOV, 1, 20, 6000);
    const dist = viewM / 2 / Math.tan((FOV * Math.PI) / 360);
    const ctl = new OrbitControls(camera, renderer.domElement);
    const home = () => {
      const up = c[1] * stretched.current;
      ctl.target.set(c[0], up, c[2]);
      const d = dist / start.k;
      camera.position.set(c[0], up + d * Math.sin(TILT), c[2] + d * Math.cos(TILT));
    };
    if (view.current) {
      ctl.target.copy(view.current.target);
      camera.position.copy(view.current.pos);
    } else home();
    ctl.maxPolarAngle = Math.PI * 0.48;
    ctl.minDistance = dist / 12;
    ctl.maxDistance = dist * 1.5;

    // Mausrad: im Startausschnitt nach aussen bzw. am Anschlag scrollt die Seite
    // (OrbitControls faengt sonst jedes Rad-Ereignis ab).
    const onWheel = (e: WheelEvent) => {
      const d = ctl.getDistance();
      const stuck =
        e.deltaY > 0 ? d >= (dist / start.k) * 0.999 : !e.deltaY || d <= ctl.minDistance * 1.001;
      if (stuck) e.stopPropagation();
    };
    el.addEventListener("wheel", onWheel, { capture: true, passive: true });
    const releasePinch = claimPinch(el);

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
    ctl.addEventListener("change", () => {
      onPick(null);
      draw();
    });

    const ray = new THREE.Raycaster();
    const pick = (e: MouseEvent) => {
      const r = el.getBoundingClientRect();
      const fx = (e.clientX - r.left) / r.width;
      const fy = (e.clientY - r.top) / r.height;
      ray.setFromCamera(new THREE.Vector2(2 * fx - 1, 1 - 2 * fy), camera);
      const hit = ray.intersectObjects(solid, false)[0];
      if (!hit) return onPick(null);
      onPick({
        fx,
        fy,
        ax: (hit.point.x + W / 2) / W,
        ay: (hit.point.z + H / 2) / H,
        alkisId: hit.object.userData.alkisId,
      });
    };
    // Hoechstens ein Strahl pro Bild (gut 200.000 Dreiecke).
    let pickRaf = 0;
    const move = (e: PointerEvent) => {
      cancelAnimationFrame(pickRaf);
      if (!e.buttons) pickRaf = requestAnimationFrame(() => pick(e));
    };
    const leave = () => {
      cancelAnimationFrame(pickRaf);
      onPick(null);
    };
    const dom = renderer.domElement;
    let down = { x: 0, y: 0 };
    dom.addEventListener("pointerdown", (e) => (down = { x: e.clientX, y: e.clientY }));
    dom.addEventListener("pointermove", move);
    dom.addEventListener("pointerleave", leave);
    // Tippen auf dem Handy (dort gibt es kein Hovern); nicht nach dem Ziehen.
    dom.addEventListener("click", (e) => {
      if (Math.hypot(e.clientX - down.x, e.clientY - down.y) < 5) pick(e);
    });
    let alive = true;
    if (!photoUrl && groundMap) {
      landMat.map = new THREE.CanvasTexture(groundMap);
      landMat.map.colorSpace = THREE.SRGBColorSpace;
      landMat.color.set(0xffffff);
    }
    if (photoUrl)
      new THREE.ImageLoader().load(photoUrl, (img) => {
        if (!alive) return;
        const cv = document.createElement("canvas");
        cv.width = img.width;
        cv.height = img.height;
        const x = cv.getContext("2d")!;
        x.drawImage(img, 0, 0);
        if (groundMap) x.drawImage(groundMap, 0, 0, cv.width, cv.height);
        const t = new THREE.CanvasTexture(cv);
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
    const stretch = (k: number) => {
      for (const o of tall) o.scale.y = k;
      renderer.shadowMap.needsUpdate = true;
      for (const [o, y0, part] of standing) o.position.y = y0 + part * (k - 1);
      const dy = c[1] * (k - stretched.current); // Blickpunkt bleibt auf Bodenhoehe
      stretched.current = k;
      ctl.target.y += dy;
      camera.position.y += dy;
      ctl.update();
      draw();
    };
    ctl.update();
    // Senkrechtes Wischen scrollt die Seite; die Ansicht ist Standard und
    // fuellt auf dem Handy die Breite.
    dom.style.touchAction = "pan-y";
    api.current = { water, draw, stretch };
    controls.current = {
      zoomBy: (f) => {
        const d = Math.min(Math.max(ctl.getDistance() / f, ctl.minDistance), ctl.maxDistance);
        camera.position.sub(ctl.target).setLength(d).add(ctl.target);
        ctl.update();
      },
      reset: () => {
        home();
        ctl.update();
      },
    };

    return () => {
      alive = false;
      api.current = null;
      controls.current = null;
      view.current = { pos: camera.position.clone(), target: ctl.target.clone() };
      cancelAnimationFrame(raf);
      cancelAnimationFrame(pickRaf);
      ro.disconnect();
      ctl.dispose();
      el.removeEventListener("wheel", onWheel, { capture: true });
      releasePinch();
      sun.dispose();
      scene.traverse((o) => {
        const m = o as THREE.Mesh;
        m.geometry?.dispose();
        for (const x of [m.material ?? []].flat()) {
          (x as THREE.MeshLambertMaterial).map?.dispose();
          x.dispose();
        }
      });
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
    };
  }, [w, h, cell, z, nodata, buildings, labels, photoUrl, groundMap, dark, controls, onPick, start]);

  useEffect(() => {
    api.current?.stretch(exag);
  }, [exag, w, h, cell, z, nodata, buildings, labels, photoUrl, groundMap, dark]);

  // Wasserflaeche zum Zeitpunkt; trockene Zellen knapp unter dem Gelaende, so
  // schneidet das Gelaende die Uferlinie.
  const { cellWater, levelCm, color } = p;
  useEffect(() => {
    const fill = () => {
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
    };
    // Hoechstens einmal pro Bild (Hover im Diagramm feuert oefter).
    const id = requestAnimationFrame(fill);
    return () => cancelAnimationFrame(id);
  }, [cellWater, levelCm, color, w, h, z, nodata, buildings, labels, photoUrl, groundMap, dark]);

  return (
    <div
      ref={host}
      className="map-3d"
      role="img"
      aria-label={`3D-Karte ${p.name}: Gelände, Wasser und Hütten`}
    />
  );
}
