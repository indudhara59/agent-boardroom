import { useId, useState } from "react";
import type { Decision, Discussion, Outcome } from "@/lib/discussion";

const VERDICTS: Record<Outcome["verdict"], { label: string; color: string }> = {
  yes: { label: "The team recommends it", color: "text-good" },
  yes_with_conditions: {
    label: "The team recommends it, with conditions",
    color: "text-signal",
  },
  no: { label: "The team advises against it", color: "text-bad" },
};

export function OutcomeCard({
  discussion,
  outcome,
  canDecide,
  onDecide,
}: {
  discussion: Discussion;
  outcome: Outcome;
  canDecide: boolean;
  onDecide: (decision: Decision, note: string) => void;
}) {
  const headingId = useId();
  const [note, setNote] = useState("");
  const verdict = VERDICTS[outcome.verdict];

  return (
    <section
      aria-labelledby={headingId}
      className="flex flex-col gap-4 rounded-lg border border-line bg-panel p-4"
    >
      <div>
        <h3
          id={headingId}
          className="font-semibold wrap-anywhere first-letter:uppercase"
        >
          {discussion.topic}
        </h3>
        <p className={`mt-1 ${verdict.color}`}>{verdict.label}</p>
      </div>
      <Points title="How to do it" points={outcome.how} />
      <Points title="Drawbacks" points={outcome.drawbacks} />
      <Points title="Effects" points={outcome.effects} />
      <Points title="Future use" points={outcome.future} />
      <Points title="Where the team disagreed" points={outcome.disagreements} />
      <Points title="First step" points={[outcome.next_step]} />

      <div className="border-t border-line pt-4">
        {discussion.decision ? (
          <p className="font-medium">
            {discussion.decision === "approved"
              ? "You decided to go ahead."
              : "You decided not to do it."}
          </p>
        ) : canDecide ? (
          <div className="flex flex-col gap-3">
            <label>
              <span className="text-sm text-muted">
                Your decision. Add a note if you like.
              </span>
              <input
                value={note}
                onChange={(event) => setNote(event.target.value)}
                maxLength={500}
                className="field mt-1.5 bg-ink"
              />
            </label>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => onDecide("approved", note)}
                className="button-primary button-small"
              >
                Go ahead
              </button>
              <button
                type="button"
                onClick={() => onDecide("rejected", note)}
                className="button-quiet button-small"
              >
                Don&apos;t do it
              </button>
            </div>
          </div>
        ) : (
          <p className="text-sm text-muted">No decision yet</p>
        )}
      </div>
    </section>
  );
}

function Points({ title, points }: { title: string; points: string[] }) {
  if (points.length === 0) return null;
  return (
    <div>
      <h4 className="text-sm text-muted">{title}</h4>
      <ul className="mt-1 flex flex-col gap-1.5">
        {points.map((point, index) => (
          <li key={index} className="leading-snug wrap-anywhere">
            {point}
          </li>
        ))}
      </ul>
    </div>
  );
}
