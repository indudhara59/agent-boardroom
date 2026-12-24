import type { Clip, VoiceEngine } from "./engines";
import { splitSentences } from "./text";

export type Speech = { messageId: number; agentId: string; text: string };

// The room still echoes a little after a voice has ended.
const ECHO_MS = 1_500;

/** Reads messages aloud, one after another. */
export class Speaker {
  private queue: Speech[] = [];
  private current: { speech: Speech; controller: AbortController } | null =
    null;
  private isHeld = false;
  private recent = { text: "", endedAt: -Infinity };

  constructor(
    /** Used from the next sentence on when it is replaced. */
    public engine: VoiceEngine,
    private readonly fallback: VoiceEngine,
    private readonly language: string,
    private readonly events: {
      onSpeaking: (agentId: string | null) => void;
      onHeard: (messageId: number) => void;
    },
  ) {}

  get isIdle() {
    return this.current === null && this.queue.length === 0;
  }

  /** What the microphone might be picking up right now. */
  get audibleText() {
    if (this.current) return this.current.speech.text;
    return performance.now() - this.recent.endedAt < ECHO_MS
      ? this.recent.text
      : "";
  }

  enqueue(speech: Speech) {
    this.queue.push(speech);
    this.playNext();
  }

  /** Stops talking and forgets what was still to be said. */
  interrupt() {
    this.queue = [];
    this.current?.controller.abort();
  }

  /** New messages wait until `release` is called. */
  hold() {
    this.isHeld = true;
  }

  release() {
    this.isHeld = false;
    this.playNext();
  }

  private playNext() {
    if (this.current || this.isHeld) return;
    const speech = this.queue.shift();
    if (!speech) return;
    const controller = new AbortController();
    this.current = { speech, controller };
    this.events.onSpeaking(speech.agentId);
    void this.play(speech, controller.signal).then(() => {
      this.recent = { text: speech.text, endedAt: performance.now() };
      this.current = null;
      this.events.onSpeaking(null);
      if (!controller.signal.aborted) this.events.onHeard(speech.messageId);
      this.playNext();
    });
  }

  private async play({ agentId, text }: Speech, signal: AbortSignal) {
    const sentences = splitSentences(text, this.language);
    let upcoming = this.prepare(sentences[0], agentId);
    for (let index = 0; index < sentences.length; index += 1) {
      const clip = await untilAborted(upcoming, signal);
      if (!clip) return;
      const next = sentences[index + 1];
      if (next) upcoming = this.prepare(next, agentId);
      await clip.play(signal);
      if (signal.aborted) return;
    }
  }

  private async prepare(
    sentence: string | undefined,
    agentId: string,
  ): Promise<Clip | null> {
    if (!sentence) return null;
    try {
      return await this.engine.prepare(sentence, agentId);
    } catch {
      return this.fallback.prepare(sentence, agentId);
    }
  }
}

/** Generating a sentence can take a moment, and an interruption must not wait for it. */
function untilAborted<T>(promise: Promise<T>, signal: AbortSignal) {
  return new Promise<T | null>((resolve, reject) => {
    if (signal.aborted) return resolve(null);
    signal.addEventListener("abort", () => resolve(null), { once: true });
    promise.then(resolve, reject);
  });
}
