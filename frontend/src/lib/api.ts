import type { FileFormat } from "./documents";

const API_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

export type Readiness = {
  status: "ok" | "degraded";
  database: "ok" | "unavailable";
  model: "live" | "mock" | "not_configured";
  web_search: "live" | "not_configured";
  access_code_required: boolean;
};

export type Meeting = {
  id: string;
  title: string;
  status: "active" | "ended";
  created_at: string;
  ended_at: string | null;
};

export type Memory = {
  id: number;
  /** Empty for notes that the whole team shares. */
  agent_id: string | null;
  content: string;
};

export type ModelUsage = {
  provider: string;
  model: string;
  requests: number;
  failed_requests: number;
};

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`Request failed: HTTP ${status}`);
  }
}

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

async function send(
  path: string,
  accessCode: string | null,
  init: RequestInit = {},
): Promise<Response> {
  const headers = new Headers(init.headers);
  if (accessCode) headers.set("X-Access-Code", accessCode);
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (!response.ok) throw new ApiError(response.status);
  return response;
}

async function request<T>(
  path: string,
  accessCode: string | null,
  init?: RequestInit,
): Promise<T> {
  const response = await send(path, accessCode, init);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function createMeeting(title: string, accessCode: string | null) {
  return request<Meeting>("/api/meetings", accessCode, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
}

export function listMeetings(accessCode: string | null) {
  return request<Meeting[]>("/api/meetings?limit=5", accessCode);
}

export function endMeeting(id: string, accessCode: string | null) {
  return request<Meeting>(
    `/api/meetings/${encodeURIComponent(id)}/end`,
    accessCode,
    { method: "POST" },
  );
}

export function listMemories(accessCode: string | null) {
  return request<Memory[]>("/api/memories", accessCode);
}

export function fetchUsageToday(accessCode: string | null) {
  return request<{ models: ModelUsage[] }>("/api/usage/today", accessCode);
}

export function deleteMemory(id: number, accessCode: string | null) {
  return request<void>(`/api/memories/${id}`, accessCode, { method: "DELETE" });
}

export async function downloadDocument(
  id: number,
  format: FileFormat,
  accessCode: string | null,
) {
  const response = await send(`/api/documents/${id}/${format}`, accessCode);
  return response.blob();
}

export function liveMeetingUrl(id: string) {
  const base = API_URL.replace(/^http/, "ws");
  return `${base}/api/meetings/${encodeURIComponent(id)}/live`;
}
