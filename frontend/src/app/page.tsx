import { Avatar } from "@/components/avatar";
import { Lobby } from "@/components/lobby";
import { recording } from "@/demo";
import { TEAM } from "@/lib/team";

export default function Home() {
  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-14 px-6 py-16 sm:py-24">
      <header className="max-w-2xl">
        <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-6xl">
          Agent Boardroom
        </h1>
        <p className="mt-5 text-lg leading-relaxed text-muted">
          A meeting room where you are the team lead and six AI agents work for
          you.
        </p>
      </header>

      <Lobby hasDemo={recording !== null}>
        <section aria-labelledby="team-heading">
          <h2 id="team-heading" className="text-xl font-semibold">
            Your team
          </h2>
          <ul className="mt-5 grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
            {TEAM.map(({ id, name, role, job, color }) => (
              <li key={id} className="flex gap-4 bg-panel p-5">
                <Avatar name={name} color={color} />
                <div>
                  <p className="font-medium">
                    {name}, {role}
                  </p>
                  <p className="mt-1 text-sm leading-relaxed text-muted">
                    {job}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </section>
      </Lobby>
    </main>
  );
}
