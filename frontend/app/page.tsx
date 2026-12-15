import { api, serverToken } from "@/lib/api-server";
import { SessionCard } from "@/components/SessionCard";
import { LoopDiagram } from "@/components/LoopDiagram";
import { Icon, type IconName } from "@/components/Icon";
import Link from "next/link";

export const dynamic = "force-dynamic";

const PARTS: { icon: IconName; title: string; text: string; href: string; action: string }[] = [
  { icon: "jira", title: "Works from Jira", text: "Assign a work item to Loop Runner, or press Fix in its panel. Every attempt and every reason shows up on the work item.", href: "/settings/jira", action: "Connect Jira" },
  { icon: "pipelines", title: "Your pipelines", text: "Pick which models fix, who reviews, and when a person approves. Start from a built-in one and change it.", href: "/pipelines", action: "See pipelines" },
  { icon: "keys", title: "Your keys, your repos", text: "Runs use your own model key, and a GitHub token opens pull requests on your repos.", href: "/settings/keys", action: "Add keys" },
];

function Landing() {
  return (
    <div className="space-y-14">
      <section className="pt-6 sm:pt-12 max-w-3xl">
        <p className="inline-flex items-center gap-2 text-sm text-on-secondary-container bg-secondary-container rounded-full px-3 py-1 mb-6">
          <Icon name="loop" className="w-4 h-4" /> An agent that checks its own work
        </p>
        <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-on-surface">Fixes you can see, and trust.</h1>
        <p className="text-lg text-on-surface-variant mt-5">
          AI agents are good at making tests pass. That isn&apos;t the same as being right. Loop Runner keeps fixing until
          your check passes, has a second model review every fix, and asks you before anything reaches your repo.
        </p>
        <div className="flex flex-wrap gap-3 mt-8">
          <Link href="/signup" className="bg-primary text-on-primary font-medium px-6 py-3 rounded-full hover:shadow-md">Get started</Link>
          <Link href="/login" className="border border-outline text-primary font-medium px-6 py-3 rounded-full hover:bg-primary/10">Sign in</Link>
        </div>
      </section>

      <section>
        <h2 className="text-xl font-medium text-on-surface mb-1">The loop</h2>
        <p className="text-sm text-on-surface-variant mb-5">Each step can hand back to an earlier one. You see why it moved on.</p>
        <LoopDiagram />
      </section>

      <section className="grid sm:grid-cols-3 gap-4">
        {PARTS.map((p) => (
          <div key={p.title} className="rounded-2xl bg-surface-container p-5 flex flex-col">
            <Icon name={p.icon} className="w-6 h-6 text-primary" />
            <p className="font-medium text-on-surface mt-3">{p.title}</p>
            <p className="text-sm text-on-surface-variant mt-1 flex-1">{p.text}</p>
          </div>
        ))}
      </section>
    </div>
  );
}

export default async function Home() {
  if (!(await serverToken())) return <Landing />;

  const [sessions, summary] = await Promise.all([
    api.sessions.list().catch(() => []),
    api.analytics.summary().catch(() => null),
  ]);
  const active = sessions.filter((s) => s.status === "running");
  const recent = sessions.slice(0, 5);

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-medium text-on-surface">Home</h1>

      {summary && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[
            { label: "Sessions", value: summary.total_sessions },
            { label: "Passed", value: `${(summary.success_rate * 100).toFixed(0)}%` },
            { label: "Spent", value: `$${summary.total_cost_usd.toFixed(2)}` },
            { label: "Attempts to pass", value: summary.avg_iterations_to_pass.toFixed(1) },
          ].map((stat) => (
            <div key={stat.label} className="rounded-2xl bg-surface-container p-4">
              <p className="text-sm text-on-surface-variant">{stat.label}</p>
              <p className="text-3xl font-medium text-on-surface mt-1">{stat.value}</p>
            </div>
          ))}
        </div>
      )}

      {active.length > 0 && (
        <section>
          <h2 className="text-sm font-medium text-primary mb-2">Running</h2>
          <div className="space-y-2">{active.map((s) => <SessionCard key={s.id} session={s} />)}</div>
        </section>
      )}

      <section>
        <div className="flex items-center justify-between mb-2">
          <h2 className="text-sm font-medium text-primary">Recent</h2>
          <Link href="/sessions" className="text-sm font-medium text-primary px-3 py-1 rounded-full hover:bg-primary/10">View all</Link>
        </div>
        {recent.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-outline-variant p-8 text-center">
            <Icon name="sessions" className="w-10 h-10 mx-auto text-outline" />
            <p className="font-medium text-on-surface mt-3">No sessions yet</p>
            <p className="text-sm text-on-surface-variant mt-1">Start one here, or from a Jira work item.</p>
            <Link href="/new" className="inline-block mt-4 bg-primary text-on-primary text-sm font-medium px-5 py-2.5 rounded-full">New session</Link>
          </div>
        ) : (
          <div className="space-y-2">{recent.map((s) => <SessionCard key={s.id} session={s} />)}</div>
        )}
      </section>

      <section className="grid sm:grid-cols-3 gap-3">
        {PARTS.map((p) => (
          <Link key={p.title} href={p.href} className="rounded-2xl bg-surface-low border border-outline-variant/50 p-4 hover:bg-surface-container transition-colors">
            <Icon name={p.icon} className="w-5 h-5 text-primary" />
            <p className="font-medium text-on-surface mt-2">{p.action}</p>
            <p className="text-sm text-on-surface-variant mt-1">{p.title}</p>
          </Link>
        ))}
      </section>
    </div>
  );
}
