import type { Meeting } from "./api";
import type { Discussion } from "./discussion";
import type { WrittenDocument } from "./documents";
import {
  initialMeetingState,
  type MeetingState,
  type Message,
} from "./meeting-state";
import { LEAD_ID } from "./team";
import type { Task } from "./tasks";

type Timed<T> = T & { created_at: string };

/** Created by `python -m app.export` in the backend. */
export type Recording = {
  meeting: Meeting;
  messages: Message[];
  discussions: Discussion[];
  tasks: Timed<Task>[];
  documents: Timed<WrittenDocument>[];
};

/** What the room looked like after the first `count` messages. */
export function stateAt(recording: Recording, count: number): MeetingState {
  const messages = recording.messages.slice(0, count);
  const isOver = count >= recording.messages.length;
  const now = messages.at(-1)?.created_at ?? "";
  // Work that nobody reported before the end is only shown as finished at the end.
  const isVisible = ({ created_at }: { created_at: string }) =>
    isOver || Date.parse(created_at) <= Date.parse(now);

  return {
    ...initialMeetingState,
    connection: "replay",
    // "ended" also hides everything that only the lead of a live meeting can do.
    meeting: { ...recording.meeting, status: "ended" },
    messages,
    discussions: recording.discussions
      .filter(({ first_message_id }) =>
        messages.some(({ id }) => id === first_message_id),
      )
      .map((discussion) => discussionAt(discussion, recording, messages)),
    tasks: tasksAt(recording.tasks.filter(isVisible), messages, isOver),
    documents: recording.documents
      .filter(isVisible)
      .map((document) =>
        isOver || isAnnounced(document, messages)
          ? document
          : { ...document, status: "writing" as const },
      ),
  };
}

function discussionAt(
  discussion: Discussion,
  recording: Recording,
  shown: Message[],
): Discussion {
  const nextStart =
    recording.discussions.find(({ id }) => id > discussion.id)
      ?.first_message_id ?? Infinity;
  const isTurn = ({ id, phase }: Message) =>
    phase !== null &&
    phase !== "summary" &&
    id > discussion.first_message_id &&
    id < nextStart;
  const turns = shown.filter(isTurn).length;
  const outcomeId = discussion.outcome_message_id;

  if (outcomeId !== null && shown.some(({ id }) => id === outcomeId)) {
    const isDecided = shown.some(
      ({ id, sender, content }) =>
        id > outcomeId &&
        sender === LEAD_ID &&
        content.startsWith("My decision:") &&
        content.includes(discussion.topic),
    );
    return isDecided
      ? discussion
      : { ...discussion, decision: null, decision_note: null };
  }
  const wasStopped =
    discussion.status !== "finished" &&
    turns === recording.messages.filter(isTurn).length;
  return {
    ...discussion,
    status: wasStopped ? "stopped" : "running",
    next_turn: turns,
    outcome: null,
    decision: null,
    decision_note: null,
  };
}

function tasksAt(tasks: Task[], shown: Message[], isOver: boolean): Task[] {
  if (isOver) return tasks;
  const reported = new Set(shown.map(({ task_id }) => task_id));
  const current = tasks.find(({ id }) => !reported.has(id));
  return tasks.map((task) => {
    if (reported.has(task.id)) return task;
    const status = task === current ? "working" : "waiting";
    return { ...task, status, result: null, sources: [] };
  });
}

function isAnnounced(document: Timed<WrittenDocument>, shown: Message[]) {
  return shown.some(
    ({ sender, phase, task_id, created_at }) =>
      sender === "project_manager" &&
      phase === null &&
      task_id === null &&
      Date.parse(created_at) > Date.parse(document.created_at),
  );
}

/** Long enough to read the message without hurry. */
export function readingTime(text: string): number {
  return Math.min(Math.max(1_500, text.length * 50), 12_000);
}
