import team from "./team.json";

export const LEAD_ID = "lead";

export type TeamMember = (typeof team)[number] & { color: string };

const COLORS: Record<string, string> = {
  project_manager: "#f2b84b",
  researcher: "#8fc7ea",
  architect: "#f0a08a",
  developer: "#8fd6a8",
  qa_security: "#cdb0ee",
  product_analyst: "#e6d79a",
};

export const TEAM: TeamMember[] = team.map((member) => ({
  ...member,
  color: COLORS[member.id] ?? "#a9bcb4",
}));

export function findMember(id: string): TeamMember | undefined {
  return TEAM.find((member) => member.id === id);
}
