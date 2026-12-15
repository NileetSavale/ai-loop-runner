const styles: Record<string, string> = {
  running: "bg-blue-100 text-blue-700",
  passed: "bg-green-100 text-green-700",
  failed: "bg-red-100 text-red-700",
  stopped: "bg-gray-100 text-gray-600",
  waiting: "bg-amber-100 text-amber-700",
};

// A run waiting for a person reads "waiting for approval", even when its fix already passed the check
export function StatusBadge({ status, waiting }: { status: string; waiting?: boolean }) {
  const shown = waiting ? "waiting" : status;
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium whitespace-nowrap ${styles[shown] ?? "bg-gray-100 text-gray-600"}`}>
      {(shown === "running" || shown === "waiting") && <span className="w-1.5 h-1.5 rounded-full bg-current animate-pulse" />}
      {waiting ? "waiting for approval" : status}
    </span>
  );
}
