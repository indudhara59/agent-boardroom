import { expect, test } from "vitest";
import {
  currentPhase,
  unfinishedDiscussion,
  type Discussion,
} from "./discussion";

const discussion: Discussion = {
  id: 1,
  topic: "Parking",
  status: "running",
  next_turn: 0,
  total_turns: 8,
  first_message_id: 1,
  outcome_message_id: null,
  outcome: null,
  decision: null,
  decision_note: null,
};

test("two turns belong to each phase, and the summary follows", () => {
  const phases = [0, 1, 2, 3, 4, 5, 6, 7, 8].map((next_turn) =>
    currentPhase({ ...discussion, next_turn }),
  );
  expect(phases).toEqual([0, 0, 1, 1, 2, 2, 3, 3, 4]);
});

test("only a running or paused discussion is unfinished", () => {
  const stopped = { ...discussion, status: "stopped" as const };
  const paused = { ...discussion, id: 2, status: "paused" as const };
  expect(unfinishedDiscussion([stopped, paused])?.id).toBe(2);
  expect(unfinishedDiscussion([stopped])).toBeUndefined();
});
