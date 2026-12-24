"use client";

import { useEffect, useState } from "react";
import { fetchReadiness, type Readiness } from "./api";

const RETRY_DELAY_MS = 5_000;

export function useReadiness() {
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

  return { readiness, isWaking };
}
