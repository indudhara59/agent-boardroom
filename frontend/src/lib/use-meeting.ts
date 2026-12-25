"use client";

import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { loadAccessCode } from "./access-code";
import { liveMeetingUrl } from "./api";
import type { Decision } from "./discussion";
import type { DocumentKind } from "./documents";
import {
  initialMeetingState,
  meetingReducer,
  type PendingMessage,
  type SayMode,
  type ServerEvent,
} from "./meeting-state";

const CLOSE_ACCESS_DENIED = 4401;
const CLOSE_NOT_FOUND = 4404;
const MAX_RETRY_DELAY_MS = 10_000;

type EventListener = (event: ServerEvent) => void;

export function useMeeting(meetingId: string) {
  const [state, dispatch] = useReducer(meetingReducer, initialMeetingState);
  const [attempt, setAttempt] = useState(0);
  const socketRef = useRef<WebSocket | null>(null);
  const pendingRef = useRef<PendingMessage[]>([]);
  const [subscribers] = useState(() => new Set<EventListener>());

  useEffect(() => {
    pendingRef.current = state.pending;
  }, [state.pending]);

  useEffect(() => {
    let isStopped = false;
    let failures = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let current: WebSocket | undefined;

    function connect() {
      const socket = new WebSocket(liveMeetingUrl(meetingId));
      current = socket;

      socket.onopen = () => {
        socket.send(
          JSON.stringify({
            type: "join",
            access_code: loadAccessCode(),
            time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
          }),
        );
      };
      socket.onmessage = (raw) => {
        if (isStopped) return;
        const event = JSON.parse(raw.data as string) as ServerEvent;
        dispatch(event);
        if (event.type === "welcome") {
          failures = 0;
          socketRef.current = socket;
          // The server ignores repeats, so sending unconfirmed messages again is safe.
          if (event.meeting.status === "active") {
            pendingRef.current.forEach((item) => sendMessage(socket, item));
          }
        }
        subscribers.forEach((listener) => listener(event));
      };
      socket.onclose = ({ code }) => {
        if (isStopped) return;
        socketRef.current = null;
        if (code === CLOSE_ACCESS_DENIED || code === CLOSE_NOT_FOUND) {
          dispatch({
            type: "connection",
            connection:
              code === CLOSE_NOT_FOUND ? "not_found" : "access_denied",
          });
          return;
        }
        dispatch({ type: "connection", connection: "reconnecting" });
        const delay = Math.min(1_000 * 2 ** failures, MAX_RETRY_DELAY_MS);
        failures += 1;
        timer = setTimeout(connect, delay);
      };
    }

    connect();
    return () => {
      isStopped = true;
      clearTimeout(timer);
      socketRef.current = null;
      current?.close();
    };
  }, [meetingId, attempt, subscribers]);

  /** For everything that has to react to each single event. */
  const subscribe = useCallback(
    (listener: EventListener) => {
      subscribers.add(listener);
      return () => {
        subscribers.delete(listener);
      };
    },
    [subscribers],
  );

  const reportHeard = useCallback((messageId: number | null) => {
    send(socketRef.current, { type: "listening", heard_up_to: messageId });
  }, []);

  const say = useCallback((text: string, mode: SayMode = "talk") => {
    const pending = { clientId: crypto.randomUUID(), text, mode };
    dispatch({ type: "say", pending });
    if (socketRef.current) sendMessage(socketRef.current, pending);
  }, []);

  const stopDiscussion = useCallback((id: number) => {
    send(socketRef.current, { type: "stop_discussion", discussion_id: id });
  }, []);

  const continueDiscussion = useCallback((id: number) => {
    send(socketRef.current, { type: "continue_discussion", discussion_id: id });
  }, []);

  const decide = useCallback((id: number, decision: Decision, note: string) => {
    send(socketRef.current, {
      type: "decide",
      discussion_id: id,
      decision,
      note,
    });
  }, []);

  const cancelTask = useCallback((id: number) => {
    send(socketRef.current, { type: "cancel_task", task_id: id });
  }, []);

  const retryTasks = useCallback(() => {
    send(socketRef.current, { type: "retry_tasks" });
  }, []);

  const writeDocument = useCallback((kind: DocumentKind) => {
    send(socketRef.current, { type: "write_document", kind });
  }, []);

  const retryDocument = useCallback((id: number) => {
    send(socketRef.current, { type: "retry_document", document_id: id });
  }, []);

  /** Tries again, for example after an access code was entered. */
  const reconnect = useCallback(() => {
    dispatch({ type: "connection", connection: "connecting" });
    setAttempt((value) => value + 1);
  }, []);

  return {
    state,
    subscribe,
    say,
    reportHeard,
    stopDiscussion,
    continueDiscussion,
    decide,
    cancelTask,
    retryTasks,
    writeDocument,
    retryDocument,
    reconnect,
  };
}

function sendMessage(
  socket: WebSocket,
  { clientId, text, mode }: PendingMessage,
) {
  send(socket, { type: "say", client_id: clientId, text, mode });
}

function send(socket: WebSocket | null, event: object) {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(event));
}
