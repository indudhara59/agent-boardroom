import type { Meeting } from "./api";
import type { Discussion } from "./discussion";
import type { WrittenDocument } from "./documents";
import type { Task } from "./tasks";

export type Message = {
  id: number;
  sender: string;
  content: string;
  /** The part of a structured discussion that it belongs to. */
  phase: string | null;
  /** The finished task that an agent reports with this message. */
  task_id: number | null;
  client_id: string | null;
  created_at: string;
};

export type ProblemCode = "model_unavailable" | "not_saved" | "invalid_message";

export type ServerEvent =
  | {
      type: "welcome";
      meeting: Meeting;
      messages: Message[];
      discussions: Discussion[];
      tasks: Task[];
      documents: WrittenDocument[];
      thinking: string[];
    }
  | { type: "message"; message: Message }
  | { type: "thinking"; agent_ids: string[] }
  | { type: "discussion"; discussion: Discussion }
  | { type: "task"; task: Task }
  | { type: "document"; document: WrittenDocument }
  | { type: "ended" }
  | {
      type: "problem";
      code: ProblemCode;
      retry_after_seconds: number | null;
    };

export type Connection =
  | "connecting"
  | "live"
  | "reconnecting"
  | "access_denied"
  | "not_found"
  | "replay"; // "replay" is a recording and not a live meeting

/** Sent by this browser, but not yet confirmed by the server. */
/** Whether the lead just talks, wants a discussion or gives the team work. */
export type SayMode = "talk" | "discuss" | "task";

export type PendingMessage = {
  clientId: string;
  text: string;
  mode: SayMode;
};

export type Problem = { code: ProblemCode; retryAfterSeconds: number | null };

export type MeetingState = {
  connection: Connection;
  meeting: Meeting | null;
  messages: Message[];
  discussions: Discussion[];
  tasks: Task[];
  documents: WrittenDocument[];
  pending: PendingMessage[];
  thinking: string[];
  problem: Problem | null;
};

export type MeetingAction =
  | ServerEvent
  | { type: "connection"; connection: Connection }
  | { type: "say"; pending: PendingMessage };

export const initialMeetingState: MeetingState = {
  connection: "connecting",
  meeting: null,
  messages: [],
  discussions: [],
  tasks: [],
  documents: [],
  pending: [],
  thinking: [],
  problem: null,
};

export function meetingReducer(
  state: MeetingState,
  action: MeetingAction,
): MeetingState {
  switch (action.type) {
    case "connection":
      return {
        ...state,
        connection: action.connection,
        thinking: action.connection === "live" ? state.thinking : [],
      };
    case "say":
      return {
        ...state,
        pending: [...state.pending, action.pending],
        problem: null,
      };
    case "welcome":
      return {
        ...withMessages(state, action.messages),
        connection: "live",
        meeting: action.meeting,
        discussions: action.discussions,
        tasks: action.tasks,
        documents: action.documents,
        thinking: action.thinking,
      };
    case "message":
      return withMessages(state, [action.message]);
    case "thinking":
      return { ...state, thinking: action.agent_ids };
    case "discussion":
      return {
        ...state,
        discussions: replaceById(state.discussions, action.discussion),
      };
    case "task":
      return { ...state, tasks: replaceById(state.tasks, action.task) };
    case "document":
      return {
        ...state,
        documents: replaceById(state.documents, action.document),
      };
    case "ended":
      return {
        ...state,
        meeting: state.meeting && { ...state.meeting, status: "ended" },
        discussions: state.discussions.map((discussion) =>
          discussion.status === "finished"
            ? discussion
            : { ...discussion, status: "stopped" },
        ),
        tasks: state.tasks.map((task) =>
          task.status === "done" ? task : { ...task, status: "cancelled" },
        ),
        thinking: [],
      };
    case "problem":
      return {
        ...state,
        problem: {
          code: action.code,
          retryAfterSeconds: action.retry_after_seconds,
        },
      };
  }
}

function replaceById<T extends { id: number }>(items: T[], changed: T): T[] {
  const others = items.filter(({ id }) => id !== changed.id);
  return [...others, changed].sort((a, b) => a.id - b.id);
}

/** Messages can arrive twice after a reconnect, so they are merged by id. */
function withMessages(state: MeetingState, added: Message[]): MeetingState {
  const byId = new Map(state.messages.map((message) => [message.id, message]));
  for (const message of added) byId.set(message.id, message);
  const confirmed = new Set(added.map((message) => message.client_id));
  return {
    ...state,
    messages: [...byId.values()].sort((a, b) => a.id - b.id),
    pending: state.pending.filter((item) => !confirmed.has(item.clientId)),
  };
}
