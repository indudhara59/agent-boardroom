import { currentPhase, PHASES, type Discussion } from "@/lib/discussion";

export function DiscussionBar({
  discussion,
  isLive,
  onStop,
  onContinue,
}: {
  discussion: Discussion;
  isLive: boolean;
  /** Without it, the discussion can only be watched. */
  onStop?: () => void;
  onContinue?: () => void;
}) {
  const current = currentPhase(discussion);
  const isPaused = discussion.status === "paused";

  return (
    <section
      aria-label="Discussion"
      className="flex flex-col gap-3 border-b border-line bg-panel px-4 py-3"
    >
      <div className="flex items-center gap-3">
        <p className="min-w-0 flex-1 truncate">
          <span className="text-muted">
            {isPaused ? "Paused: " : "Discussing: "}
          </span>
          {discussion.topic}
        </p>
        {isPaused && onContinue && (
          <button
            type="button"
            onClick={onContinue}
            disabled={!isLive}
            className="button-primary button-small"
          >
            Continue
          </button>
        )}
        {onStop && (
          <button
            type="button"
            onClick={onStop}
            disabled={!isLive}
            className="button-quiet button-small"
          >
            Stop
          </button>
        )}
      </div>
      <ol className="grid grid-cols-5 gap-1.5">
        {PHASES.map(({ id, title }, index) => (
          <li
            key={id}
            aria-current={index === current ? "step" : undefined}
            className={`min-w-0 border-t-2 pt-1.5 text-xs sm:text-sm ${
              index < current
                ? "border-good text-muted"
                : index === current
                  ? "border-signal"
                  : "border-line text-muted"
            }`}
          >
            {title}
          </li>
        ))}
      </ol>
    </section>
  );
}
