import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { VoiceEngine } from "./engines";
import type { ListenerEvents } from "./listener";
import { VoiceSession } from "./session";

/** Every sentence takes one second. */
const engine: VoiceEngine = {
  prepare: async (text, agentId) => ({
    play: (signal) =>
      new Promise((resolve) => {
        played.push(`${agentId}: ${text}`);
        const timer = setTimeout(resolve, 1_000);
        signal.addEventListener("abort", () => {
          clearTimeout(timer);
          resolve();
        });
      }),
  }),
};

let played: string[];
let lead: ListenerEvents;
let log: string[];
let session: VoiceSession;

beforeEach(() => {
  vi.useFakeTimers();
  played = [];
  log = [];
  session = new VoiceSession(
    {
      say: (text) => log.push(`say ${text}`),
      reportHeard: (id) => log.push(`heard ${id}`),
    },
    {
      createEngine: () => engine,
      createListener: (events) => {
        lead = events;
        return { start: () => undefined, stop: () => log.push("mic off") };
      },
    },
  );
  session.joined(5);
  session.turnOn({ language: "en-US", useNaturalVoices: false });
});

afterEach(() => vi.useRealTimers());

const leo = { messageId: 6, agentId: "leo", text: "One moment. Two weeks." };
const ines = { messageId: 7, agentId: "ines", text: "Too risky." };

test("answers are read one after another and reported when finished", async () => {
  expect(log).toEqual(["heard 5"]);
  session.agentSaid(leo);
  session.agentSaid(ines);
  await vi.advanceTimersByTimeAsync(1_500);
  expect(session.getState().speakingAgentId).toBe("leo");
  expect(log).toEqual(["heard 5"]);
  await vi.advanceTimersByTimeAsync(2_000);
  expect(played).toEqual([
    "leo: One moment.",
    "leo: Two weeks.",
    "ines: Too risky.",
  ]);
  expect(log).toEqual(["heard 5", "heard 6", "heard 7"]);
  expect(session.getState().speakingAgentId).toBeNull();
});

test("the team is quiet as soon as the lead talks", async () => {
  session.agentSaid(leo);
  await vi.advanceTimersByTimeAsync(500);
  lead.onInterim("wait");
  await vi.advanceTimersByTimeAsync(0);
  expect(session.getState()).toMatchObject({
    speakingAgentId: null,
    leadWords: "wait",
  });
  // An answer that arrives now must not talk over the lead.
  session.agentSaid(ines);
  await vi.advanceTimersByTimeAsync(1_000);
  lead.onUtterance("wait, inez, what is the budget?");
  await vi.advanceTimersByTimeAsync(5_000);
  expect(played).toEqual(["leo: One moment."]);
  expect(log.slice(1)).toEqual([
    "say wait, Ines, what is the budget?",
    "heard 7",
  ]);
});

test("the agent's own voice does not interrupt it", async () => {
  session.agentSaid(leo);
  await vi.advanceTimersByTimeAsync(500);
  lead.onInterim("two weeks");
  lead.onUtterance("two weeks");
  expect(session.getState().speakingAgentId).toBe("leo");
  await vi.advanceTimersByTimeAsync(2_000);
  expect(log).toEqual(["heard 5", "heard 6"]);
});

test("the meeting goes on after a noise", async () => {
  session.agentSaid(leo);
  await vi.advanceTimersByTimeAsync(500);
  lead.onInterim("hm");
  await vi.advanceTimersByTimeAsync(3_100);
  expect(log).toEqual(["heard 5", "heard 6"]);

  lead.onInterim("hm");
  session.agentSaid(ines);
  await vi.advanceTimersByTimeAsync(4_200);
  expect(played.at(-1)).toBe("ines: Too risky.");
  expect(log.at(-1)).toBe("heard 7");
});

test("without a microphone the voices still work", async () => {
  lead.onProblem("microphone");
  expect(session.getState()).toMatchObject({
    isOn: true,
    isListening: false,
    problem: "microphone",
  });
  session.agentSaid(ines);
  await vi.advanceTimersByTimeAsync(1_100);
  expect(log.at(-1)).toBe("heard 7");
});

test("turning voice off stops everything", async () => {
  session.agentSaid(leo);
  await vi.advanceTimersByTimeAsync(500);
  session.turnOff();
  session.agentSaid(ines);
  await vi.advanceTimersByTimeAsync(5_000);
  expect(played).toEqual(["leo: One moment."]);
  expect(log).toEqual(["heard 5", "mic off", "heard null"]);
  expect(session.getState().isOn).toBe(false);
});
