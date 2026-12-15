import { api } from "@/lib/api-server";
import { SessionCard } from "@/components/SessionCard";

export const dynamic = "force-dynamic";

export default async function SessionsPage() {
  const sessions = await api.sessions.list().catch(() => []);

  return (
    <div>
      <h1 className="text-2xl font-medium text-on-surface mb-6">Sessions</h1>
      {sessions.length === 0 ? (
        <p className="text-on-surface-variant">No sessions yet. Start one with the + button, or from a Jira work item.</p>
      ) : (
        <div className="space-y-2">
          {sessions.map((s) => <SessionCard key={s.id} session={s} />)}
        </div>
      )}
    </div>
  );
}
