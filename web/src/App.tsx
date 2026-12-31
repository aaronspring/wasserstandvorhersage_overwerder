import { useEffect, useMemo, useState } from "react";

import Chart, { SERIES } from "./Chart";
import { useScenarioEnd } from "./cursor";
import { fmtDateTime } from "./format";
import { moonPhase } from "./moon";
import InfoMenu, { EXPLAINERS } from "./InfoMenu";
import OverhakenMap from "./OverhakenMap";
import { useTheme } from "./theme";
import type { Payload, SeriesKey } from "./types";
import { vereinFromUrl } from "./vereine";

const DATA_URL = `${import.meta.env.BASE_URL}data.json`;

// Die Seite ist statisch: faellt der stuendliche Deploy laenger aus (API- oder
// Schema-Aenderung bei BSH/PEGELONLINE), zeigt sie sonst kommentarlos veraltete
// Kurven. Ab diesem Alter der data.json wird deshalb gewarnt.
const STALE_MS = 6 * 3600 * 1000;

// Astronomische Tide erst auf Klick in der Legende, sonst wird der Chart voll.
const HIDDEN_DEFAULT: SeriesKey[] = ["astro"];

export default function App() {
  const { colors, mode } = useTheme();
  const [data, setData] = useState<Payload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [verein, setVerein] = useState(vereinFromUrl);
  // Zurueck/Vor im Browser.
  useEffect(() => {
    const onPop = () => setVerein(vereinFromUrl());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  // "Wasser auf Gelände" gilt je Verein; ohne eigene Marke die aus data.json.
  const chartData = useMemo(
    () =>
      data && verein.gelaendeCm !== undefined
        ? { ...data, gelaende_cm: verein.gelaendeCm }
        : data,
    [data, verein],
  );
  // Über die Legende aus-/eingeblendete Serien.
  const [hidden, setHidden] = useState<Set<SeriesKey>>(() => new Set(HIDDEN_DEFAULT));
  // Top-10-Sturmflut-Marken (per Button einblendbar; Default aus, da sie weit
  // ueber Normaltiden liegen und die Skala sonst stauchen).
  const [showSurges, setShowSurges] = useState(false);
  // BSH-Sturmflut-Klassen (Sturmflut/schwere/sehr schwere) als Referenzlinien;
  // Default aus, da sie wie die Top-10 weit ueber Normaltiden liegen.
  const [showSturmflut, setShowSturmflut] = useState(false);
  // Zurueck zur Vorhersage (Flut-Modus beendet): Legende wie beim Start.
  useScenarioEnd(() => {
    setHidden(new Set(HIDDEN_DEFAULT));
    setShowSurges(false);
    setShowSturmflut(false);
  });

  const toggle = (k: SeriesKey) =>
    setHidden((prev) => {
      const next = new Set(prev);
      if (next.has(k)) next.delete(k);
      else next.add(k);
      return next;
    });

  useEffect(() => {
    fetch(DATA_URL, { cache: "no-cache" })
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((d: Payload) => setData(d))
      .catch((e) => setError(String(e)));
  }, []);

  // Minuetlicher Tick, damit die Veraltet-Warnung auch in einem lange offenen
  // Tab erscheint (analog zur wandernden „jetzt"-Linie im Chart).
  const [clock, setClock] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setClock(Date.now()), 60_000);
    return () => clearInterval(id);
  }, []);
  const staleMs = data ? clock - Date.parse(data.generated_at) : 0;

  // Aktuelle Mondphase (treibt ueber Spring-/Nipptide die Tide-Amplitude);
  // an den Minuten-Tick gekoppelt, damit sie auch im lange offenen Tab folgt.
  const moon = moonPhase(clock);

  return (
    <div className="app">
      <header className="head">
        <div className="head-text">
          <h1>
            Wasserstandsvorhersage Overwerder{" "}
            <InfoMenu className="title-info" explainer={EXPLAINERS.app} />
          </h1>
          <p className="sub">
            Tideelbe · km 605,3 ·{" "}
            <span
              className="moon"
              title={`Mondphase: ${moon.label}`}
              aria-label={`Mondphase: ${moon.label}`}
              role="img"
            >
              {moon.emoji}
            </span>
          </p>
          {data && (
            <p className="updated">
              aktualisiert {fmtDateTime(Date.parse(data.generated_at))} Uhr
            </p>
          )}
        </div>
        <div className="header-links">
          <a
            className="alert-link"
            href="https://github.com/aaronspring/wasserstandvorhersage_overwerder/issues?q=label%3Awasserstand-alert"
            target="_blank"
            rel="noopener noreferrer"
            title="Bei Wasser auf dem Gelände legt die App ein GitHub-Issue an. Abonnieren: auf GitHub oben „Watch“ → „Custom“ → „Issues“ wählen (GitHub-Konto nötig)."
          >
            Sturmflut-Warnungen auf GitHub abonnieren
          </a>
          <a
            className="repo-link"
            href="https://github.com/aaronspring/wasserstandvorhersage_overwerder"
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Quellcode auf GitHub"
            title="Quellcode auf GitHub"
          >
            <svg
              width="26"
              height="26"
              viewBox="0 0 16 16"
              fill="currentColor"
              aria-hidden="true"
            >
              <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z" />
            </svg>
          </a>
        </div>
      </header>

      {data && staleMs >= STALE_MS && (
        <div
          className="stale-warning"
          role="alert"
          style={{ borderColor: colors.gelaende, color: colors.gelaende }}
        >
          ⚠️ Daten veraltet: letzte Aktualisierung vor{" "}
          {Math.round(staleMs / 3600000)} h. Die Vorhersage ist möglicherweise
          nicht mehr aktuell.
        </div>
      )}

      <div className="chart-map">
        <main className="chart-card">
          <div className="card-head">
            <h2>Pegel Over</h2>
            <InfoMenu explainer={EXPLAINERS.modell} />
          </div>
          {error && (
            <div className="status">
              Daten konnten nicht geladen werden ({error}).
            </div>
          )}
          {!error && !data && <div className="status">Lade Daten …</div>}
          {chartData && (
            <div className="chart-box">
              <Chart
                data={chartData}
                colors={colors}
                hidden={hidden}
                showSurges={showSurges}
                showSturmflut={showSturmflut}
              />
            </div>
          )}
          {data && (
            <div className="legend">
              {SERIES.filter((m) => data.series[m.key]?.length).map((m) => {
                const off = hidden.has(m.key);
                return (
                  <button
                    type="button"
                    className={`leg-item leg-toggle${off ? " off" : ""}`}
                    key={m.key}
                    onClick={() => toggle(m.key)}
                    aria-pressed={!off}
                    title={off ? "Linie einblenden" : "Linie ausblenden"}
                  >
                    <svg width="26" height="10" aria-hidden="true">
                      <line
                        x1="1"
                        y1="5"
                        x2="25"
                        y2="5"
                        stroke={m.color(colors)}
                        strokeWidth={Math.max(2, m.width)}
                        strokeDasharray={m.dash}
                      />
                    </svg>
                    {m.label.split(" (")[0]}
                  </button>
                );
              })}
              <span className="leg-item">
                <svg width="26" height="10" aria-hidden="true">
                  <line x1="13" y1="0" x2="13" y2="10" stroke={colors.now} strokeWidth="2" />
                </svg>
                jetzt
              </span>
              <span className="leg-item">
                <svg width="26" height="10" aria-hidden="true">
                  <line
                    x1="13"
                    y1="0"
                    x2="13"
                    y2="10"
                    stroke={colors.forecast}
                    strokeWidth="1.5"
                    strokeDasharray="3 3"
                  />
                </svg>
                Vorhersagebeginn
              </span>
              {typeof chartData?.gelaende_cm === "number" ? (
                <span
                  className="leg-item"
                  title={
                    verein.gelaendeCm === undefined
                      ? "Ab St. Pauli NN+3,0 m steht Wasser auf dem Overwerder-Gelände (auf Pegel Over übersetzt)"
                      : `Geschätzt: Ab ${verein.gelaendeCm} cm am Pegel Over steht etwa ein Fünftel des Geländes unter Wasser (${verein.short})`
                  }
                >
                  <svg width="26" height="10" aria-hidden="true">
                    <line
                      x1="1"
                      y1="5"
                      x2="25"
                      y2="5"
                      stroke={colors.gelaende}
                      strokeWidth="1.5"
                      strokeDasharray="6 3"
                    />
                  </svg>
                  Wasser auf Gelände
                </span>
              ) : null}
              {data.surge_lines?.length ? (
                <button
                  type="button"
                  className={`leg-item leg-toggle${showSurges ? "" : " off"}`}
                  onClick={() => setShowSurges((v) => !v)}
                  aria-pressed={showSurges}
                  title="Historische Top-10-Sturmfluten als Referenzlinien"
                >
                  <svg width="26" height="10" aria-hidden="true">
                    <line
                      x1="1"
                      y1="5"
                      x2="25"
                      y2="5"
                      stroke={colors.surge}
                      strokeWidth="2"
                    />
                  </svg>
                  Top-10 Sturmfluten
                </button>
              ) : null}
              {data.sturmflut_lines?.length ? (
                <button
                  type="button"
                  className={`leg-item leg-toggle${showSturmflut ? "" : " off"}`}
                  onClick={() => setShowSturmflut((v) => !v)}
                  aria-pressed={showSturmflut}
                  title="BSH-Sturmflut-Klassen (Sturmflut, schwere, sehr schwere) als Referenzlinien, auf Pegel Over übersetzt"
                >
                  <svg width="26" height="10" aria-hidden="true">
                    <line
                      x1="1"
                      y1="5"
                      x2="25"
                      y2="5"
                      stroke={colors.sturmflut}
                      strokeWidth="1.5"
                      strokeDasharray="6 3"
                    />
                  </svg>
                  Sturmflut-Stufen
                </button>
              ) : null}
              {data.surge_doc_url && (
                <a
                  className="leg-item leg-link"
                  href={data.surge_doc_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Methodik und vollständige Top-10-Tabelle"
                >
                  Top-10 ↗
                </a>
              )}
              {data.recent_doc_url && (
                <a
                  className="leg-item leg-link"
                  href={data.recent_doc_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Die letzten fünf Sturmfluten mit Links zur Animation"
                >
                  Letzte 5 ↗
                </a>
              )}
              {data.eda_doc_url && (
                <a
                  className="leg-item leg-link"
                  href={data.eda_doc_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Sturmflut-Analyse: Häufigkeit, Saisonalität, Trend und wie oft Wasser auf dem Gelände steht"
                >
                  Sturmflut-Analyse ↗
                </a>
              )}
            </div>
          )}
          {data && (
            <details className="chart-foot foot-details">
              <summary>Details</summary>
              Legende antippen blendet Linien ein und aus (z. B. die astronomische Tide) · „Top-10 Sturmfluten" zeigt die
              historischen Scheitel, „Sturmflut-Stufen" die BSH-Klassen · ins Diagramm
              tippen zeigt die Werte je Linie · ziehen zoomt hinein · Übersichtsleiste
              unten verschieben/aufziehen oder „Ganzer Zeitraum" zeigt die volle
              Vorhersage · Standardansicht: 12 h zurück und 36 h voraus
              <br />
              PNP Over = NHN − 5,10 m · Werte in cm über Pegelnullpunkt · gesetzliche Zeit
              (Europe/Berlin)
              <br />
              Quellen:{" "}
          <a
            href="https://www.bsh.de/DE/DATEN/Vorhersagen/Wasserstand_Nordsee/wasserstand_nordsee_node.html"
            target="_blank"
            rel="noreferrer"
          >
            BSH-Kurvenvorhersage
          </a>{" "}
          (
          <a href="https://creativecommons.org/licenses/by/4.0/deed.de" target="_blank" rel="noreferrer">
            CC BY 4.0
          </a>
          ),{" "}
          <a href="https://www.pegelonline.wsv.de/" target="_blank" rel="noreferrer">
            PEGELONLINE
          </a>{" "}
          (WSV). Interpolation
              Zollenspieker ↔ St. Pauli auf Overwerder, kalibriert am Pegel Over.
            </details>
          )}
        </main>

        {data && (
          <OverhakenMap
            data={data}
            dark={mode === "dark"}
            verein={verein}
            setVerein={setVerein}
          />
        )}
      </div>

      <footer className="page-foot">
        Privates Hobbyprojekt, mit KI gebaut · ohne Gewähr · keine amtliche
        Sturmflutwarnung
        <br />
        <small>
          Impressum: Aaron Spring,{" "}
          <a href="https://aaronspring.github.io" target="_blank" rel="noreferrer">
            aaronspring.github.io
          </a>
        </small>
      </footer>

    </div>
  );
}
