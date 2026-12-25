"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { loadAccessCode, saveAccessCode } from "@/lib/access-code";
import { endMeeting, type Meeting } from "@/lib/api";
import { unfinishedDiscussion } from "@/lib/discussion";
import type { Connection, SayMode } from "@/lib/meeting-state";
import { TEAM } from "@/lib/team";
import { useMeeting } from "@/lib/use-meeting";
import { useVoice } from "@/lib/use-voice";
import { Avatar } from "./avatar";
import type { ComposerHandle } from "./chat";
import { DiscussionBar } from "./discussion-bar";
import { SidePanel } from "./side-panel";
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
          <ul className="grid grid-cols-7 gap-1.5 p-3 lg:min-h-0 lg:flex-1 lg:auto-rows-fr lg:grid-cols-3 lg:gap-3 lg:p-4">
            {TEAM.map((member) => (
              <Tile
                key={member.id}
                name={member.name}
                role={member.role}
                color={member.color}
                isThinking={thinking.includes(member.id)}
                isWorking={state.tasks.some(
                  ({ agent_id, status }) =>
                    agent_id === member.id && status === "working",
                )}
                isSpeaking={voice.speakingAgentId === member.id}
                onSelect={
                  meeting?.status === "active"
                    ? () => composerRef.current?.address(member.name)
                    : undefined
                }
              />
            ))}
            <Tile
              name="You"
              role="Team lead"
              color="#f3efe4"
              isWide
              isSpeaking={voice.leadWords !== ""}
            />
          </ul>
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

function Tile({
  name,
  role,
  color,
  isThinking = false,
  isWorking = false,
  isSpeaking = false,
  isWide = false,
  onSelect,
}: {
  name: string;
  role: string;
  color: string;
  isThinking?: boolean;
  isWorking?: boolean;
  isSpeaking?: boolean;
  isWide?: boolean;
  onSelect?: () => void;
}) {
  return (
    <li
      className={`relative flex min-w-0 flex-col items-center justify-center gap-1.5 rounded-lg bg-panel px-1 py-2 text-center lg:gap-3 lg:p-4 ${
        isWide ? "lg:col-span-3" : ""
      } ${isSpeaking ? "outline-2 outline-good" : isThinking ? "outline-2 outline-signal" : ""}`}
    >
      <Avatar
        name={name}
        color={color}
        className={`size-8 text-sm lg:size-16 lg:text-2xl ${
          isThinking ? "motion-safe:animate-pulse" : ""
        }`}
      />
      <div className="w-full min-w-0">
        <p className="truncate text-xs font-medium lg:text-base">{name}</p>
        <p className="hidden truncate text-sm text-muted lg:block">
          {isSpeaking
            ? "Speaking…"
            : isThinking
              ? "Thinking…"
              : isWorking
                ? "Working on a task…"
                : role}
        </p>
      </div>
      {onSelect && (
        // Covers the whole tile, so it can be tapped anywhere.
        <button
          type="button"
          onClick={onSelect}
          aria-label={`Talk to ${name}`}
          title={`Talk to ${name}`}
          className="absolute inset-0 cursor-pointer rounded-lg border border-transparent hover:border-muted"
        />
      )}
    </li>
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
