const API_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

export type Readiness = {
  status: "ok" | "degraded";
  database: "ok" | "unavailable";
  model: "live" | "mock" | "not_configured";
  access_code_required: boolean;
};

/** Resolves for a degraded backend too. Rejects only when it cannot be reached. */
export async function fetchReadiness(signal?: AbortSignal): Promise<Readiness> {
  const response = await fetch(`${API_URL}/health/ready`, {
    signal,
    cache: "no-store",
  });
  // 503 is also what a hosting proxy sends while the server starts, without JSON.
  const isJson = response.headers
    .get("content-type")
    ?.includes("application/json");
  if (!isJson || (!response.ok && response.status !== 503)) {
    throw new Error(`Unexpected response: HTTP ${response.status}`);
  }
  return (await response.json()) as Readiness;
}
