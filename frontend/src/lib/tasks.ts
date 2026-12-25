export type Source = { title: string; url: string };

export type Task = {
  id: number;
  agent_id: string;
  title: string;
  instructions: string;
  status: "waiting" | "working" | "done" | "failed" | "cancelled";
  result: string | null;
  sources: Source[];
};

export function openTasks(tasks: Task[]): Task[] {
  return tasks.filter(
    ({ status }) =>
      status === "waiting" || status === "working" || status === "failed",
  );
}

export function siteName(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}
