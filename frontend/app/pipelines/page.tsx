"use client";
// Pipelines: the ones Loop Runner ships with (read-only) and your own. A pipeline is a set of steps, each leading to
// the next by its outcome; backend/core/pipeline.py checks it when you save, and says why if it can't run.
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Pipeline, PipelineDoc, PipelineStep } from "@/lib/types";

const KINDS: Record<PipelineStep["kind"], { outcomes: string[]; options: string[]; model: boolean; about: string }> = {
  scout:   { outcomes: ["next"], options: ["budget_usd"], model: true, about: "A cheap model notes which code matters" },
  fix:     { outcomes: ["on_pass", "on_fail"], options: ["undo"], model: true, about: "A model fixes until the check passes" },
  review:  { outcomes: ["on_accept", "on_reject"], options: [], model: true, about: "A second model reads the fix against the task" },
  command: { outcomes: ["on_pass", "on_fail"], options: ["run"], model: false, about: "Runs a command (a linter, more tests)" },
  approve: { outcomes: ["on_accept", "on_reject"], options: ["timeout_hours"], model: false, about: "A person approves or turns it down" },
};
const MODELS = ["cheap", "main", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"];
const OUTCOME_WORDS: Record<string, string> = {
  next: "then", on_pass: "if it passes", on_fail: "if it fails", on_accept: "if accepted", on_reject: "if turned down",
};

type Draft = { name: string; description: string; start: string; steps: PipelineStep[]; isNew: boolean };

const blank = (): Draft => ({
  name: "", description: "", start: "fix", isNew: true,
  steps: [{ id: "fix", kind: "fix", model: "cheap", edges: { on_pass: "done", on_fail: "done" }, options: {} }],
});

function toDoc(d: Draft): PipelineDoc {
  const steps: PipelineDoc["steps"] = {};
  for (const s of d.steps) {
    const kind = KINDS[s.kind];
    const edges = Object.fromEntries(kind.outcomes.map((o) => [o, s.edges[o] ?? "done"]));
    const options = Object.fromEntries(Object.entries(s.options).filter(([k, v]) => kind.options.includes(k) && v !== "" && v !== undefined));
    steps[s.id] = { kind: s.kind, ...(kind.model && s.model ? { model: s.model } : {}), ...options, ...edges };
  }
  return { ...(d.description ? { description: d.description } : {}), start: d.start, steps };
}

export default function PipelinesPage() {
  const [pipelines, setPipelines] = useState<Pipeline[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const load = async () => setPipelines(await api.pipelines.list().catch(() => []));
  useEffect(() => { load(); }, []);

  const edit = (p: Pipeline, copy: boolean) => {
    setError("");
    setDraft({
      // A colleague's "ana/strict" copies as "strict-copy"
      name: copy ? `${p.name.split("/").pop()}-copy` : p.name, description: p.description ?? "", start: p.start ?? "",
      steps: (p.steps ?? []).map((s) => ({ ...s, edges: { ...s.edges }, options: { ...s.options } })), isNew: copy,
    });
  };

  const save = async () => {
    if (!draft) return;
    setSaving(true);
    setError("");
    try {
      await api.pipelines.save(draft.name, toDoc(draft));
      setDraft(null);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save");
    } finally {
      setSaving(false);
    }
  };

  const share = async (p: Pipeline) => {
    setError("");
    try {
      await api.pipelines.share(p.name, !p.shared);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't change sharing");
    }
  };

  const remove = async (name: string) => {
    if (!confirm(`Delete the pipeline ${name}?`)) return;
    await api.pipelines.delete(name);
    await load();
  };

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-medium text-gray-900">Pipelines</h1>
          <p className="text-sm text-gray-500 mt-1 max-w-2xl">
            How a run goes: which models try, who reviews, whether a person approves. Your pipelines show up wherever you
            pick one, including in Jira once it's connected. Share one with your company, and colleagues on the same work
            email can run it or copy it as a starting point.
          </p>
        </div>
        {!draft && <button onClick={() => { setError(""); setDraft(blank()); }}
          className="bg-indigo-600 text-white text-sm px-3 py-1.5 rounded-full font-medium hover:bg-indigo-700 shrink-0">New pipeline</button>}
      </div>

      {!draft && error && <p className="text-sm text-red-600">{error}</p>}
      {draft ? <Editor draft={draft} setDraft={setDraft} error={error} saving={saving} onSave={save} onCancel={() => setDraft(null)} /> : (
        <div className="grid gap-3">
          {pipelines.map((p) => (
            <div key={p.name} className="bg-white border rounded-lg p-4">
              <div className="flex items-center gap-3">
                <span className="font-medium text-gray-900">{p.name}</span>
                {p.built_in && <span className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded">built in</span>}
                {p.owned && <span className="text-xs bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded">yours</span>}
                {p.shared && <span className="text-xs bg-green-50 text-green-700 px-2 py-0.5 rounded">shared with your company</span>}
                {p.shared_by && <span className="text-xs bg-amber-50 text-amber-700 px-2 py-0.5 rounded">shared by {p.shared_by}</span>}
                <div className="ml-auto flex gap-3 text-xs">
                  {p.owned && (p.can_share
                    ? <button onClick={() => share(p)} className="text-indigo-600 hover:underline">{p.shared ? "Stop sharing" : "Share with my company"}</button>
                    : <span className="text-gray-400" title="Sharing is for people signed in with a work email">Sharing needs a work email</span>)}
                  {p.owned && <button onClick={() => edit(p, false)} className="text-indigo-600 hover:underline">Edit</button>}
                  {!p.error && <button onClick={() => edit(p, true)} className="text-indigo-600 hover:underline">{p.shared_by ? "Copy to customise" : "Copy"}</button>}
                  {p.owned && <button onClick={() => remove(p.name)} className="text-red-500 hover:underline">Delete</button>}
                </div>
              </div>
              {p.error ? <p className="text-sm text-red-600 mt-2">{p.error}</p> : <>
                {p.description && <p className="text-sm text-gray-500 mt-1">{p.description}</p>}
                <Map steps={p.steps ?? []} start={p.start ?? ""} />
              </>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// The steps in the order a run can reach them, each with where its outcomes lead
function Map({ steps, start }: { steps: PipelineStep[]; start: string }) {
  const byId = Object.fromEntries(steps.map((s) => [s.id, s]));
  const order: string[] = [];
  const visit = (id: string) => {
    if (id === "done" || order.includes(id) || !byId[id]) return;
    order.push(id);
    Object.values(byId[id].edges).forEach(visit);
  };
  visit(start);
  steps.forEach((s) => visit(s.id));
  return (
    <div className="flex flex-wrap gap-2 mt-3">
      {order.map((id) => {
        const s = byId[id];
        return (
          <div key={id} className="border rounded px-2.5 py-1.5 text-xs bg-gray-50">
            <div className="font-medium text-gray-800">{id}{id === start && <span className="text-gray-400"> (start)</span>}</div>
            <div className="text-gray-500">{s.kind}{s.model ? ` · ${s.model}` : ""}</div>
            <div className="text-gray-400">{Object.entries(s.edges).map(([o, to]) => `${OUTCOME_WORDS[o] ?? o} → ${to}`).join(", ")}</div>
          </div>
        );
      })}
    </div>
  );
}

function Editor({ draft, setDraft, error, saving, onSave, onCancel }: {
  draft: Draft; setDraft: (d: Draft) => void; error: string; saving: boolean; onSave: () => void; onCancel: () => void;
}) {
  const ids = draft.steps.map((s) => s.id);
  const setStep = (i: number, change: Partial<PipelineStep>) =>
    setDraft({ ...draft, steps: draft.steps.map((s, j) => (j === i ? { ...s, ...change } : s)) });
  const addStep = () => {
    let n = draft.steps.length + 1;
    while (ids.includes(`step${n}`)) n++;
    setDraft({ ...draft, steps: [...draft.steps, { id: `step${n}`, kind: "fix", model: "main", edges: { on_pass: "done", on_fail: "done" }, options: {} }] });
  };
  const removeStep = (i: number) => setDraft({ ...draft, steps: draft.steps.filter((_, j) => j !== i) });
  const input = "border rounded px-2 py-1 text-sm";

  return (
    <div className="bg-white border rounded-lg p-5 space-y-4">
      <div className="grid sm:grid-cols-2 gap-3">
        <label className="text-xs text-gray-500">Name
          <input value={draft.name} disabled={!draft.isNew} onChange={(e) => setDraft({ ...draft, name: e.target.value.toLowerCase() })}
            placeholder="my-pipeline" className={`${input} w-full mt-1 font-mono disabled:bg-gray-50`} />
        </label>
        <label className="text-xs text-gray-500">Starts at
          <select value={draft.start} onChange={(e) => setDraft({ ...draft, start: e.target.value })} className={`${input} w-full mt-1`}>
            {ids.map((id) => <option key={id}>{id}</option>)}
          </select>
        </label>
      </div>
      <label className="block text-xs text-gray-500">Description
        <input value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })}
          placeholder="What this pipeline is for" className={`${input} w-full mt-1`} />
      </label>

      <div className="space-y-3">
        {draft.steps.map((s, i) => {
          const kind = KINDS[s.kind];
          return (
            <div key={i} className="border rounded p-3 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <input value={s.id} onChange={(e) => setStep(i, { id: e.target.value })} className={`${input} w-32 font-mono`} />
                <select value={s.kind} onChange={(e) => setStep(i, { kind: e.target.value as PipelineStep["kind"], edges: {}, options: {} })} className={input}>
                  {Object.keys(KINDS).map((k) => <option key={k}>{k}</option>)}
                </select>
                {kind.model && (
                  <select value={s.model ?? "main"} onChange={(e) => setStep(i, { model: e.target.value })} className={input}>
                    {MODELS.map((m) => <option key={m}>{m}</option>)}
                  </select>
                )}
                <span className="text-xs text-gray-400">{kind.about}</span>
                <button onClick={() => removeStep(i)} className="ml-auto text-xs text-red-500 hover:underline">Remove</button>
              </div>
              <div className="flex flex-wrap gap-3">
                {kind.outcomes.map((o) => (
                  <label key={o} className="text-xs text-gray-500">{OUTCOME_WORDS[o]} →{" "}
                    <select value={s.edges[o] ?? "done"} onChange={(e) => setStep(i, { edges: { ...s.edges, [o]: e.target.value } })} className={input}>
                      {[...ids.filter((id) => id !== s.id), "done"].map((to) => <option key={to}>{to}</option>)}
                    </select>
                  </label>
                ))}
                {kind.options.includes("undo") && (
                  <label className="text-xs text-gray-500 flex items-center gap-1">
                    <input type="checkbox" checked={!!s.options.undo} onChange={(e) => setStep(i, { options: { ...s.options, undo: e.target.checked } })} />
                    start from the original code
                  </label>
                )}
                {kind.options.includes("budget_usd") && (
                  <label className="text-xs text-gray-500">budget $
                    <input type="number" step="0.01" value={String(s.options.budget_usd ?? "")} className={`${input} w-20 ml-1`}
                      onChange={(e) => setStep(i, { options: { ...s.options, budget_usd: e.target.value === "" ? "" : Number(e.target.value) } })} />
                  </label>
                )}
                {kind.options.includes("timeout_hours") && (
                  <label className="text-xs text-gray-500">wait hours
                    <input type="number" value={String(s.options.timeout_hours ?? "")} className={`${input} w-20 ml-1`}
                      onChange={(e) => setStep(i, { options: { ...s.options, timeout_hours: e.target.value === "" ? "" : Number(e.target.value) } })} />
                  </label>
                )}
                {kind.options.includes("run") && (
                  <label className="text-xs text-gray-500 flex-1">command
                    <input value={String(s.options.run ?? "")} placeholder="npm run lint" className={`${input} w-full font-mono`}
                      onChange={(e) => setStep(i, { options: { ...s.options, run: e.target.value } })} />
                  </label>
                )}
              </div>
            </div>
          );
        })}
        <button onClick={addStep} className="text-sm text-indigo-600 hover:underline">+ Add a step</button>
      </div>

      <Map steps={draft.steps} start={draft.start} />
      {error && <p className="text-sm text-red-600">{error}</p>}
      <div className="flex gap-3">
        <button onClick={onSave} disabled={saving || !draft.name} className="bg-indigo-600 text-white text-sm px-3 py-1.5 rounded-full font-medium hover:bg-indigo-700 disabled:opacity-50">
          {saving ? "Checking…" : "Save"}
        </button>
        <button onClick={onCancel} className="text-sm text-gray-500 hover:text-gray-800">Cancel</button>
      </div>
    </div>
  );
}
