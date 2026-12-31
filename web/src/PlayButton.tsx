import { toggleRunning, useRunning } from "./cursor";

/** Replay abspielen/anhalten; im Chart und im Kopf der Karte (gleicher Zustand). */
export default function PlayButton({ className, title }: { className: string; title: string }) {
  const running = useRunning();
  const text = running ? "Anhalten" : "Abspielen";
  return (
    <button
      type="button"
      className={`chart-btn play-btn ${className}`}
      aria-label={text}
      title={title}
      onClick={toggleRunning}
    >
      <svg width="10" height="10" viewBox="0 0 10 10" fill="currentColor" aria-hidden="true">
        <path d={running ? "M1 0h3v10H1zM6 0h3v10H6z" : "M1 0l9 5-9 5z"} />
      </svg>
      <span className="play-text">{text}</span>
    </button>
  );
}
