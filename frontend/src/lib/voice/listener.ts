// The browser API is not part of the TypeScript library yet.
type RecognitionResult = { isFinal: boolean; 0: { transcript: string } };
type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult:
    | ((event: {
        resultIndex: number;
        results: ArrayLike<RecognitionResult>;
      }) => void)
    | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: (track?: MediaStreamTrack) => void;
  abort: () => void;
};
type RecognitionConstructor = new () => Recognition;

declare global {
  interface Window {
    SpeechRecognition?: RecognitionConstructor;
    webkitSpeechRecognition?: RecognitionConstructor;
  }
}

export type ListenerProblem = "microphone" | "unsupported" | "recognition";

export type ListenerEvents = {
  /** Words so far. They can still change. */
  onInterim: (text: string) => void;
  /** Everything said until a short silence. */
  onUtterance: (text: string) => void;
  onProblem: (problem: ListenerProblem) => void;
};

// Long enough to think for a moment in the middle of a sentence.
const SILENCE_MS = 1_200;
const MAX_FAILURES = 4;

/** Turns speech from the microphone into text until it is stopped. */
export class SpeechListener {
  private recognition: Recognition | null = null;
  private stream: MediaStream | null = null;
  private isStopped = false;
  private failures = 0;
  private finished = "";
  private interim = "";
  private silence: ReturnType<typeof setTimeout> | undefined;

  constructor(private readonly events: ListenerEvents) {}

  async start(language: string) {
    const Recognizer =
      window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!Recognizer) return this.events.onProblem("unsupported");
    try {
      // Echo cancellation removes most of the agents' voices.
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
    } catch {
      if (!this.isStopped) this.events.onProblem("microphone");
      return;
    }
    if (this.isStopped) return this.stop();

    const recognition = new Recognizer();
    this.recognition = recognition;
    recognition.lang = language;
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.onresult = ({ resultIndex, results }) => {
      this.failures = 0;
      this.interim = "";
      for (let index = resultIndex; index < results.length; index += 1) {
        const result = results[index];
        const text = result[0].transcript.trim();
        if (result.isFinal) this.finished = join(this.finished, text);
        else this.interim = join(this.interim, text);
      }
      const all = join(this.finished, this.interim);
      if (!all) return;
      this.events.onInterim(all);
      clearTimeout(this.silence);
      this.silence = setTimeout(() => this.finishUtterance(), SILENCE_MS);
    };
    recognition.onerror = ({ error }) => {
      if (error === "no-speech" || error === "aborted") return;
      const isPermanent = [
        "not-allowed",
        "service-not-allowed",
        "audio-capture",
        "language-not-supported",
      ].includes(error);
      this.failures += 1;
      if (isPermanent || this.failures >= MAX_FAILURES) this.giveUp();
    };
    // Browsers end the recognition after a while or a silence.
    recognition.onend = () => {
      if (this.isStopped) return;
      setTimeout(() => this.listen(), this.failures * 1_000);
    };
    this.listen();
  }

  stop() {
    this.isStopped = true;
    clearTimeout(this.silence);
    this.recognition?.abort();
    this.recognition = null;
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
  }

  private listen() {
    if (this.isStopped || !this.recognition) return;
    try {
      // Browsers that cannot take a track use the microphone directly.
      this.recognition.start(this.stream?.getAudioTracks()[0]);
    } catch {
      this.giveUp();
    }
  }

  private giveUp() {
    if (this.isStopped) return;
    this.stop();
    this.events.onProblem("recognition");
  }

  private finishUtterance() {
    const text = join(this.finished, this.interim);
    this.finished = "";
    if (this.interim) {
      // These words would arrive again as a final result, so start afresh.
      this.interim = "";
      this.recognition?.abort();
    }
    this.events.onUtterance(text);
  }
}

function join(first: string, second: string) {
  return `${first} ${second}`.trim();
}
