"use client";
// Opened from Jira's Project settings > Loop Runner > Connect: link that Jira site to the signed-in account.
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";

export default function ConnectFromJiraPage() {
  const [token, setToken] = useState("");
  const [site, setSite] = useState<string | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "done" | "error">("loading");
  const [error, setError] = useState("");

  useEffect(() => {
    const t = new URLSearchParams(location.search).get("token") ?? "";
    setToken(t);
    api.jira.request(t)
      .then((r) => { setSite(r.site); setState("ready"); })
      .catch(() => { setError("This connect link is wrong or has expired. Press Connect in Jira again."); setState("error"); });
  }, []);

  const connect = async () => {
    try {
      await api.jira.accept(token);
      setState("done");
    } catch {
      setError("Couldn't connect. Press Connect in Jira again.");
      setState("error");
    }
  };

  return (
    <div className="max-w-md mx-auto mt-16 bg-white border rounded-lg p-6 space-y-4">
      <h1 className="text-2xl font-medium text-gray-900">Connect Jira</h1>
      {state === "loading" && <p className="text-sm text-gray-500">Checking the link…</p>}
      {state === "ready" && <>
        <p className="text-sm text-gray-700">
          Connect <b>{site || "this Jira site"}</b> to your Loop Runner account? Its runs will use your API key, your
          pipelines and your GitHub token, and show up in your Sessions.
        </p>
        <button onClick={connect} className="bg-indigo-600 text-white text-sm px-4 py-2 rounded-full font-medium hover:bg-indigo-700">Connect</button>
      </>}
      {state === "done" && <>
        <p className="text-sm text-gray-700">Connected. Back in Jira, reopen Project settings &gt; Loop Runner to see your pipelines.</p>
        <p className="text-sm text-gray-500">
          Make sure you&apos;ve added an <Link href="/settings/keys" className="text-indigo-600 hover:underline">API key</Link>{" "}
          (runs here use your own) and, for pull requests on your repos, a GitHub token.
        </p>
      </>}
      {state === "error" && <p className="text-sm text-red-600">{error}</p>}
    </div>
  );
}
