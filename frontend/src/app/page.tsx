import { ServiceStatus } from "@/components/service-status";

const TEAM = [
  { role: "Project manager", job: "Runs the discussion and splits up the work" },
  { role: "Researcher", job: "Finds facts, options and sources" },
  { role: "Architect", job: "Decides how it should be built" },
  { role: "Developer", job: "Judges feasibility, effort and technical risk" },
  { role: "QA and security", job: "Challenges ideas and finds weak points" },
  { role: "Product analyst", job: "Looks at impact and future use" },
];

export default function Home() {
  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-14 px-6 py-16 sm:py-24">
      <header className="max-w-2xl">
        <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-6xl">
          Agent Boardroom
        </h1>
        <p className="mt-5 text-lg leading-relaxed text-muted">
          A meeting room where you are the team lead and six AI agents discuss,
          research and report back. The room itself is under construction.
        </p>
      </header>

      <section aria-labelledby="team-heading">
        <h2 id="team-heading" className="text-xl font-semibold">
          The team
        </h2>
        <ul className="mt-5 grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
          {TEAM.map(({ role, job }) => (
            <li key={role} className="bg-panel p-5">
              <p className="font-medium">{role}</p>
              <p className="mt-1 text-sm leading-relaxed text-muted">{job}</p>
            </li>
          ))}
        </ul>
      </section>

      <ServiceStatus />
    </main>
  );
}
