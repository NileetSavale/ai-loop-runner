// The loop, step by step: what Loop Runner does with a work item before anything reaches your repo
import { Icon, type IconName } from "./Icon";

const STEPS: { icon: IconName; title: string; text: string }[] = [
  { icon: "build", title: "Fix", text: "A cheap model fixes the code in a sandbox" },
  { icon: "check", title: "Check", text: "Your test runs. It tries again until it passes" },
  { icon: "review", title: "Review", text: "A second model reads the fix against the task" },
  { icon: "loop", title: "Hand over", text: "Turned down? A stronger model tries, told why" },
  { icon: "person", title: "You approve", text: "Optional: you approve or say what to change" },
  { icon: "merge", title: "Pull request", text: "Only then, with the whole story attached" },
];

export function LoopDiagram() {
  return (
    <ol className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
      {STEPS.map((s, i) => (
        <li key={s.title} className="relative rounded-2xl bg-surface-low border border-outline-variant/50 p-4">
          <div className="flex items-center gap-2 mb-2">
            <span className="flex items-center justify-center w-9 h-9 rounded-full bg-primary-container text-on-primary-container">
              <Icon name={s.icon} className="w-5 h-5" />
            </span>
            <span className="text-xs text-on-surface-variant">{i + 1}</span>
          </div>
          <p className="font-medium text-on-surface">{s.title}</p>
          <p className="text-sm text-on-surface-variant mt-1">{s.text}</p>
        </li>
      ))}
    </ol>
  );
}
