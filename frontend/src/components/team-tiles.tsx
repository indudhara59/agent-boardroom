import type { Task } from "@/lib/tasks";
import { LEAD_ID, TEAM } from "@/lib/team";
import { Avatar } from "./avatar";

/** Everyone in the room, like in a video call. */
export function TeamTiles({
  thinking,
  speakingId,
  tasks,
  leadName = "You",
  onSelect,
}: {
  thinking: string[];
  speakingId: string | null;
  tasks: Task[];
  leadName?: string;
  onSelect?: (name: string) => void;
}) {
  return (
    <ul className="grid grid-cols-7 gap-1.5 p-3 lg:min-h-0 lg:flex-1 lg:auto-rows-fr lg:grid-cols-3 lg:gap-3 lg:p-4">
      {TEAM.map((member) => (
        <Tile
          key={member.id}
          name={member.name}
          role={member.role}
          color={member.color}
          isThinking={thinking.includes(member.id)}
          isWorking={tasks.some(
            ({ agent_id, status }) =>
              agent_id === member.id && status === "working",
          )}
          isSpeaking={speakingId === member.id}
          onSelect={onSelect && (() => onSelect(member.name))}
        />
      ))}
      <Tile
        name={leadName}
        role="Team lead"
        color="#f3efe4"
        isWide
        isSpeaking={speakingId === LEAD_ID}
      />
    </ul>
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
