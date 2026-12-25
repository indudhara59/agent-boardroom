"use client";

import { useEffect, useState } from "react";
import { loadAccessCode } from "@/lib/access-code";
import { fetchUsageToday, type ModelUsage } from "@/lib/api";

export function UsageToday() {
  const [models, setModels] = useState<ModelUsage[]>([]);

  useEffect(() => {
    let isCurrent = true;
    fetchUsageToday(loadAccessCode())
      .then((usage) => isCurrent && setModels(usage.models))
      // Without an access code there is nothing to show yet.
      .catch(() => undefined);
    return () => {
      isCurrent = false;
    };
  }, []);

  if (models.length === 0) return null;

  return (
    <section aria-labelledby="usage-heading">
      <h2 id="usage-heading" className="text-xl font-semibold">
        AI model calls today
      </h2>
      <ul className="mt-3 divide-y divide-line">
        {models.map(({ provider, model, requests, failed_requests }) => (
          <li
            key={`${provider}:${model}`}
            className="flex justify-between gap-6 py-3"
          >
            <span className="min-w-0 wrap-anywhere">{model}</span>
            <span className="shrink-0 text-muted">
              {requests}
              {failed_requests > 0 && `, ${failed_requests} failed`}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
