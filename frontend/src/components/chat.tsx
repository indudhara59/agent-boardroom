import {
  Fragment,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
  type Ref,
  type RefObject,
} from "react";
import { phaseTitle, type Decision, type Discussion } from "@/lib/discussion";
import type {
  MeetingState,
  Message,
  Problem,
  SayMode,
} from "@/lib/meeting-state";
import { findMember, LEAD_ID } from "@/lib/team";
import { Avatar } from "./avatar";
import { OutcomeCard } from "./outcome-card";

const MAX_MESSAGE_LENGTH = 4_000;

export function Chat({
  state,
  isVisible,
  onSay,
  onDecide,
  onShowTask,
  composerRef,
}: {
  state: MeetingState;
  isVisible: boolean;
  onSay: (text: string, mode: SayMode) => void;
  onDecide: (id: number, decision: Decision, note: string) => void;
  onShowTask: (id: number) => void;
  composerRef: RefObject<ComposerHandle | null>;
}) {
  const { meeting, messages, discussions, pending, thinking, problem } = state;
  const leadName = state.connection === "replay" ? "Lead" : "You";
  const listRef = useRef<HTMLDivElement>(null);
  const isAtEndRef = useRef(true);

  // Follow the conversation, unless the reader has scrolled up.
  useEffect(() => {
    const list = listRef.current;
    if (list && isAtEndRef.current) list.scrollTop = list.scrollHeight;
  }, [messages, discussions, pending, thinking, problem, isVisible]);

  function rememberPosition() {
    const list = listRef.current;
    if (!list) return;
    isAtEndRef.current =
      list.scrollHeight - list.scrollTop - list.clientHeight < 80;
  }

  function say(text: string, mode: SayMode) {
    isAtEndRef.current = true;
    onSay(text, mode);
  }

  const isEmpty = messages.length === 0 && pending.length === 0;
  const thinkingNames = thinking.map((id) => findMember(id)?.name ?? id);

  return (
    <section
      aria-label="Conversation"
      className={isVisible ? "flex min-h-0 flex-1 flex-col" : "hidden"}
    >
      <div
        ref={listRef}
        onScroll={rememberPosition}
        role="log"
        tabIndex={0}
        aria-label="Messages"
        className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto p-4"
      >
        {meeting && isEmpty && (
          <p className="m-auto max-w-xs text-center text-muted">
            {meeting.status === "active"
              ? "The room is ready. Write or say something to open it."
              : "Nothing was said in this meeting."}
          </p>
        )}
        {messages.map((message, index) => {
          const discussion = discussions.find(
            ({ outcome_message_id }) => outcome_message_id === message.id,
          );
          return (
            <Fragment key={message.id}>
              {startsPhase(messages, index, discussions) && (
                <h3 className="border-b border-line pb-1.5 text-sm font-medium text-signal">
                  {phaseTitle(message.phase!)}
                </h3>
              )}
              <Entry
                sender={message.sender}
                leadName={leadName}
                text={message.content}
                note={formatTime(message.created_at)}
              >
                {message.task_id !== null && (
                  <button
                    type="button"
                    onClick={() => onShowTask(message.task_id!)}
                    className="mt-1.5 cursor-pointer text-sm underline underline-offset-4 hover:text-signal"
                  >
                    Read result
                  </button>
                )}
              </Entry>
              {discussion?.outcome && (
                <OutcomeCard
                  discussion={discussion}
                  outcome={discussion.outcome}
                  canDecide={
                    state.connection === "live" && meeting?.status === "active"
                  }
                  onDecide={(decision, note) =>
                    onDecide(discussion.id, decision, note)
                  }
                />
              )}
            </Fragment>
          );
        })}
        {pending.map((item) => (
          <Entry
            key={item.clientId}
            sender={LEAD_ID}
            leadName={leadName}
            text={item.text}
            note={meeting?.status === "ended" ? "Not sent" : "Sending…"}
          />
        ))}
        {thinkingNames.length > 0 && (
          <p className="text-sm text-muted">
            {thinkingNames.join(", ")} {thinkingNames.length > 1 ? "are" : "is"}{" "}
            thinking…
          </p>
        )}
        {problem && (
          <p role="alert" className="text-sm text-bad">
            {describeProblem(problem)}
          </p>
        )}
      </div>
      {meeting?.status !== "ended" && (
        <Composer ref={composerRef} onSay={say} isDisabled={!meeting} />
      )}
    </section>
  );
}

