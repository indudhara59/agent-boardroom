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
    client_id: clientId,
    created_at: "2026-12-24T19:00:00Z",
  };
}

function run(...actions: MeetingAction[]) {
  return actions.reduce(meetingReducer, initialMeetingState);
}

function welcome(...messages: Message[]): MeetingAction {
  return { type: "welcome", meeting, messages, thinking: [] };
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
    pending: { clientId, text: "Hello" },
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
    pending: { clientId: "a", text: "Again" },
  });
  expect(next.problem).toBeNull();
});

test("an ended meeting is marked as ended", () => {
  expect(run(welcome(), { type: "ended" }).meeting?.status).toBe("ended");
});
