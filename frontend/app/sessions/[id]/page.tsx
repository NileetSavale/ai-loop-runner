import { api } from "@/lib/api-server";
import { StatusBadge } from "@/components/StatusBadge";
import { LiveLoop } from "@/components/LiveLoop";
import { StopButton } from "./StopButton";
import { DownloadDiff } from "@/components/DownloadDiff";
import { notFound } from "next/navigation";

export const dynamic = "force-dynamic";

export default async function SessionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const session = await api.sessions.get(id).catch(() => null);
  if (!session) notFound();

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-medium text-gray-900">{session.name}</h1>
            <StatusBadge status={session.status} waiting={!!session.waiting_for} />
          </div>
          {session.waiting_for && (
            <p className="text-sm text-amber-700 mt-1">The fix passed and was reviewed. It waits for a person to approve it before the pull request: answer in the Jira panel or the Loop Runner app.</p>
          )}
          <p className="text-sm text-gray-500 mt-1 break-all">
            {session.repo_url ? `${session.repo_url}${session.branch ? ` @ ${session.branch}` : ""}` : session.repo_path}
          </p>
          <p className="text-xs text-gray-400 font-mono mt-0.5 break-all">{session.verify_command}</p>
        </div>
        {session.status === "running" && <StopButton sessionId={session.id} />}
      </div>

      <LiveLoop sessionId={session.id} initialIterations={session.iterations} />

      {session.status !== "running" && (
        <div className="border-t pt-4 text-sm text-gray-500 flex gap-6">
          <span>Total cost: <strong className="text-gray-900">${session.total_cost_usd.toFixed(4)}</strong></span>
          <span>Iterations: <strong className="text-gray-900">{session.total_iterations}</strong></span>
          <span>Tokens: <strong className="text-gray-900">{session.total_tokens.toLocaleString()}</strong></span>
          <span className="ml-auto"><DownloadDiff sessionId={session.id} /></span>
        </div>
      )}
    </div>
  );
}
