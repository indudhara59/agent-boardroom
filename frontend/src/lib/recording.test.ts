import { expect, test } from "vitest";
import type { Message } from "./meeting-state";
import { readingTime, stateAt, type Recording } from "./recording";

const time = (minute: number) =>
  `2026-12-25T10:${String(minute).padStart(2, "0")}:00Z`;

function message(id: number, sender: string, extra: Partial<Message> = {}) {
  return {
    id,
    sender,
    content: `message ${id}`,
    phase: null,
    task_id: null,
    client_id: null,
    created_at: time(id),
    ...extra,
  };
}

const recording: Recording = {
  meeting: {
    id: "m",
    title: "Plan",
    status: "ended",
    created_at: time(0),
    ended_at: time(30),
  },
  messages: [
    message(1, "lead"),
    message(2, "architect", { phase: "how" }),
    message(3, "project_manager", { phase: "summary" }),
    message(4, "lead", { content: "My decision: we go ahead with “Map”." }),
    message(6, "project_manager"),
    message(7, "researcher", { task_id: 1 }),
    message(9, "project_manager"),
  ],
  discussions: [
    {
      id: 1,
      topic: "Map",
      status: "finished",
      next_turn: 8,
      total_turns: 8,
      first_message_id: 1,
      outcome_message_id: 3,
      outcome: {
        how: [],
        drawbacks: [],
        effects: [],
        future: [],
        disagreements: [],
        verdict: "yes",
        recommendation: "Do it",
        next_step: "Start",
      },
      decision: "approved",
      decision_note: null,
    },
  ],
  tasks: [1, 2].map((id) => ({
    id,
    agent_id: "researcher",
    title: `Task ${id}`,
    instructions: "",
    status: "done" as const,
    result: "Result",
    sources: [],
    created_at: time(5),
  })),
  documents: [
    {
      id: 1,
      kind: "report",
      status: "done",
      title: "Report",
      details: [],
      content: "Text",
      sources: [],
      created_at: time(7),
    },
  ],
};

test("a discussion runs, gets its outcome and then the decision", () => {
  const at = (count: number) => stateAt(recording, count).discussions[0];
  expect(at(1)).toMatchObject({ status: "running", next_turn: 0 });
  expect(at(2)).toMatchObject({ status: "running", next_turn: 1 });
  expect(at(2).outcome).toBeNull();
  expect(at(3)).toMatchObject({ status: "finished", decision: null });
  expect(at(4).decision).toBe("approved");
});

test("tasks appear, are worked on in order and show no result too early", () => {
  const at = (count: number) =>
    stateAt(recording, count).tasks.map(({ status, result }) => [
      status,
      result,
    ]);
  expect(at(4)).toEqual([]);
  expect(at(5)).toEqual([
    ["working", null],
    ["waiting", null],
  ]);
  expect(at(6)).toEqual([
    ["done", "Result"],
    ["working", null],
  ]);
  expect(at(7)).toEqual([
    ["done", "Result"],
    ["done", "Result"],
  ]);
});

test("a document is being written until it is announced", () => {
  const at = (count: number) => stateAt(recording, count).documents;
  expect(at(5)).toEqual([]);
  expect(at(6)[0].status).toBe("writing");
  expect(at(7)[0].status).toBe("done");
});

test("nobody can change anything in a recording", () => {
  const state = stateAt(recording, 2);
  expect(state.connection).toBe("replay");
  expect(state.meeting?.status).toBe("ended");
  expect(state.messages).toHaveLength(2);
});

test("longer messages stay longer, within limits", () => {
  expect(readingTime("Hi")).toBe(1_500);
  expect(readingTime("x".repeat(100))).toBe(5_000);
  expect(readingTime("x".repeat(5_000))).toBe(12_000);
});
