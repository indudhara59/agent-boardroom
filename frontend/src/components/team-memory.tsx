"use client";

import { useEffect, useState } from "react";
import { loadAccessCode } from "@/lib/access-code";
import { deleteMemory, listMemories, type Memory } from "@/lib/api";
import { findMember } from "@/lib/team";

export function TeamMemory() {
  const [memories, setMemories] = useState<Memory[]>([]);
  const [hasFailed, setHasFailed] = useState(false);

  useEffect(() => {
    let isCurrent = true;
    listMemories(loadAccessCode())
      .then((loaded) => isCurrent && setMemories(loaded))
      // Without an access code there is nothing to show yet.
      .catch(() => undefined);
    return () => {
      isCurrent = false;
    };
  }, []);

  async function forget(id: number) {
    setHasFailed(false);
    try {
      await deleteMemory(id, loadAccessCode());
      setMemories((current) => current.filter((memory) => memory.id !== id));
    } catch {
      setHasFailed(true);
    }
  }

  if (memories.length === 0) return null;

  return (
    <section aria-labelledby="memory-heading">
      <h2 id="memory-heading" className="text-xl font-semibold">
        What your team remembers
      </h2>
      <p className="mt-2 text-muted">
        Notes from earlier meetings. Your agents read them in every new meeting.
      </p>
      <ul className="mt-3 max-h-96 divide-y divide-line overflow-y-auto">
        {memories.map(({ id, agent_id, content }) => (
          <li key={id} className="flex items-start gap-6 py-3">
            <div className="min-w-0 flex-1">
              <p className="leading-relaxed wrap-anywhere">{content}</p>
              <p className="text-sm text-muted">
                {agent_id
                  ? `Only ${findMember(agent_id)?.name ?? agent_id}`
                  : "Whole team"}
              </p>
            </div>
            <button
              type="button"
              onClick={() => forget(id)}
              aria-label={`Forget: ${content}`}
              className="cursor-pointer text-sm text-muted underline underline-offset-4 hover:text-paper"
            >
              Forget
            </button>
          </li>
        ))}
      </ul>
      {hasFailed && (
        <p role="alert" className="mt-3 text-bad">
          The note could not be deleted. Please try again.
        </p>
      )}
    </section>
  );
}
