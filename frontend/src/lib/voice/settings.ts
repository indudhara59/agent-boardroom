import type { VoiceSettings } from "./session";

const KEY = "agent-boardroom.voice";

export const LANGUAGES = [
  { id: "en-US", label: "English (US)" },
  { id: "en-GB", label: "English (UK)" },
  { id: "en-IN", label: "English (India)" },
  { id: "de-DE", label: "German" },
];

function isKnownLanguage(id: unknown): id is string {
  return LANGUAGES.some((language) => language.id === id);
}

export function loadVoiceSettings(): VoiceSettings {
  const preferred: string = navigator.language;
  const defaults = {
    language: LANGUAGES.some(({ id }) => id === preferred)
      ? preferred
      : preferred.startsWith("de")
        ? "de-DE"
        : "en-US",
    // Phones are usually too slow, and the download is large for a mobile plan.
    useNaturalVoices: !window.matchMedia("(pointer: coarse)").matches,
  };
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? "{}") as {
      language?: unknown;
      useNaturalVoices?: unknown;
    };
    return {
      language: isKnownLanguage(saved.language)
        ? saved.language
        : defaults.language,
      useNaturalVoices:
        typeof saved.useNaturalVoices === "boolean"
          ? saved.useNaturalVoices
          : defaults.useNaturalVoices,
    };
  } catch {
    return defaults;
  }
}

export function saveVoiceSettings(settings: VoiceSettings) {
  try {
    localStorage.setItem(KEY, JSON.stringify(settings));
  } catch {
    // The defaults are used again next time.
  }
}
