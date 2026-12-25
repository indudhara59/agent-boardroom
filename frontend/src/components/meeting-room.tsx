"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { loadAccessCode, saveAccessCode } from "@/lib/access-code";
import { endMeeting, type Meeting } from "@/lib/api";
import { unfinishedDiscussion } from "@/lib/discussion";
import type { Connection, SayMode } from "@/lib/meeting-state";
import { LEAD_ID } from "@/lib/team";
import { useMeeting } from "@/lib/use-meeting";
import { useVoice } from "@/lib/use-voice";
import type { ComposerHandle } from "./chat";
import { DiscussionBar } from "./discussion-bar";
import { SidePanel } from "./side-panel";
import { TeamTiles } from "./team-tiles";
import { VoiceBar } from "./voice-bar";

export function MeetingRoom({ meetingId }: { meetingId: string }) {
  const connectionToMeeting = useMeeting(meetingId);
  const {
    state,
    continueDiscussion,
    decide,
    cancelTask,
    retryTasks,
    writeDocument,
    retryDocument,
    reconnect,
  } = connectionToMeeting;
  const { voice, session } = useVoice(connectionToMeeting);
  const { connection, meeting, thinking } = state;
  const discussion = unfinishedDiscussion(state.discussions);
  const composerRef = useRef<ComposerHandle>(null);

  // Whatever the lead does by hand also ends what is being read aloud.
  function say(text: string, mode: SayMode) {
    connectionToMeeting.say(text, mode);
    session.moveOn();
  }
  function stopDiscussion(id: number) {
    connectionToMeeting.stopDiscussion(id);
    session.moveOn();
  }

  if (connection === "not_found") {
    return (
      <Notice title="Meeting not found">
        <p className="text-muted">
          The link may be incomplete, or the meeting was deleted.
        </p>
        <Link href="/" className="button-primary self-start">
          Back to the start page
        </Link>
      </Notice>
    );
  }
  if (connection === "access_denied") {
    return <AccessCodeForm onSubmit={reconnect} />;
  }

  return (
    <main className="flex h-dvh flex-col">
      <TopBar meeting={meeting} connection={connection} />
      {discussion && (
        <DiscussionBar
          discussion={discussion}
          isLive={connection === "live"}
          onStop={() => stopDiscussion(discussion.id)}
          onContinue={() => continueDiscussion(discussion.id)}
        />
      )}
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <div className="flex shrink-0 flex-col lg:min-h-0 lg:flex-1">
          <TeamTiles
            thinking={thinking}
            speakingId={
              voice.leadWords !== "" ? LEAD_ID : voice.speakingAgentId
            }
            tasks={state.tasks}
            onSelect={
              meeting?.status === "active"
                ? (name) => composerRef.current?.address(name)
                : undefined
            }
          />
          {meeting?.status === "active" && (
            <VoiceBar voice={voice} session={session} />
          )}
        </div>
        <SidePanel
          state={state}
          composerRef={composerRef}
          onSay={say}
          onDecide={decide}
          onCancelTask={cancelTask}
          onRetryTasks={retryTasks}
          onWriteDocument={writeDocument}
          onRetryDocument={retryDocument}
        />
      </div>
    </main>
  );
}

const CONNECTION_LABELS: Partial<Record<Connection, string>> = {
  connecting: "Connecting…",
  reconnecting: "Connection lost. Reconnecting…",
};

function TopBar({
  meeting,
  connection,
}: {
  meeting: Meeting | null;
  connection: Connection;
}) {
  const [isEnding, setIsEnding] = useState(false);
  const [hasFailed, setHasFailed] = useState(false);

  async function end() {
    if (!meeting || !window.confirm("End this meeting for everyone?")) return;
    setIsEnding(true);
    setHasFailed(false);
    try {
      // The room is updated by the "ended" event that follows.
      await endMeeting(meeting.id, loadAccessCode());
    } catch {
      setHasFailed(true);
    } finally {
      setIsEnding(false);
    }
  }

  const status = hasFailed
    ? "The meeting could not be ended. Please try again."
    : CONNECTION_LABELS[connection];

  return (
    <header className="flex items-center gap-4 border-b border-line px-4 py-3">
      <div className="min-w-0 flex-1">
        <h1 className="truncate font-semibold">
          {meeting?.title ?? "Meeting"}
        </h1>
        <p role="status" className="text-sm text-muted">
          {status ??
            (meeting?.status === "ended"
              ? "This meeting has ended"
              : meeting && <Duration since={meeting.created_at} />)}
        </p>
      </div>
      {meeting?.status === "active" ? (
        <button
          type="button"
          onClick={end}
          disabled={isEnding}
          className="button-danger"
        >
          End meeting
        </button>
      ) : (
        <Link href="/" className="button-quiet">
          Leave
        </Link>
      )}
    </header>
  );
}

function Duration({ since }: { since: string }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1_000);
    return () => clearInterval(timer);
  }, []);

  const seconds = Math.max(0, Math.floor((now - Date.parse(since)) / 1_000));
  const parts = [Math.floor(seconds / 60) % 60, seconds % 60];
  const hours = Math.floor(seconds / 3_600);
  if (hours > 0) parts.unshift(hours);
  return (
    // A clock that changes every second would be read out constantly.
    <span aria-hidden className="tabular-nums">
      {parts.map((part) => String(part).padStart(2, "0")).join(":")}
    </span>
  );
}

function AccessCodeForm({ onSubmit }: { onSubmit: () => void }) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    saveAccessCode(String(form.get("code")).trim());
    onSubmit();
  }

  return (
    <Notice title="Enter the access code">
      <form onSubmit={submit} className="flex flex-col gap-4">
        <label>
          <span className="text-sm text-muted">
            This meeting needs a valid access code.
          </span>
          <input
            name="code"
            type="password"
            autoComplete="off"
            required
            autoFocus
            className="field mt-1.5"
          />
        </label>
        <button type="submit" className="button-primary self-start">
          Join meeting
        </button>
      </form>
    </Notice>
  );
}

function Notice({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center gap-5 px-6">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {children}
    </main>
  );
}
