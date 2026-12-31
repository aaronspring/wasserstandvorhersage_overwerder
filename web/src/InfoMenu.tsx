// Info-Symbol: verlinkt eine statische Erklaerseite (web/public/explainer/*.html,
// Archify, siehe docs/explainer/) im neuen Tab. Je eins am Seitentitel (App),
// in der Vorhersage-Karte (Modell) und neben der Vereinsauswahl (Ueberflutung).

export interface Explainer {
  href: string;
  label: string;
}

const BASE = `${import.meta.env.BASE_URL}explainer/`;

export const EXPLAINERS = {
  app: { href: `${BASE}app.html`, label: "So funktioniert die App" },
  modell: { href: `${BASE}modell.html`, label: "So rechnet das Vorhersagemodell" },
  ueberflutung: {
    href: `${BASE}ueberflutung.html`,
    label: "So rechnet die Überflutungskarte",
  },
} satisfies Record<string, Explainer>;

export default function InfoMenu({
  explainer,
  className = "",
}: {
  explainer: Explainer;
  className?: string;
}) {
  return (
    <a
      className={`info-toggle ${className}`}
      href={explainer.href}
      target="_blank"
      rel="noopener noreferrer"
      title={`${explainer.label} (Erklärseite)`}
      aria-label={`${explainer.label} (Erklärseite, neuer Tab)`}
    >
      <svg
        width="18"
        height="18"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        aria-hidden="true"
      >
        <circle cx="12" cy="12" r="10" />
        <path d="M12 11v6M12 7.5v.01" />
      </svg>
    </a>
  );
}
