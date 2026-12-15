import Link from "next/link";
import type { Session } from "@/lib/types";
import { StatusBadge } from "./StatusBadge";

export function SessionCard({ session }: { session: Session }) {
  const duration = session.completed_at
    ? ((new Date(session.completed_at).getTime() - new Date(session.created_at).getTime()) / 1000).toFixed(0)
    : null;

  return (
    <Link href={`/sessions/${session.id}`}
      className="block rounded-xl bg-surface-low border border-outline-variant/50 px-4 py-3 hover:bg-surface-container transition-colors">
      <div className="flex items-center justify-between gap-3">
        <span className="font-medium text-on-surface truncate">{session.name}</span>
        <StatusBadge status={session.status} waiting={!!session.waiting_for} />
      </div>
      <div className="mt-1 text-sm text-on-surface-variant flex flex-wrap gap-x-4">
        <span>{session.total_iterations} {session.total_iterations === 1 ? "attempt" : "attempts"}</span>
        <span>${session.total_cost_usd.toFixed(4)}</span>
        {duration && <span>{duration}s</span>}
        <span>{new Date(session.created_at).toLocaleDateString()}</span>
      </div>
    </Link>
  );
}
