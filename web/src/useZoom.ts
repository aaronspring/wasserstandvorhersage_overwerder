import { useCallback, useEffect, useRef, useState, type RefObject } from "react";

// Zoom/Verschieben fuer die Overhaken-Karte ohne Bibliothek: Die Ebenen
// (Luftbild, Canvas, SVG) liegen in einem Container mit
// `translate(x, y) scale(k)` (Ursprung oben links, Pixel des Rahmens).
// - Mausrad bzw. Trackpad-Pinch (sendet ctrlKey) zoomt um den Zeiger; im
//   Startausschnitt oder ganz herausgezoomt scrollt weiteres Herausdrehen die Seite (keine Scroll-Falle).
// - Zwei Finger: Pinch-Zoom (Browser-Seitenzoom auf der Karte unterdrueckt);
//   Ziehen verschiebt; ein Finger erst nach dem ersten Zoomen, vorher scrollt er
//   die Seite.
export interface View {
  k: number;
  x: number;
  y: number;
}

export const MAX_ZOOM = 6;
/** Startausschnitt (2D und 3D), je Verein in `vereine.ts`; Mitte in Anteilen der Karte. */
export interface Home {
  k: number;
  cx: number;
  cy: number;
}

function clamp(v: View, w: number, h: number): View {
  const k = Math.min(Math.max(v.k, 1), MAX_ZOOM);
  // Inhalt deckt den Rahmen immer ganz ab (kein leerer Rand).
  const x = Math.min(0, Math.max(w - w * k, v.x));
  const y = Math.min(0, Math.max(h - h * k, v.y));
  return { k, x, y };
}

const homeOf = (o: Home, w: number, h: number): View =>
  clamp({ k: o.k, x: w / 2 - o.cx * w * o.k, y: h / 2 - o.cy * h * o.k }, w, h);

/** Zoom um den Punkt (cx, cy) in Rahmen-Pixeln um den Faktor f. */
export function zoomAt(v: View, f: number, cx: number, cy: number, w: number, h: number): View {
  const k = Math.min(Math.max(v.k * f, 1), MAX_ZOOM);
  const r = k / v.k;
  return clamp({ k, x: cx - (cx - v.x) * r, y: cy - (cy - v.y) * r }, w, h);
}

/** Zwei Finger auf `el` gehoeren der Karte, nicht dem Seitenzoom; Pointer-Events
 *  (fuer den Pinch selbst) kommen trotzdem an. Liefert die Aufraeum-Funktion. */
export function claimPinch(el: HTMLElement): () => void {
  const onTouch = (e: TouchEvent) => {
    if (e.touches.length >= 2) e.preventDefault();
  };
  // Safari: eigene Gesture-Events fuer den Seitenzoom.
  const onGesture = (e: Event) => e.preventDefault();
  el.addEventListener("touchstart", onTouch, { passive: false });
  el.addEventListener("touchmove", onTouch, { passive: false });
  el.addEventListener("gesturestart", onGesture);
  el.addEventListener("gesturechange", onGesture);
  return () => {
    el.removeEventListener("touchstart", onTouch);
    el.removeEventListener("touchmove", onTouch);
    el.removeEventListener("gesturestart", onGesture);
    el.removeEventListener("gesturechange", onGesture);
  };
}

