"use client";

import { useEffect, useState } from "react";
import { fetchReadiness, type Readiness } from "@/lib/api";

const RETRY_DELAY_MS = 5_000;

const MODEL_LABELS: Record<Readiness["model"], string> = {
  live: "Connected",
  mock: "Practice mode, no API key set",
  not_configured: "No API key set",
};

export function ServiceStatus() {
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [isWaking, setIsWaking] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function check() {
      try {
        setReadiness(await fetchReadiness(controller.signal));
      } catch {
        if (controller.signal.aborted) return;
        // The free server sleeps when idle, so keep trying until it answers.
        setIsWaking(true);
        timer = setTimeout(check, RETRY_DELAY_MS);
      }
    }

    void check();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, []);

  return (
    <section aria-labelledby="status-heading">
      <h2 id="status-heading" className="text-xl font-semibold">
        System status
      </h2>
      <div aria-live="polite" className="mt-5">
        {readiness ? (
          <dl className="grid gap-4 sm:grid-cols-3">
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
        <span aria-hidden className={`size-2 shrink-0 rounded-full ${TONES[tone]}`} />
        {value}
      </dd>
    </div>
  );
}
