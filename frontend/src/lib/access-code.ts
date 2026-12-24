const KEY = "agent-boardroom.access-code";

/** Kept for the browser tab only. Storage can be blocked, so failures are ignored. */
export function loadAccessCode(): string | null {
  try {
    return sessionStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function saveAccessCode(code: string) {
  try {
    sessionStorage.setItem(KEY, code);
  } catch {
    // The code then has to be entered again on the next page.
  }
}
