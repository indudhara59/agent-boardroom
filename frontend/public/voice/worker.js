// Generates speech in the background, so the page stays responsive.
// The model runs in the browser. Text and audio never leave the computer.

const LIBRARY_URL =
  "https://cdn.jsdelivr.net/npm/kokoro-js@1.2.1/dist/kokoro.web.js";
const MODEL_ID = "onnx-community/Kokoro-82M-v1.0-ONNX";

let tts;
// The model can only handle one sentence at a time.
let queue = Promise.resolve();

self.onmessage = ({ data }) => {
  queue = queue.then(() => (data.type === "load" ? load() : generate(data)));
};

async function load() {
  try {
    const { KokoroTTS } = await import(LIBRARY_URL);
    tts = await KokoroTTS.from_pretrained(MODEL_ID, {
      dtype: "q8",
      device: "wasm",
      progress_callback: ({ status, file, progress }) => {
        if (status === "progress" && file.endsWith(".onnx")) {
          self.postMessage({ type: "progress", percent: progress });
        }
      },
    });
    self.postMessage({ type: "ready" });
  } catch (error) {
    self.postMessage({ type: "failed", reason: String(error) });
  }
}

async function generate({ id, text, voice }) {
  try {
    const started = performance.now();
    const result = await tts.generate(text, { voice });
    const samples = result.audio.slice();
    self.postMessage(
      {
        type: "audio",
        id,
        samples,
        sampleRate: result.sampling_rate,
        seconds: (performance.now() - started) / 1000,
      },
      [samples.buffer],
    );
  } catch (error) {
    self.postMessage({ type: "error", id, reason: String(error) });
  }
}
