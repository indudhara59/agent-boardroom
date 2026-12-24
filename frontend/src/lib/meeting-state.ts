import type { Meeting } from "./api";
import type { Discussion } from "./discussion";

export type Message = {
  id: number;
  sender: string;
  content: string;
  /** The part of a structured discussion that it belongs to. */
  phase: string | null;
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
      thinking: string[];
    }
  | { type: "message"; message: Message }
  | { type: "thinking"; agent_ids: string[] }
  | { type: "discussion"; discussion: Discussion }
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
  | "not_found";

/** Sent by this browser, but not yet confirmed by the server. */
export type PendingMessage = {
  clientId: string;
  text: string;
  discuss: boolean;
};

export type Problem = { code: ProblemCode; retryAfterSeconds: number | null };

export type MeetingState = {
  connection: Connection;
  meeting: Meeting | null;
  messages: Message[];
  discussions: Discussion[];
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
        thinking: action.thinking,
      };
    case "message":
      return withMessages(state, [action.message]);
    case "thinking":
      return { ...state, thinking: action.agent_ids };
    case "discussion": {
      const { discussion } = action;
      const others = state.discussions.filter(({ id }) => id !== discussion.id);
      return {
        ...state,
        discussions: [...others, discussion].sort((a, b) => a.id - b.id),
      };
    }
    case "ended":
      return {
        ...state,
        meeting: state.meeting && { ...state.meeting, status: "ended" },
        discussions: state.discussions.map((discussion) =>
          discussion.status === "finished"
            ? discussion
            : { ...discussion, status: "stopped" },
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
