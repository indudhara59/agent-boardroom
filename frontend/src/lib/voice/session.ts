import { createDeviceEngine, NaturalEngine, type VoiceEngine } from "./engines";
import {
  SpeechListener,
  type ListenerEvents,
  type ListenerProblem,
} from "./listener";
import { Speaker, type Speech } from "./speaker";
import { fixNames, isEcho } from "./text";

export type NaturalVoices =
  | { status: "off" | "ready" | "failed" | "too_slow" }
  | { status: "loading"; percent: number };

export type VoiceState = {
  isOn: boolean;
  /** Whether the lead can speak. Without a microphone, the voices still work. */
  isListening: boolean;
  speakingAgentId: string | null;
  /** What the lead is saying right now. */
  leadWords: string;
  naturalVoices: NaturalVoices;
  problem: ListenerProblem | null;
};

export type VoiceSettings = { language: string; useNaturalVoices: boolean };

export const initialVoiceState: VoiceState = {
  isOn: false,
  isListening: false,
  speakingAgentId: null,
  leadWords: "",
  naturalVoices: { status: "off" },
  problem: null,
};

type Meeting = {
  say: (text: string) => void;
  /** Tells the server what was played, or null when voice is turned off. */
  reportHeard: (messageId: number | null) => void;
};

type Listener = { start: (language: string) => void; stop: () => void };

type Parts = {
  createListener: (events: ListenerEvents) => Listener;
  createEngine: (language: string) => VoiceEngine;
};

const BROWSER_PARTS: Parts = {
  createListener: (events) => new SpeechListener(events),
  createEngine: createDeviceEngine,
};

// Coughs and noise look like speech at first. The team goes on after this time.
const FALSE_ALARM_MS = 3_000;

/** A spoken meeting: the lead talks, the agents answer aloud, and nobody talks over the lead. */
export class VoiceSession {
  private state = initialVoiceState;
  private readonly subscribers = new Set<() => void>();
  private speaker: Speaker | null = null;
  private listener: Listener | null = null;
  private natural: NaturalEngine | null = null;
  private audio: AudioContext | null = null;
  private lastMessageId = 0;
  private falseAlarm: ReturnType<typeof setTimeout> | undefined;

  constructor(
    private readonly meeting: Meeting,
    private readonly parts: Parts = BROWSER_PARTS,
  ) {}

  subscribe = (subscriber: () => void) => {
    this.subscribers.add(subscriber);
    return () => {
      this.subscribers.delete(subscriber);
    };
  };

  getState = () => this.state;

  /** Has to be called from a click, because browsers block sound otherwise. */
  turnOn({ language, useNaturalVoices }: VoiceSettings) {
    if (this.state.isOn) return;
    const deviceEngine = this.parts.createEngine(language);
    const speaker = new Speaker(deviceEngine, deviceEngine, language, {
      onSpeaking: (speakingAgentId) => this.update({ speakingAgentId }),
      onHeard: (messageId) => this.meeting.reportHeard(messageId),
    });
    this.speaker = speaker;
    this.listener = this.parts.createListener({
      onInterim: (text) => this.leadIsTalking(text),
      onUtterance: (text) => this.leadHasSpoken(text),
      onProblem: (problem) => this.update({ problem, isListening: false }),
    });
    this.state = { ...initialVoiceState, isOn: true, isListening: true };
    if (useNaturalVoices && language.startsWith("en")) {
      this.loadNaturalVoices(speaker, deviceEngine);
    }
    this.update({});
    this.meeting.reportHeard(this.lastMessageId);
    this.listener.start(language);
  }

  turnOff() {
    if (!this.state.isOn) return;
    clearTimeout(this.falseAlarm);
    this.listener?.stop();
    this.speaker?.interrupt();
    this.natural?.dispose();
    void this.audio?.close();
    this.listener = this.speaker = this.natural = this.audio = null;
    this.meeting.reportHeard(null);
    this.update(initialVoiceState);
  }

  /** After joining or reconnecting. Older messages are not read aloud. */
  joined(lastMessageId: number) {
    this.lastMessageId = Math.max(this.lastMessageId, lastMessageId);
    if (this.state.isOn) this.meeting.reportHeard(this.lastMessageId);
  }

  agentSaid(speech: Speech) {
    this.lastMessageId = Math.max(this.lastMessageId, speech.messageId);
    this.speaker?.enqueue(speech);
  }

  /** The lead sent something or stopped the discussion, so the last answers are outdated. */
  moveOn() {
    if (!this.speaker) return;
    clearTimeout(this.falseAlarm);
    this.update({ leadWords: "" });
    this.speaker.interrupt();
    this.speaker.release();
    this.meeting.reportHeard(this.lastMessageId);
  }

  private leadIsTalking(text: string) {
    if (!this.speaker || this.isEcho(text)) return;
    this.update({ leadWords: text });
    this.speaker.hold();
    this.speaker.interrupt();
    clearTimeout(this.falseAlarm);
    this.falseAlarm = setTimeout(() => this.carryOn(), FALSE_ALARM_MS);
  }

  private leadHasSpoken(text: string) {
    // The start of the sentence already stopped the voices, so this is no echo then.
    if (!this.state.leadWords && this.isEcho(text)) return;
    this.meeting.say(fixNames(text));
    this.moveOn();
  }

  private carryOn() {
    this.update({ leadWords: "" });
    this.speaker?.release();
    if (this.speaker?.isIdle) this.meeting.reportHeard(this.lastMessageId);
  }

  private isEcho(text: string) {
    const audible = this.speaker?.audibleText;
    return Boolean(audible) && isEcho(text, audible!);
  }

  private loadNaturalVoices(speaker: Speaker, deviceEngine: VoiceEngine) {
    this.audio = new AudioContext();
    void this.audio.resume();
    const giveUp = (status: "failed" | "too_slow") => {
      speaker.engine = deviceEngine;
      this.update({ naturalVoices: { status } });
    };
    const natural = new NaturalEngine(this.audio, {
      onProgress: (percent) =>
        this.update({ naturalVoices: { status: "loading", percent } }),
      onReady: () => {
        speaker.engine = natural;
        this.update({ naturalVoices: { status: "ready" } });
      },
      onFailed: () => giveUp("failed"),
      onTooSlow: () => giveUp("too_slow"),
    });
    this.natural = natural;
    this.state = {
      ...this.state,
      naturalVoices: { status: "loading", percent: 0 },
    };
  }

  private update(change: Partial<VoiceState>) {
    this.state = { ...this.state, ...change };
    this.subscribers.forEach((notify) => notify());
  }
}
