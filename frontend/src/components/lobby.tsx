"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { loadAccessCode, saveAccessCode } from "@/lib/access-code";
import { ApiError, createMeeting, listMeetings, type Meeting } from "@/lib/api";
import { useReadiness } from "@/lib/use-readiness";
import { ServiceStatus } from "./service-status";
import { TeamMemory } from "./team-memory";
import { UsageToday } from "./usage-today";

export function Lobby({
  hasDemo,
  children,
}: {
  hasDemo: boolean;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const { readiness, isWaking } = useReadiness();
  const [recent, setRecent] = useState<Meeting[]>([]);
  const [isStarting, setIsStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isReady = readiness?.database === "ok";

  useEffect(() => {
    if (!isReady) return;
    let isCurrent = true;
    listMeetings(loadAccessCode())
      .then((meetings) => isCurrent && setRecent(meetings))
      // Without an access code there is no list to show yet.
      .catch(() => undefined);
    return () => {
      isCurrent = false;
    };
  }, [isReady]);

  async function start(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const title = String(form.get("title")).trim() || "Team meeting";
    const code = String(form.get("code") ?? "").trim() || loadAccessCode();
    setIsStarting(true);
    setError(null);
    try {
      const meeting = await createMeeting(title, code);
      if (code) saveAccessCode(code);
      router.push(`/meeting/${meeting.id}`);
    } catch (failure) {
      setError(
        failure instanceof ApiError && failure.status === 401
          ? "That access code is not correct."
          : "The meeting could not be started. Please try again.",
      );
      setIsStarting(false);
    }
  }

  return (
    <>
      <form onSubmit={start} className="flex max-w-2xl flex-col gap-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <label className="flex-1">
            <span className="text-sm text-muted">
              What is the meeting about?
            </span>
            <input
              name="title"
              maxLength={200}
              placeholder="Team meeting"
              className="field mt-1.5"
            />
          </label>
          {readiness?.access_code_required && (
            <label className="sm:w-48">
              <span className="text-sm text-muted">Access code</span>
              <input
                name="code"
                type="password"
                autoComplete="off"
                className="field mt-1.5"
              />
            </label>
          )}
          <button
            type="submit"
            disabled={!isReady || isStarting}
            className="button-primary"
          >
            {isStarting ? "Starting…" : "Start meeting"}
          </button>
        </div>
        {error && (
          <p role="alert" className="text-bad">
            {error}
          </p>
        )}
      </form>

      {hasDemo && (
        <p className="-mt-8 text-muted">
          No access code?{" "}
          <Link
            href="/demo"
            className="text-paper underline underline-offset-4 hover:text-signal"
          >
            Watch a recorded meeting
          </Link>
        </p>
      )}

      {recent.length > 0 && (
        <section aria-labelledby="recent-heading">
          <h2 id="recent-heading" className="text-xl font-semibold">
            Recent meetings
          </h2>
          <ul className="mt-3 divide-y divide-line">
            {recent.map((meeting) => (
              <li key={meeting.id}>
                <Link
                  href={`/meeting/${meeting.id}`}
                  className="flex items-baseline justify-between gap-6 py-3 hover:text-signal"
                >
                  <span className="min-w-0 truncate">{meeting.title}</span>
                  <span className="shrink-0 text-sm text-muted">
                    {meeting.status === "active" ? "In progress" : "Ended"},{" "}
                    {new Date(meeting.created_at).toLocaleDateString("en-GB", {
                      day: "numeric",
                      month: "short",
                    })}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {isReady && <TeamMemory />}

      {children}

      {isReady && <UsageToday />}

      <ServiceStatus readiness={readiness} isWaking={isWaking} />
    </>
  );
}
