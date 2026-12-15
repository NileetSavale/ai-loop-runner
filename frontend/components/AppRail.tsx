"use client";
// The frame around every page, as in the Flutter app: a navigation rail on a wide window (New session on top, your
// account at the bottom), a top bar and a bottom navigation bar on a narrow one.
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon, type IconName } from "./Icon";
import { NavUser } from "./NavUser";

const SECTIONS: { href: string; label: string; icon: IconName; active?: IconName }[] = [
  { href: "/sessions", label: "Sessions", icon: "sessions", active: "sessionsFilled" },
  { href: "/pipelines", label: "Pipelines", icon: "pipelines" },
  { href: "/settings/jira", label: "Jira", icon: "jira" },
  { href: "/settings/keys", label: "API keys", icon: "keys" },
  { href: "/analytics", label: "Analytics", icon: "analytics" },
];

function Destination({ s, selected, compact }: { s: (typeof SECTIONS)[number]; selected: boolean; compact?: boolean }) {
  return (
    <Link href={s.href} aria-current={selected ? "page" : undefined}
      className={`group flex flex-col items-center gap-1 ${compact ? "flex-1 py-2" : "w-full py-1"}`}>
      <span className={`flex items-center justify-center h-8 w-14 rounded-full transition-colors
        ${selected ? "bg-secondary-container text-on-secondary-container" : "text-on-surface-variant group-hover:bg-surface-high"}`}>
        <Icon name={selected && s.active ? s.active : s.icon} />
      </span>
      <span className={`text-xs ${selected ? "font-semibold text-on-surface" : "text-on-surface-variant"}`}>{s.label}</span>
    </Link>
  );
}

export function AppRail({ children }: { children: React.ReactNode }) {
  const path = usePathname() ?? "/";
  // The sign-in pages and the connect page stand on their own
  const bare = path === "/login" || path === "/signup";
  const isSelected = (href: string) => path === href || path.startsWith(`${href}/`) || (href === "/sessions" && path === "/new");

  if (bare) return <main className="min-h-screen px-4 py-10">{children}</main>;

  return (
    <div className="min-h-screen md:flex">
      <nav className="hidden md:flex fixed inset-y-0 left-0 w-[88px] flex-col items-center gap-3 py-4 bg-surface border-r border-outline-variant/60 z-30">
        <Link href="/" aria-label="Loop Runner home" className="text-primary mb-1"><Icon name="loop" className="w-7 h-7" /></Link>
        <Link href="/new" title="New session"
          className="flex items-center justify-center w-14 h-14 rounded-2xl bg-primary-container text-on-primary-container shadow-sm hover:shadow mb-3">
          <Icon name="add" />
        </Link>
        {SECTIONS.map((s) => <Destination key={s.href} s={s} selected={isSelected(s.href)} />)}
        <div className="mt-auto"><NavUser /></div>
      </nav>

      <header className="md:hidden sticky top-0 z-30 flex items-center gap-2 px-4 h-14 bg-surface border-b border-outline-variant/60">
        <Link href="/" className="flex items-center gap-2 text-on-surface font-medium">
          <Icon name="loop" className="w-6 h-6 text-primary" /> Loop Runner
        </Link>
        <div className="ml-auto flex items-center gap-2">
          <Link href="/new" aria-label="New session" className="flex items-center justify-center w-10 h-10 rounded-xl bg-primary-container text-on-primary-container">
            <Icon name="add" className="w-5 h-5" />
          </Link>
          <NavUser />
        </div>
      </header>

      <main className="flex-1 md:ml-[88px] min-w-0 px-4 sm:px-8 py-8 pb-28 md:pb-10">
        <div className="max-w-5xl mx-auto">{children}</div>
      </main>

      <nav className="md:hidden fixed bottom-0 inset-x-0 z-30 flex bg-surface-container border-t border-outline-variant/60">
        {SECTIONS.slice(0, 4).map((s) => <Destination key={s.href} s={s} selected={isSelected(s.href)} compact />)}
      </nav>
    </div>
  );
}
