import { useEffect, useRef, useSyncExternalStore } from "react";

// Kleiner Store fuer den Zeitpunkt unter dem Mauszeiger im Chart (hover) und
// die per Tippen fixierte Ablese-Linie (pinned). Die Overhaken-Karte liest ihn,
// ohne dass App/Chart bei jeder Mausbewegung neu rendern.
// Klick auf eine Top-Sturmflut- bzw. Schwellen-Linie (Gelaende, Sturmflut-
// Stufen) im Chart: die Karte animiert dann das Ereignis bzw. ein typisches
// echtes Ereignis der Schwelle, bis dieselbe Linie erneut geklickt wird.
// Spiegelt sich im URL-Hash (#flut=2013-xaver, #flut=sturmflut), damit die Doku
// direkt auf eine Animation verlinken kann. Ereignisse heissen nach ihrem
// Namen (slug von "2013-Xaver"); alte Rang-Links (#flut=1) gehen weiter.
export type Scenario = { kind: "event"; id: string } | { kind: "level"; stufe: string };

/** "Wasser auf Gelände" -> "wasser-auf-gelaende" (Hash und Vergleich). */
export const slug = (stufe: string) =>
  stufe
    .toLowerCase()
    .replace(/ä/g, "ae")
    .replace(/ö/g, "oe")
    .replace(/ü/g, "ue")
    .replace(/\s+/g, "-");

function fromHash(): Scenario | null {
  const m = /flut=([\w-]+)/.exec(window.location.hash);
  if (!m) return null;
  return /^\d/.test(m[1]) ? { kind: "event", id: m[1] } : { kind: "level", stufe: m[1] };
}

function toHash(s: Scenario | null): void {
  const h = s ? `#flut=${s.kind === "event" ? s.id : slug(s.stufe)}` : "";
  history.replaceState(null, "", h || window.location.pathname + window.location.search);
}

export interface Cursor {
  hover: number | null;
  pinned: number | null;
  scenario: Scenario | null;
  /** Replay laeuft (false: angehalten); startet je Szenario immer abspielend. */
  playing: boolean;
  /** Zeitpunkt der Flut-Animation der Karte (ms), sonst null. */
  anim: number | null;
}

let state: Cursor = {
  hover: null,
  pinned: null,
  scenario: fromHash(),
  playing: true,
  anim: null,
};
const listeners = new Set<() => void>();

export function setCursor(patch: Partial<Cursor>): void {
  const next = { ...state, ...patch };
  // Die Ablese-Linie gehoert zum alten Zeitraum: beim Szenario-Wechsel im selben
  // Schritt loesen, sonst zeigt die Karte kurz die alte Zeit auf der neuen Kurve.
  if (!sameScenario(next.scenario, state.scenario)) {
    next.pinned = null;
    next.playing = true;
  }
  if (
    next.hover === state.hover &&
    next.pinned === state.pinned &&
    next.scenario === state.scenario &&
    next.playing === state.playing &&
    next.anim === state.anim
  )
    return;
  if (next.scenario !== state.scenario) toHash(next.scenario);
  state = next;
  listeners.forEach((l) => l());
}

function subscribe(l: () => void): () => void {
  listeners.add(l);
  return () => listeners.delete(l);
}

export function useCursor(): Cursor {
  return useSyncExternalStore(subscribe, () => state);
}

export function sameScenario(a: Scenario | null, b: Scenario | null): boolean {
  if (!a || !b) return a === b;
  if (a.kind === "event" && b.kind === "event") return a.id === b.id;
  if (a.kind === "level" && b.kind === "level") return slug(a.stufe) === slug(b.stufe);
  return false;
}

/** Szenario setzen bzw. loesen, wenn dieselbe Linie erneut geklickt wird. */
export function toggleScenario(s: Scenario): void {
  setCursor({ scenario: sameScenario(state.scenario, s) ? null : s });
}

/** Nur das Szenario (rendert nicht bei jeder Mausbewegung neu). */
export function useScenario(): Scenario | null {
  return useSyncExternalStore(subscribe, () => state.scenario);
}

// Link mit anderem #flut=... in einem schon offenen Tab: ohne Reload nachziehen.
// Zurueck/Vor loest hashchange nicht aus, wenn sich auch ?verein aendert -> popstate.
for (const ev of ["hashchange", "popstate"])
  window.addEventListener(ev, () => setCursor({ scenario: fromHash() }));

/** Replay laeuft: nicht angehalten und kein Zeitpunkt per Klick fixiert. */
const isRunning = () => state.playing && state.pinned == null;

export function useRunning(): boolean {
  return useSyncExternalStore(subscribe, isRunning);
}

/** Replay anhalten bzw. (ab dem fixierten Zeitpunkt) weiterspielen. */
export function toggleRunning(): void {
  setCursor(isRunning() ? { playing: false } : { playing: true, pinned: null });
}

/** Nur die fixierte Ablese-Linie. */
export function usePinned(): number | null {
  return useSyncExternalStore(subscribe, () => state.pinned);
}

/** Nur der Animationszeitpunkt (Chart-Linie im Flut-Modus). */
export function useAnim(): number | null {
  return useSyncExternalStore(subscribe, () => state.anim);
}

/** Ruft `fn`, wenn ein Flut-Szenario endet: zurueck in den Startzustand der App. */
export function useScenarioEnd(fn: () => void): void {
  const s = useScenario();
  const prev = useRef(s);
  const cb = useRef(fn);
  cb.current = fn;
  useEffect(() => {
    if (prev.current && !s) cb.current();
    prev.current = s;
  }, [s]);
}
