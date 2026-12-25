import { useImperativeHandle, useRef, useState, type RefObject } from "react";
import { flushSync } from "react-dom";
import type { Decision } from "@/lib/discussion";
import type { DocumentKind } from "@/lib/documents";
import type { MeetingState, SayMode } from "@/lib/meeting-state";
import { openTasks } from "@/lib/tasks";
import { Chat, type ComposerHandle } from "./chat";
import { DocumentList } from "./document-list";
import { TaskBoard } from "./task-board";

const ignore = () => undefined;

export function SidePanel({
  state,
  composerRef,
  onSay = ignore,
  onDecide = ignore,
  onCancelTask = ignore,
  onRetryTasks = ignore,
  onWriteDocument,
  onRetryDocument = ignore,
}: {
  state: MeetingState;
  /** What the lead of a live meeting can do. A recording has none of it. */
  composerRef?: RefObject<ComposerHandle | null>;
  onSay?: (text: string, mode: SayMode) => void;
  onDecide?: (id: number, decision: Decision, note: string) => void;
  onCancelTask?: (id: number) => void;
  onRetryTasks?: () => void;
  onWriteDocument?: (kind: DocumentKind) => void;
  onRetryDocument?: (id: number) => void;
}) {
  const [tab, setTab] = useState<"chat" | "tasks" | "documents">("chat");
  const [openTaskId, setOpenTaskId] = useState<number | null>(null);
  const chatRef = useRef<ComposerHandle>(null);
  useImperativeHandle(composerRef, () => ({
    address(name) {
      // The message field has to be visible before it can get the focus.
      flushSync(() => setTab("chat"));
      chatRef.current?.address(name);
    },
  }));
  const openCount = openTasks(state.tasks).length;

  function showTask(id: number) {
    setOpenTaskId(id);
    setTab("tasks");
  }

  const tabs = [
    { id: "chat", label: "Conversation" },
    { id: "tasks", label: openCount > 0 ? `Tasks (${openCount})` : "Tasks" },
    { id: "documents", label: "Documents" },
  ] as const;

  return (
    <div className="flex min-h-0 flex-1 flex-col border-line lg:max-w-md lg:border-l">
      <div className="flex shrink-0 gap-1 border-b border-line px-3">
        {tabs.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            aria-pressed={tab === id}
            onClick={() => setTab(id)}
            className={`-mb-px cursor-pointer border-b-2 px-2 py-2.5 text-sm ${
              tab === id
                ? "border-signal"
                : "border-transparent text-muted hover:text-paper"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {/* The conversation stays mounted, so a draft and the position are kept. */}
      <Chat
        state={state}
        isVisible={tab === "chat"}
        onSay={onSay}
        onDecide={onDecide}
        onShowTask={showTask}
        composerRef={chatRef}
      />
      {tab === "tasks" && (
        <TaskBoard
          tasks={state.tasks}
          openTaskId={openTaskId}
          canChange={
            state.connection === "live" && state.meeting?.status === "active"
          }
          onOpen={setOpenTaskId}
          onCancel={onCancelTask}
          onRetry={onRetryTasks}
        />
      )}
      {tab === "documents" && (
        <DocumentList
          documents={state.documents}
          isLive={state.connection === "live"}
          onWrite={onWriteDocument}
          onRetry={onRetryDocument}
        />
      )}
    </div>
  );
}
