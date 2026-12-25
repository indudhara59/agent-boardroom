import type { Readiness } from "@/lib/api";

const MODEL_LABELS: Record<Readiness["model"], string> = {
  live: "Connected",
  mock: "Practice mode, no API key set",
  not_configured: "No API key set",
};

export function ServiceStatus({
  readiness,
  isWaking,
}: {
  readiness: Readiness | null;
  isWaking: boolean;
}) {
  return (
    <section aria-labelledby="status-heading">
      <h2 id="status-heading" className="text-xl font-semibold">
        System status
      </h2>
      <div aria-live="polite" className="mt-5">
        {readiness ? (
          <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Item label="Server" value="Online" tone="good" />
            <Item
              label="Database"
              value={readiness.database === "ok" ? "Connected" : "Unavailable"}
              tone={readiness.database === "ok" ? "good" : "bad"}
            />
            <Item
              label="AI model"
              value={MODEL_LABELS[readiness.model]}
              tone={readiness.model === "live" ? "good" : "signal"}
            />
            <Item
              label="Web search"
              value={
                readiness.web_search === "live" ? "Connected" : "No API key set"
              }
              tone={readiness.web_search === "live" ? "good" : "signal"}
            />
          </dl>
        ) : (
          <p className="text-muted">
            {isWaking
              ? "Waiting for the server. After a quiet period it can take about a minute to start."
              : "Checking the server…"}
          </p>
        )}
      </div>
    </section>
  );
}

const TONES = { good: "bg-good", signal: "bg-signal", bad: "bg-bad" };

function Item({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: keyof typeof TONES;
}) {
  return (
    <div>
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="mt-1 flex items-center gap-2">
        <span
          aria-hidden
          className={`size-2 shrink-0 rounded-full ${TONES[tone]}`}
        />
        {value}
      </dd>
    </div>
  );
}
