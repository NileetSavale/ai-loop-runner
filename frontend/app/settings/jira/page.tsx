"use client";
// Connect Jira: link a Jira site to this account, so its Loop Runner runs are yours (your API key, your pipelines,
// your history). Make a code here and paste it in Jira's Project settings > Loop Runner.
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Link = { id: string; site: string; created_at: string };

export default function ConnectJiraPage() {
  const [links, setLinks] = useState<Link[]>([]);
  const [code, setCode] = useState<{ code: string; expires_at: string } | null>(null);
  const [error, setError] = useState("");

  const load = async () => setLinks(await api.jira.links().catch(() => []));
  useEffect(() => { load(); }, []);

  const makeCode = async () => {
    setError("");
    try {
      setCode(await api.jira.code());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't make a code");
    }
  };

  const unlink = async (id: string) => {
    if (!confirm("Unlink this Jira site? Its runs stop using your account.")) return;
    await api.jira.unlink(id);
    await load();
  };

  return (
    <div className="max-w-lg space-y-6">
      <div>
        <h1 className="text-2xl font-medium text-gray-900 mb-2">Connect Jira</h1>
        <p className="text-sm text-gray-500">
          Link a Jira site that has Loop Runner for Jira installed. Its runs then use your API key and your pipelines,
          and show up in your Sessions.
        </p>
      </div>

      <div className="bg-white border rounded-lg p-4 space-y-3">
        <ol className="text-sm text-gray-700 list-decimal ml-5 space-y-1">
          <li>Make a code here.</li>
          <li>In Jira, open a project&apos;s <b>Project settings &gt; Loop Runner</b>.</li>
          <li>Paste the code under <b>Connect your Loop Runner account</b>.</li>
        </ol>
        {code ? (
          <div>
            <p className="font-mono text-2xl tracking-widest text-gray-900">{code.code}</p>
            <p className="text-xs text-gray-500">Works once, for 15 minutes (until {new Date(code.expires_at).toLocaleTimeString()}).</p>
          </div>
        ) : (
          <button onClick={makeCode} className="bg-indigo-600 text-white text-sm px-3 py-1.5 rounded-full font-medium hover:bg-indigo-700">Make a code</button>
        )}
        {error && <p className="text-xs text-red-600">{error}</p>}
      </div>

      <div>
        <h2 className="text-sm font-medium text-gray-900 mb-2">Linked sites</h2>
        {links.length === 0 ? <p className="text-sm text-gray-500">None yet.</p> : (
          <div className="space-y-2">
            {links.map((l) => (
              <div key={l.id} className="bg-white border rounded-lg px-4 py-3 flex items-center">
                <div>
                  <p className="text-sm text-gray-900">{l.site || "A Jira site"}</p>
                  <p className="text-xs text-gray-500">Linked {new Date(l.created_at).toLocaleDateString()}</p>
                </div>
                <button onClick={() => unlink(l.id)} className="ml-auto text-xs text-red-500 hover:underline">Unlink</button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