/** Comments of the lead in between do not start a phase again. */
function startsPhase(
  messages: Message[],
  index: number,
  discussions: Discussion[],
) {
  const { phase } = messages[index];
  if (!phase) return false;
  const previous = messages.slice(0, index).findLast((m) => m.phase);
  return (
    previous?.phase !== phase ||
    discussions.some(
      ({ first_message_id: first }) =>
        first > previous.id && first < messages[index].id,
    )
  );
}

function Entry({
  sender,
  leadName,
  text,
  note,
  children,
}: {
  sender: string;
  leadName: string;
  text: string;
  note: string;
  children?: ReactNode;
}) {
  const member = findMember(sender);
  const name = member?.name ?? (sender === LEAD_ID ? leadName : sender);
  return (
    <article className="flex gap-3">
      <Avatar name={name} color={member?.color ?? "#f3efe4"} />
      <div className="min-w-0 flex-1">
        <p className="flex items-baseline gap-2">
          <span className="font-medium">{name}</span>
          <span className="text-xs text-muted">{note}</span>
        </p>
        <p className="mt-0.5 leading-relaxed wrap-anywhere whitespace-pre-wrap">
          {text}
        </p>
        {children}
      </div>
    </article>
  );
}

export type ComposerHandle = {
  /** Starts the message with a name, so that person answers. */
  address: (name: string) => void;
};

function Composer({
  ref,
  onSay,
  isDisabled,
}: {
  ref: Ref<ComposerHandle>;
  onSay: (text: string, mode: SayMode) => void;
  isDisabled: boolean;
}) {
  const [draft, setDraft] = useState("");
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const text = draft.trim();

  useImperativeHandle(ref, () => ({
    address(name) {
      setDraft((current) =>
        current.startsWith(`${name}, `) ? current : `${name}, ${current}`,
      );
      inputRef.current?.focus();
    },
  }));

  function send(mode: SayMode = "talk") {
    if (!text || isDisabled) return;
    onSay(text, mode);
    setDraft("");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    send();
  }

  function sendOnEnter(event: KeyboardEvent) {
    // Enter also confirms a word in Japanese or Chinese input methods.
    if (
      event.key !== "Enter" ||
      event.shiftKey ||
      event.nativeEvent.isComposing
    )
      return;
    event.preventDefault();
    send();
  }

  return (
    <form
      onSubmit={submit}
      className="flex flex-col gap-2 border-t border-line p-3"
    >
      <textarea
        ref={inputRef}
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={sendOnEnter}
        maxLength={MAX_MESSAGE_LENGTH}
        rows={1}
        aria-label="Message to the team"
        placeholder="Say something"
        className="field field-sizing-content max-h-40 resize-none"
      />
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => send("discuss")}
          disabled={!text || isDisabled}
          title="Let the team discuss this topic step by step"
          className="button-quiet button-small"
        >
          Discuss
        </button>
        <button
          type="button"
          onClick={() => send("task")}
          disabled={!text || isDisabled}
          title="Let the team work on this in the background"
          className="button-quiet button-small"
        >
          Give task
        </button>
        <button
          type="submit"
          disabled={!text || isDisabled}
          className="button-primary button-small ml-auto"
        >
          Send
        </button>
      </div>
    </form>
  );
}

function formatTime(timestamp: string) {
  return new Date(timestamp).toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function describeProblem({ code, retryAfterSeconds }: Problem) {
  switch (code) {
    case "model_unavailable":
      return retryAfterSeconds === null
        ? "The team cannot answer, because no AI model is available. Check the API keys or try again later."
        : `The AI model has reached its limit. Try again in ${formatWait(retryAfterSeconds)}.`;
    case "not_saved":
      return "The last message could not be saved. Reload the page and try again.";
    case "invalid_message":
      return "That message could not be sent.";
  }
}

function formatWait(seconds: number) {
  if (seconds < 90) return `${seconds} seconds`;
  if (seconds < 5_400) return `${Math.ceil(seconds / 60)} minutes`;
  return `${Math.ceil(seconds / 3_600)} hours`;
}
