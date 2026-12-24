"use client";

import { useState } from "react";
import type { VoiceSession, VoiceState } from "@/lib/voice/session";
import {
  LANGUAGES,
  loadVoiceSettings,
  saveVoiceSettings,
} from "@/lib/voice/settings";

export function VoiceBar({
  voice,
  session,
}: {
  voice: VoiceState;
  session: VoiceSession;
}) {
  return (
    <section
      aria-label="Voice"
      className="mx-3 mb-1 shrink-0 rounded-lg border border-line px-4 py-3 lg:mx-4 lg:mb-4"
    >
      {voice.isOn ? (
        <ActiveVoice voice={voice} onTurnOff={() => session.turnOff()} />
      ) : (
        <VoiceSetup session={session} />
      )}
    </section>
  );
}

function VoiceSetup({ session }: { session: VoiceSession }) {
  const [settings, setSettings] = useState(loadVoiceSettings);
  const isEnglish = settings.language.startsWith("en");

  function change(update: Partial<typeof settings>) {
    const next = { ...settings, ...update };
    setSettings(next);
    saveVoiceSettings(next);
  }

  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
      <button
        type="button"
        onClick={() => session.turnOn(settings)}
        className="button-primary"
      >
        Turn on voice
      </button>
      <label className="flex items-center gap-2 text-sm">
        <span className="text-muted">Language</span>
        <select
          value={settings.language}
          onChange={(event) => change({ language: event.target.value })}
          className="rounded-md border border-line bg-panel px-2 py-1.5"
        >
          {LANGUAGES.map(({ id, label }) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
      </label>
      {isEnglish && (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={settings.useNaturalVoices}
            onChange={(event) =>
              change({ useNaturalVoices: event.target.checked })
            }
            className="size-4 accent-signal"
          />
          <span>
            Natural voices{" "}
            <span className="text-muted">(about 90 MB, downloaded once)</span>
          </span>
        </label>
      )}
    </div>
  );
}

const PROBLEMS: Record<NonNullable<VoiceState["problem"]>, string> = {
  microphone:
    "The microphone is not available. Allow it in your browser and turn voice on again. You can hear the team and type.",
  unsupported:
    "This browser cannot turn speech into text. Use Chrome to talk. You can hear the team and type.",
  recognition:
    "Speech recognition stopped working. Turn voice off and on to try again. You can hear the team and type.",
};

function ActiveVoice({
  voice,
  onTurnOff,
}: {
  voice: VoiceState;
  onTurnOff: () => void;
}) {
  return (
    <div className="flex items-start gap-4">
      <div className="min-w-0 flex-1">
        {voice.problem ? (
          <p role="alert" className="text-bad">
            {PROBLEMS[voice.problem]}
          </p>
        ) : (
          <p className="line-clamp-3">
            <span className={voice.leadWords ? "text-signal" : "text-muted"}>
              {voice.leadWords ? "You: " : "Listening. Just start talking."}
            </span>
            {voice.leadWords}
          </p>
        )}
        <VoiceHint voice={voice} />
      </div>
      <button
        type="button"
        onClick={onTurnOff}
        className="button-quiet button-small"
      >
        Turn off voice
      </button>
    </div>
  );
}

function VoiceHint({ voice: { naturalVoices } }: { voice: VoiceState }) {
  const text = {
    off: null,
    ready: null,
    loading: `Preparing natural voices${
      naturalVoices.status === "loading" && naturalVoices.percent > 0
        ? `, ${Math.round(naturalVoices.percent)}%`
        : "…"
    }`,
    failed: "Natural voices could not be loaded. Using your device's voices.",
    too_slow:
      "This computer is too slow for natural voices. Using your device's voices.",
  }[naturalVoices.status];
  return text && <p className="mt-1 text-sm text-muted">{text}</p>;
}
