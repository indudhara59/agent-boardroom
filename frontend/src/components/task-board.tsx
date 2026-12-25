import { useEffect, useRef } from "react";
import { siteName, type Task } from "@/lib/tasks";
import { findMember } from "@/lib/team";
import { Avatar } from "./avatar";
import { RichText } from "./rich-text";

const STATUS: Record<Task["status"], { label: string; color: string }> = {
  waiting: { label: "Waiting", color: "text-muted" },
  working: { label: "Working on it", color: "text-signal" },
  done: { label: "Done", color: "text-good" },
  failed: { label: "Interrupted", color: "text-bad" },
  cancelled: { label: "Cancelled", color: "text-muted" },
};

export function TaskBoard({
  tasks,
  openTaskId,
  canChange,
  onOpen,
  onCancel,
  onRetry,
}: {
  tasks: Task[];
  openTaskId: number | null;
  canChange: boolean;
  onOpen: (id: number | null) => void;
  onCancel: (id: number) => void;
  onRetry: () => void;
}) {
  const openRef = useRef<HTMLLIElement>(null);
  useEffect(() => {
    openRef.current?.scrollIntoView({ block: "start" });
  }, [openTaskId]);

  if (tasks.length === 0) {
    return (
      <p className="m-auto max-w-xs p-4 text-center text-muted">
        No tasks yet. Write what you need and press “Give task”, or say
        “Research” followed by a topic.
      </p>
    );
  }

  const hasFailed = tasks.some(({ status }) => status === "failed");
  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4">
      {hasFailed && canChange && (
        <div className="mb-4 flex items-center gap-3">
          <p className="flex-1 text-sm">
            Work was interrupted, for example by the limit of the AI model.
          </p>
          <button
            type="button"
            onClick={onRetry}
            className="button-primary button-small"
          >
            Try again
          </button>
        </div>
      )}
      <ul className="divide-y divide-line">
        {tasks.map((task) => (
          <li
            key={task.id}
            ref={task.id === openTaskId ? openRef : undefined}
            className="scroll-mt-4 py-4 first:pt-0"
          >
            <TaskEntry
              task={task}
              isOpen={task.id === openTaskId}
              canChange={canChange}
              onToggle={() => onOpen(task.id === openTaskId ? null : task.id)}
              onCancel={() => onCancel(task.id)}
            />
          </li>
        ))}
      </ul>
    </div>
  );
}

function TaskEntry({
  task,
  isOpen,
  canChange,
  onToggle,
  onCancel,
}: {
  task: Task;
  isOpen: boolean;
  canChange: boolean;
  onToggle: () => void;
  onCancel: () => void;
}) {
  const member = findMember(task.agent_id);
  const name = member?.name ?? task.agent_id;
  const { label, color } = STATUS[task.status];
  const isUnfinished = task.status !== "done" && task.status !== "cancelled";

  return (
    <article className="flex gap-3">
      <Avatar name={name} color={member?.color ?? "#a9bcb4"} />
      <div className="min-w-0 flex-1">
        <h3 className="font-medium wrap-anywhere">{task.title}</h3>
        <p className="mt-0.5 text-sm text-muted">
          {name}, <span className={color}>{label}</span>
        </p>
        <div className="mt-2 flex gap-4 text-sm">
          <button
            type="button"
            onClick={onToggle}
            aria-expanded={isOpen}
            className="cursor-pointer underline underline-offset-4 hover:text-signal"
          >
            {isOpen ? "Close" : task.result ? "Read result" : "Show details"}
          </button>
          {isUnfinished && canChange && (
            <button
              type="button"
              onClick={onCancel}
              className="cursor-pointer text-muted underline underline-offset-4 hover:text-paper"
            >
              Cancel task
            </button>
          )}
        </div>
        {isOpen && <TaskDetails task={task} />}
      </div>
    </article>
  );
}

function TaskDetails({ task }: { task: Task }) {
  if (task.result === null) {
    return (
      <p className="mt-3 leading-relaxed wrap-anywhere whitespace-pre-wrap text-muted">
        {task.instructions}
      </p>
    );
  }
  return (
    <div className="mt-4 flex flex-col gap-4">
      <RichText text={task.result} sources={task.sources} />
      {task.sources.length > 0 ? (
        <div>
          <h4 className="text-sm text-muted">Sources</h4>
          <ol className="mt-1 flex list-decimal flex-col gap-1.5 pl-5 text-sm">
            {task.sources.map(({ title, url }) => (
              <li key={url} className="wrap-anywhere">
                <a
                  href={url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline underline-offset-4 hover:text-signal"
                >
                  {title}
                </a>{" "}
                <span className="text-muted">{siteName(url)}</span>
              </li>
            ))}
          </ol>
        </div>
      ) : (
        <p className="text-sm text-signal">
          No web sources. Check important facts before you use them.
        </p>
      )}
    </div>
  );
}
