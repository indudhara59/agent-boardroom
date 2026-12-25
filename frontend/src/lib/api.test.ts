import { afterEach, expect, test, vi } from "vitest";
import { fetchReadiness } from "./api";

afterEach(() => vi.unstubAllGlobals());

function stubFetch(response: Response) {
  const fetchMock = vi.fn().mockResolvedValue(response);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const ready = {
  status: "ok",
  database: "ok",
  model: "live",
  web_search: "live",
  access_code_required: true,
};

test("returns the readiness report", async () => {
  const fetchMock = stubFetch(Response.json(ready));
  await expect(fetchReadiness()).resolves.toEqual(ready);
  expect(fetchMock.mock.calls[0][0]).toBe("http://localhost:8000/health/ready");
});

test("returns the report of a degraded backend", async () => {
  const degraded = { ...ready, status: "degraded", database: "unavailable" };
  stubFetch(Response.json(degraded, { status: 503 }));
  await expect(fetchReadiness()).resolves.toEqual(degraded);
});

test("rejects the placeholder page of a sleeping server", async () => {
  stubFetch(
    new Response("<html></html>", {
      status: 503,
      headers: { "content-type": "text/html" },
    }),
  );
  await expect(fetchReadiness()).rejects.toThrow("HTTP 503");
});

test("rejects other errors", async () => {
  stubFetch(Response.json({ detail: "Not found" }, { status: 404 }));
  await expect(fetchReadiness()).rejects.toThrow("HTTP 404");
});
