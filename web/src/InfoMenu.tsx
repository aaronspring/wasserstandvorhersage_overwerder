// Info-Symbol in einer Karte: oeffnet die statischen Erklaerseiten
// (web/public/explainer/*.html, Archify, siehe docs/explainer/) im neuen Tab.
// Ein Link -> direkt verlinktes Symbol, mehrere -> kleines Menue.

export interface InfoLink {
  href: string;
  label: string;
}

const BASE = `${import.meta.env.BASE_URL}explainer/`;

export const EXPLAINERS = {
  app: { href: `${BASE}app.html`, label: "So funktioniert die App" },
  modell: { href: `${BASE}modell.html`, label: "Das Vorhersagemodell" },
  ueberflutung: {
    href: `${BASE}ueberflutung.html`,
    label: "So rechnet die Überflutungskarte",
  },
} satisfies Record<string, InfoLink>;

function InfoIcon() {
  return (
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
  );
}

export default function InfoMenu({
  links,
  className = "",
}: {
  links: InfoLink[];
  className?: string;
}) {
  if (links.length === 1) {
    const [l] = links;
    return (
      <a
        className={`info-toggle ${className}`}
        href={l.href}
        target="_blank"
        rel="noopener noreferrer"
        title={`${l.label} (Erklärseite)`}
        aria-label={`${l.label} (Erklärseite, neuer Tab)`}
      >
        <InfoIcon />
      </a>
    );
  }
  return (
    <details className={`info-menu ${className}`}>
      <summary className="info-toggle" title="Wie funktioniert das?" aria-label="Erklärseiten">
        <InfoIcon />
      </summary>
      <div className="info-popover">
        {links.map((l) => (
          <a key={l.href} href={l.href} target="_blank" rel="noopener noreferrer">
            {l.label}
          </a>
        ))}
      </div>
    </details>
  );
}
