"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import type { ServerEvent } from "./meeting-state";
import { LEAD_ID } from "./team";
import { initialVoiceState, VoiceSession } from "./voice/session";

type MeetingConnection = {
  say: (text: string) => void;
  reportHeard: (messageId: number | null) => void;
  subscribe: (listener: (event: ServerEvent) => void) => () => void;
};

/** Connects a spoken session to the meeting. */
export function useVoice({ say, reportHeard, subscribe }: MeetingConnection) {
  const [session] = useState(() => new VoiceSession({ say, reportHeard }));
  const state = useSyncExternalStore(
    session.subscribe,
    session.getState,
    () => initialVoiceState,
  );

  useEffect(() => {
    const unsubscribe = subscribe((event) => {
      if (event.type === "welcome") {
        session.joined(event.messages.at(-1)?.id ?? 0);
      } else if (event.type === "message" && event.message.sender !== LEAD_ID) {
        const { id, sender, content } = event.message;
        session.agentSaid({ messageId: id, agentId: sender, text: content });
      } else if (event.type === "ended") {
        session.turnOff();
      }
    });
    return () => {
      unsubscribe();
      session.turnOff();
    };
  }, [session, subscribe]);

  return { voice: state, session };
}
