import { expect, test } from "vitest";
import {
  initialMeetingState,
  meetingReducer,
  type MeetingAction,
  type Message,
} from "./meeting-state";

const meeting = {
  id: "m1",
  title: "Plan",
  status: "active" as const,
  created_at: "2026-12-24T19:00:00Z",
  ended_at: null,
};

function message(id: number, clientId: string | null = null): Message {
  return {
    id,
    sender: clientId ? "lead" : "project_manager",
    content: `message ${id}`,
    phase: null,
    task_id: null,
    client_id: clientId,
    created_at: "2026-12-24T19:00:00Z",
  };
}

function run(...actions: MeetingAction[]) {
  return actions.reduce(meetingReducer, initialMeetingState);
}

function welcome(...messages: Message[]): MeetingAction {
  return {
    type: "welcome",
    meeting,
    messages,
    discussions: [],
    tasks: [],
    documents: [],
    thinking: [],
  };
}

test("messages from a reconnect are merged without duplicates and in order", () => {
  const state = run(
    welcome(message(1)),
    { type: "message", message: message(3) },
    welcome(message(1), message(2), message(3)),
  );
  expect(state.messages.map((m) => m.id)).toEqual([1, 2, 3]);
});

test("a pending message disappears once the server confirms it", () => {
  const say = (clientId: string): MeetingAction => ({
    type: "say",
    pending: { clientId, text: "Hello", mode: "talk" },
  });
  const state = run(welcome(), say("a"), say("b"), {
    type: "message",
    message: message(1, "a"),
  });
  expect(state.pending.map((p) => p.clientId)).toEqual(["b"]);

  const reconnected = meetingReducer(state, welcome(message(2, "b")));
  expect(reconnected.pending).toEqual([]);
});

test("losing the connection clears the thinking agents but keeps the conversation", () => {
  const state = run(
    welcome(message(1)),
    { type: "thinking", agent_ids: ["project_manager"] },
    { type: "connection", connection: "reconnecting" },
  );
  expect(state.thinking).toEqual([]);
  expect(state.messages).toHaveLength(1);
});

test("a problem is shown until the next message is sent", () => {
  const state = run(welcome(), {
    type: "problem",
    code: "model_unavailable",
    retry_after_seconds: 12,
  });
  expect(state.problem?.retryAfterSeconds).toBe(12);
  const next = meetingReducer(state, {
    type: "say",
    pending: { clientId: "a", text: "Again", mode: "talk" },
  });
  expect(next.problem).toBeNull();
});

test("a changed discussion replaces the old state and ends with the meeting", () => {
  const discussion = {
    id: 1,
    topic: "Parking",
    status: "running" as const,
    next_turn: 0,
    total_turns: 8,
    first_message_id: 1,
    outcome_message_id: null,
    outcome: null,
    decision: null,
    decision_note: null,
  };
  const state = run(
    welcome(),
    { type: "discussion", discussion },
    { type: "discussion", discussion: { ...discussion, next_turn: 1 } },
  );
  expect(state.discussions).toEqual([{ ...discussion, next_turn: 1 }]);
  const ended = meetingReducer(state, { type: "ended" });
  expect(ended.discussions[0].status).toBe("stopped");
});

test("task changes are merged, and open tasks end with the meeting", () => {
  const task = {
    id: 1,
    agent_id: "researcher",
    title: "Look it up",
    instructions: "",
    status: "waiting" as const,
    result: null,
    sources: [],
  };
  const state = run(
    welcome(),
    { type: "task", task: { ...task, id: 2 } },
    { type: "task", task },
    { type: "task", task: { ...task, status: "done" } },
    { type: "ended" },
  );
  expect(state.tasks.map(({ id, status }) => [id, status])).toEqual([
    [1, "done"],
    [2, "cancelled"],
  ]);
});

test("an ended meeting is marked as ended", () => {
  expect(run(welcome(), { type: "ended" }).meeting?.status).toBe("ended");
});
