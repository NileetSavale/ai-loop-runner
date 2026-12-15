"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { getSupabase } from "@/lib/supabase";
import type { User } from "@supabase/supabase-js";

export function NavUser() {
  const [user, setUser] = useState<User | null>(null);
  const [open, setOpen] = useState(false);
  const router = useRouter();

  useEffect(() => {
    const sb = getSupabase();
    sb.auth.getUser().then(({ data }) => setUser(data.user));
    const { data: { subscription } } = sb.auth.onAuthStateChange((_, session) => {
      setUser(session?.user ?? null);
    });
    return () => subscription.unsubscribe();
  }, []);

  async function signOut() {
    await getSupabase().auth.signOut();
    router.push("/login");
  }

  if (!user) return (
    <Link href="/login" className="text-sm font-medium text-primary px-2 py-1 rounded-full hover:bg-primary/10">Sign in</Link>
  );

  return (
    <div className="relative">
      <button onClick={() => setOpen((p) => !p)}
        className="w-10 h-10 rounded-full bg-primary-container text-on-primary-container font-medium flex items-center justify-center">
        {user.email?.[0].toUpperCase()}
      </button>
      {open && (
        <div className="absolute right-0 top-12 md:right-auto md:left-12 md:top-auto md:bottom-0 bg-surface-container border border-outline-variant/60 rounded-xl shadow-lg w-56 py-2 z-40">
          <p className="px-3 py-1 text-xs text-gray-400 truncate">{user.email}</p>
          <Link href="/settings/keys" onClick={() => setOpen(false)}
            className="block px-3 py-2 text-sm text-gray-700 hover:bg-gray-50">
            API Keys
          </Link>
          <Link href="/settings/jira" onClick={() => setOpen(false)}
            className="block px-3 py-2 text-sm text-gray-700 hover:bg-gray-50">
            Connect Jira
          </Link>
          <Link href="/chat" onClick={() => setOpen(false)}
            className="block px-3 py-2 text-sm text-gray-700 hover:bg-gray-50">
            Chat
          </Link>
          <Link href="/generate" onClick={() => setOpen(false)}
            className="block px-3 py-2 text-sm text-gray-700 hover:bg-gray-50">
            Generate tests
          </Link>
          <button onClick={signOut}
            className="w-full text-left px-3 py-2 text-sm text-red-600 hover:bg-gray-100">
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}
