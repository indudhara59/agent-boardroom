"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { unfinishedDiscussion } from "@/lib/discussion";
import { readingTime, stateAt, type Recording } from "@/lib/recording";
import { DiscussionBar } from "./discussion-bar";
import { SidePanel } from "./side-panel";
import { TeamTiles } from "./team-tiles";

const THINKING_MS = 900;
const SPEEDS = [1, 2, 4];

/** Plays a recorded meeting message by message. Nothing here contacts the server. */
export function ReplayRoom({ recording }: { recording: Recording }) {
  const total = recording.messages.length;
  const [count, setCount] = useState(Math.min(1, total));
  const [isPlaying, setIsPlaying] = useState(true);
  const [speed, setSpeed] = useState(1);
  // After a message was read, the next speaker thinks for a moment.
  const [isThinking, setIsThinking] = useState(false);

  const isOver = count >= total;
  const current = recording.messages[count - 1];
  const next = recording.messages[count];

  useEffect(() => {
    if (!isPlaying || isOver) return;
    const wait = isThinking ? THINKING_MS : readingTime(current?.content ?? "");
    const timer = setTimeout(() => {
      if (isThinking) setCount((value) => value + 1);
      setIsThinking(!isThinking);
    }, wait / speed);
    return () => clearTimeout(timer);
  }, [isPlaying, isOver, isThinking, current, speed]);

  function show(position: number) {
    setCount(Math.min(Math.max(1, position), total));
    setIsThinking(false);
  }

  const state = stateAt(recording, count);
  const discussion = unfinishedDiscussion(state.discussions);

  return (
    <main className="flex h-dvh flex-col">
      <header className="flex items-center gap-4 border-b border-line px-4 py-3">
        <div className="min-w-0 flex-1">
          <h1 className="truncate font-semibold">{recording.meeting.title}</h1>
          <p className="text-sm text-muted">
            Recording of a real meeting with six AI agents
          </p>
        </div>
        <Link href="/" className="button-quiet">
          Leave
        </Link>
      </header>
      {discussion && <DiscussionBar discussion={discussion} isLive={false} />}
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <div className="flex shrink-0 flex-col lg:min-h-0 lg:flex-1">
          <TeamTiles
            thinking={isThinking && next ? [next.sender] : []}
            speakingId={
              isPlaying && !isOver && !isThinking
                ? (current?.sender ?? null)
                : null
            }
            tasks={state.tasks}
            leadName="Lead"
          />
          <section
            aria-label="Playback"
            className="mx-3 mb-1 flex shrink-0 items-center gap-3 rounded-lg border border-line px-4 py-3 lg:mx-4 lg:mb-4"
          >
            <button
              type="button"
              onClick={() => {
                if (isOver) show(1);
                setIsPlaying(isOver || !isPlaying);
              }}
              className="button-primary button-small w-24"
            >
              {isOver ? "Replay" : isPlaying ? "Pause" : "Play"}
            </button>
            <input
              type="range"
              min={1}
              max={total}
              value={count}
              onChange={(event) => show(event.target.valueAsNumber)}
              aria-label="Position"
              aria-valuetext={`Message ${count} of ${total}`}
              className="min-w-0 flex-1 accent-signal"
            />
            <button
              type="button"
              onClick={() =>
                setSpeed(SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length])
              }
              aria-label={`Speed ${speed}. Change speed`}
              className="button-quiet button-small w-12"
            >
              {speed}×
            </button>
          </section>
        </div>
        <SidePanel state={state} />
      </div>
    </main>
  );
}
