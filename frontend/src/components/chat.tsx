import {
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type Ref,
  type RefObject,
} from "react";
import type { MeetingState, Problem } from "@/lib/meeting-state";
import { findMember, LEAD_ID } from "@/lib/team";
import { Avatar } from "./avatar";

const MAX_MESSAGE_LENGTH = 4_000;

export function Chat({
  state,
  onSay,
  composerRef,
}: {
  state: MeetingState;
  onSay: (text: string) => void;
  composerRef: RefObject<ComposerHandle | null>;
}) {
  const { meeting, messages, pending, thinking, problem } = state;
  const listRef = useRef<HTMLDivElement>(null);
  const isAtEndRef = useRef(true);

  // Follow the conversation, unless the reader has scrolled up.
  useEffect(() => {
    const list = listRef.current;
    if (list && isAtEndRef.current) list.scrollTop = list.scrollHeight;
  }, [messages, pending, thinking, problem]);

  function rememberPosition() {
    const list = listRef.current;
    if (!list) return;
    isAtEndRef.current =
      list.scrollHeight - list.scrollTop - list.clientHeight < 80;
  }

  function say(text: string) {
    isAtEndRef.current = true;
    onSay(text);
  }

  const isEmpty = messages.length === 0 && pending.length === 0;
  const thinkingNames = thinking.map((id) => findMember(id)?.name ?? id);

  return (
    <section
      aria-label="Conversation"
      className="flex min-h-0 flex-1 flex-col border-line lg:max-w-md lg:border-l"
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
              ? "The room is ready. Write something to open the meeting."
              : "Nothing was said in this meeting."}
          </p>
        )}
        {messages.map((message) => (
          <Entry
            key={message.id}
            sender={message.sender}
            text={message.content}
            note={formatTime(message.created_at)}
          />
        ))}
        {pending.map((item) => (
          <Entry
            key={item.clientId}
            sender={LEAD_ID}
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

function Entry({
  sender,
  text,
  note,
}: {
  sender: string;
  text: string;
  note: string;
}) {
  const member = findMember(sender);
  const name = member?.name ?? (sender === LEAD_ID ? "You" : sender);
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
  onSay: (text: string) => void;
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

  function send() {
    if (!text || isDisabled) return;
    onSay(text);
    setDraft("");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    send();
  }

  function sendOnEnter(event: KeyboardEvent) {
    // Enter also confirms a word in Japanese or Chinese input methods.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing)
      return;
    event.preventDefault();
    send();
  }

  return (
    <form
      onSubmit={submit}
      className="flex items-end gap-2 border-t border-line p-3"
    >
      <textarea
        ref={inputRef}
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={sendOnEnter}
        maxLength={MAX_MESSAGE_LENGTH}
        rows={1}
        aria-label="Message to the team"
        placeholder="Say something to the team"
        className="field field-sizing-content max-h-40 min-w-0 flex-1 resize-none"
      />
      <button
        type="submit"
        disabled={!text || isDisabled}
        className="button-primary"
      >
        Send
      </button>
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