/** `ready`: Rahmen ist gerendert (die Karte erscheint erst nach dem Laden). */
export function useZoom(frame: RefObject<HTMLDivElement | null>, ready: boolean, home: Home) {
  const homeRef = useRef(home);
  homeRef.current = home;
  const homeView = useCallback((w: number, h: number) => homeOf(homeRef.current, w, h), []);
  // null = Startausschnitt (folgt der Rahmengroesse, Seite bleibt scrollbar).
  const [moved, setView] = useState<View | null>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const view = moved ?? homeView(size.w, size.h);
  // Aktive Zeiger (Maus/Finger) fuer Ziehen und Pinch.
  const pts = useRef(new Map<number, { x: number; y: number }>());

  useEffect(() => {
    const el = frame.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) return; // ausgeblendet (3D): Ausschnitt behalten
      setSize({ w: r.width, h: r.height });
      setView((v) => v && clamp(v, r.width, r.height));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [frame, ready]);

  // Aktueller Zoom fuer die nativen Listener (ohne sie neu zu registrieren).
  const viewRef = useRef(view);
  viewRef.current = view;
  const movedRef = useRef(false);
  movedRef.current = moved != null;

  // Wheel/Touch muessen nicht-passiv sein, sonst laesst sich Seiten-Scrollen
  // bzw. -Zoomen nicht unterdruecken (React registriert sie passiv).
  useEffect(() => {
    const el = frame.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      if (!e.deltaY) return; // seitliches Wischen auf dem Trackpad
      // Zeilen/Seiten-Modus (Firefox) grob in Pixel umrechnen.
      const dy = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 400 : 1);
      // Trackpad-Pinch (ctrlKey) liefert kleine Deltas -> staerker gewichten.
      const f = Math.exp(-dy * (e.ctrlKey ? 0.01 : 0.002));
      const k = viewRef.current.k;
      // An der Grenze und im Startausschnitt nach aussen nichts abfangen: Seite scrollt bzw. Browser zoomt.
      if ((f < 1 && (k <= 1 || !movedRef.current)) || (f > 1 && k >= MAX_ZOOM)) return;
      e.preventDefault();
      const r = el.getBoundingClientRect();
      setView((v) =>
        zoomAt(v ?? homeView(r.width, r.height), f, e.clientX - r.left, e.clientY - r.top, r.width, r.height),
      );
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    const release = claimPinch(el);
    return () => {
      el.removeEventListener("wheel", onWheel);
      release();
    };
  }, [frame, ready]);

  const local = (e: React.PointerEvent) => {
    const r = e.currentTarget.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top, w: r.width, h: r.height };
  };

  const onPointerDown = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    const p = local(e);
    pts.current.set(e.pointerId, { x: p.x, y: p.y });
    // Zeiger festhalten, damit Ziehen ueber den Rand hinaus weiterlaeuft.
    e.currentTarget.setPointerCapture?.(e.pointerId);
  }, []);

  const onPointerMove = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
    const prev = pts.current.get(e.pointerId);
    if (!prev) return;
    const p = local(e);
    const all = pts.current;
    if (all.size >= 2) {
      // Pinch: Abstand und Mittelpunkt der ersten beiden Zeiger.
      const ids = [...all.keys()].slice(0, 2);
      const before = ids.map((id) => all.get(id)!);
      all.set(e.pointerId, { x: p.x, y: p.y });
      const after = ids.map((id) => all.get(id)!);
      const dist = (q: { x: number; y: number }[]) => Math.hypot(q[0].x - q[1].x, q[0].y - q[1].y);
      const mid = (q: { x: number; y: number }[]) => ({
        x: (q[0].x + q[1].x) / 2,
        y: (q[0].y + q[1].y) / 2,
      });
      const d0 = dist(before);
      const f = d0 > 0 ? dist(after) / d0 : 1;
      const m0 = mid(before);
      const m1 = mid(after);
      setView((v) => {
        const z = zoomAt(v ?? homeView(p.w, p.h), f, m0.x, m0.y, p.w, p.h);
        return clamp({ ...z, x: z.x + m1.x - m0.x, y: z.y + m1.y - m0.y }, p.w, p.h);
      });
      return;
    }
    all.set(e.pointerId, { x: p.x, y: p.y });
    const dx = p.x - prev.x;
    const dy = p.y - prev.y;
    const touch = e.pointerType === "touch";
    if (Math.abs(dx) + Math.abs(dy) > 0) {
      setView((u) => {
        if (!u && touch) return u; // ein Finger scrollt im Startausschnitt die Seite
        const v = u ?? homeView(p.w, p.h);
        if (v.k <= 1) return u;
        return clamp({ ...v, x: v.x + dx, y: v.y + dy }, p.w, p.h);
      });
    }
  }, []);

  const onPointerEnd = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
    pts.current.delete(e.pointerId);
  }, []);

  const zoomBy = useCallback(
    (f: number) => setView((v) => zoomAt(v ?? homeView(size.w, size.h), f, size.w / 2, size.h / 2, size.w, size.h)),
    [size.w, size.h],
  );
  const reset = useCallback(() => setView(null), []);

  return {
    view,
    moved: moved != null,
    size,
    zoomBy,
    reset,
    handlers: {
      onPointerDown,
      onPointerMove,
      onPointerUp: onPointerEnd,
      onPointerCancel: onPointerEnd,
    },
  };
}
