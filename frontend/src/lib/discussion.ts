export type Decision = "approved" | "rejected";

export type Outcome = {
  how: string[];
  drawbacks: string[];
  effects: string[];
  future: string[];
  disagreements: string[];
  verdict: "yes" | "yes_with_conditions" | "no";
  recommendation: string;
  next_step: string;
};

export type Discussion = {
  id: number;
  topic: string;
  status: "running" | "paused" | "stopped" | "finished";
  next_turn: number;
  total_turns: number;
  first_message_id: number;
  outcome_message_id: number | null;
  outcome: Outcome | null;
  decision: Decision | null;
  decision_note: string | null;
};

export const PHASES = [
  { id: "how", title: "How to do it" },
  { id: "drawbacks", title: "Drawbacks" },
  { id: "effects", title: "Effects" },
  { id: "future", title: "Future use" },
  { id: "summary", title: "Summary" },
] as const;

export function phaseTitle(id: string): string {
  return PHASES.find((phase) => phase.id === id)?.title ?? id;
}

/** Index of the phase that is being discussed. The last one is the summary. */
export function currentPhase({ next_turn, total_turns }: Discussion): number {
  const debated = PHASES.length - 1;
  return Math.min(Math.floor((next_turn / total_turns) * debated), debated);
}

export function unfinishedDiscussion(
  discussions: Discussion[],
): Discussion | undefined {
  return discussions.findLast(
    ({ status }) => status === "running" || status === "paused",
  );
}
