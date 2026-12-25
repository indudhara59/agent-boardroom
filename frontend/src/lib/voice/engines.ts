/** A sentence that is ready to be played. */
export type Clip = {
  /** Resolves when the clip has ended or was aborted. */
  play: (signal: AbortSignal) => Promise<void>;
};

export type VoiceEngine = {
  prepare: (text: string, agentId: string) => Promise<Clip>;
};

const NATURAL_VOICES: Record<string, string> = {
  project_manager: "af_heart",
  researcher: "am_michael",
  architect: "bf_emma",
  developer: "am_fenrir",
  qa_security: "af_bella",
  product_analyst: "bm_george",
};

const AGENT_ORDER = Object.keys(NATURAL_VOICES);
const DEVICE_PITCH: Record<string, number> = {
  project_manager: 1.1,
  researcher: 0.85,
  architect: 1.0,
  developer: 0.7,
  qa_security: 1.25,
  product_analyst: 0.95,
};

/** The voices that come with the browser or the operating system. */
export function createDeviceEngine(language: string): VoiceEngine {
  function voiceFor(agentId: string): SpeechSynthesisVoice | undefined {
    const all = speechSynthesis.getVoices();
    const base = language.split("-")[0];
    const matching = all.filter((voice) => voice.lang.startsWith(base));
    return matching[
      Math.max(0, AGENT_ORDER.indexOf(agentId)) % matching.length
    ];
  }

  return {
    async prepare(text, agentId) {
      return {
        play: (signal) =>
          new Promise((resolve) => {
            if (signal.aborted) return resolve();
            const utterance = new SpeechSynthesisUtterance(text);
            utterance.lang = language;
            utterance.voice = voiceFor(agentId) ?? null;
            utterance.pitch = DEVICE_PITCH[agentId] ?? 1;

            const finish = () => {
              clearTimeout(timer);
              signal.removeEventListener("abort", abort);
              resolve();
            };
            const abort = () => {
              speechSynthesis.cancel();
              finish();
            };
            // Some browsers never report the end, so do not wait forever.
            const timer = setTimeout(abort, 5_000 + text.length * 150);
            utterance.onend = finish;
            utterance.onerror = finish;
            signal.addEventListener("abort", abort);
            speechSynthesis.speak(utterance);
          }),
      };
    },
  };
}

type WorkerMessage =
  | { type: "progress"; percent: number }
  | { type: "ready" }
  | { type: "failed"; reason: string }
  | {
      type: "audio";
      id: number;
      samples: Float32Array<ArrayBuffer>;
      sampleRate: number;
      seconds: number;
    }
  | { type: "error"; id: number; reason: string };

type Waiting = {
  resolve: (clip: Clip) => void;
  reject: (error: Error) => void;
};

const SPEED_SAMPLES = 3;

/** Natural voices from a speech model that runs in the browser. English only. */
export class NaturalEngine implements VoiceEngine {
  private readonly worker = new Worker("/voice/worker.js", { type: "module" });
  private readonly waiting = new Map<number, Waiting>();
  private nextId = 0;
  private generated = { sentences: 0, seconds: 0, audioSeconds: 0 };

  constructor(
    private readonly audio: AudioContext,
    private readonly events: {
      onProgress: (percent: number) => void;
      onReady: () => void;
      onFailed: () => void;
      /** The computer needs longer to generate speech than to play it. */
      onTooSlow: () => void;
    },
  ) {
    this.worker.onmessage = ({ data }: MessageEvent<WorkerMessage>) =>
      this.receive(data);
    this.worker.onerror = () => this.fail();
    this.worker.postMessage({ type: "load" });
  }

  prepare(text: string, agentId: string): Promise<Clip> {
    const id = this.nextId++;
    const voice = NATURAL_VOICES[agentId] ?? "af_heart";
    return new Promise((resolve, reject) => {
      this.waiting.set(id, { resolve, reject });
      this.worker.postMessage({ type: "generate", id, text, voice });
    });
  }

  dispose() {
    this.worker.terminate();
    this.waiting.forEach(({ reject }) => reject(new Error("Voice turned off")));
    this.waiting.clear();
  }

  private fail() {
    this.dispose();
    this.events.onFailed();
  }

  private receive(message: WorkerMessage) {
    switch (message.type) {
      case "progress":
        return this.events.onProgress(message.percent);
      case "ready":
        return this.events.onReady();
      case "failed":
        console.warn("Natural voices are not available:", message.reason);
        return this.fail();
      case "error":
        this.waiting.get(message.id)?.reject(new Error(message.reason));
        this.waiting.delete(message.id);
        return;
      case "audio": {
        const { id, samples, sampleRate, seconds } = message;
        const buffer = this.audio.createBuffer(1, samples.length, sampleRate);
        buffer.copyToChannel(samples, 0);
        this.waiting.get(id)?.resolve(this.clip(buffer));
        this.waiting.delete(id);
        this.measure(seconds, buffer.duration);
      }
    }
  }

  private measure(seconds: number, audioSeconds: number) {
    const total = this.generated;
    total.sentences += 1;
    total.seconds += seconds;
    total.audioSeconds += audioSeconds;
    if (
      total.sentences === SPEED_SAMPLES &&
      total.seconds > total.audioSeconds * 1.3
    ) {
      this.events.onTooSlow();
    }
  }

  private clip(buffer: AudioBuffer): Clip {
    return {
      play: (signal) =>
        new Promise((resolve) => {
          if (signal.aborted) return resolve();
          const source = this.audio.createBufferSource();
          source.buffer = buffer;
          source.connect(this.audio.destination);
          const stop = () => source.stop();
          source.onended = () => {
            signal.removeEventListener("abort", stop);
            resolve();
          };
          signal.addEventListener("abort", stop);
          source.start();
        }),
    };
  }
}
