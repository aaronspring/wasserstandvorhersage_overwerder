import { useEffect, useState } from "react";

import { slug, type Scenario } from "./cursor";
import type { Point } from "./types";

// Over-Kurven der Top-Sturmfluten, je Schwelle eines typischen Ereignisses
// (export_surge_events.py) und der letzten fuenf (update_recent_surges.py), cm ueber PNP. Karte und Chart teilen sich den Abruf.
const EVENTS_URL = `${import.meta.env.BASE_URL}surge_events.json`;

// Flut-Modus (Karten-Animation und Chart): Scheitel +-12 h.
export const FLOOD_HALF_MS = 12 * 3600_000;

export interface SurgeEvent {
  rank?: number;
  stufe?: string;
  label: string;
  peak: string;
  peak_cm: number;
  series: Point[];
}

export interface Events {
  events: SurgeEvent[];
  typical: SurgeEvent[];
  recent: SurgeEvent[];
}

const EMPTY: Events = { events: [], typical: [], recent: [] };
let cache: Promise<Events> | null = null;

export function useEvents(): Events {
  const [ev, setEv] = useState<Events>(EMPTY);
  useEffect(() => {
    // no-cache: beim Server nachfragen (ETag), sonst fehlen neue Ereignisse bis
    // zu 10 min nach dem Deploy (GitHub Pages: max-age=600) und Links laufen leer.
    cache ??= fetch(EVENTS_URL, { cache: "no-cache" })
      .then((r) => (r.ok ? r.json() : {}))
      .then((j: Partial<Events>) => ({
        events: j.events ?? [],
        typical: j.typical ?? [],
        recent: j.recent ?? [],
      }))
      .catch(() => EMPTY);
    cache.then(setEv);
  }, []);
  return ev;
}

/** Ereignis zum Szenario: Top- oder letzte Sturmflut per Name (oder alter Rang), sonst typisches der Schwelle. */
export function findEvent(s: Scenario | null, ev: Events): SurgeEvent | null {
  if (!s) return null;
  return (
    (s.kind === "event"
      ? [...ev.events, ...ev.recent].find((x) => slug(x.label) === s.id || String(x.rank) === s.id)
      : ev.typical.find((x) => x.stufe && slug(x.stufe) === slug(s.stufe))) ?? null
  );
}
