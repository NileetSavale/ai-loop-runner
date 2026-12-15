import type { AgentEvent, RepoMap, Session, SessionDetail, AnalyticsSummary, ChatSession, ChatSessionDetail, Pipeline, PipelineDoc } from "./types";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function browserToken(): Promise<string> {
  try {
    const { getSupabase } = await import("./supabase");
    const { data } = await getSupabase().auth.getSession();
    return data.session?.access_token ?? "";
  } catch {
    return "";
  }
}

export function createApi(base: string, getToken: () => Promise<string>) {
  async function authHeaders(): Promise<Record<string, string>> {
    const token = await getToken();
    return token ? { Authorization: `Bearer ${token}` } : {};
  }

  async function get<T>(path: string): Promise<T> {
    const res = await fetch(`${base}${path}`, { headers: await authHeaders() });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  }

  async function post<T>(path: string, body: unknown): Promise<T> {
    const res = await fetch(`${base}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...await authHeaders() },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  }

  async function del(path: string): Promise<void> {
    await fetch(`${base}${path}`, { method: "DELETE", headers: await authHeaders() });
  }

  // The server's reason when it refuses ({"detail": "..."}), else the status
  async function put<T>(path: string, body: unknown): Promise<T> {
    const res = await fetch(`${base}${path}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", ...await authHeaders() },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? `Error ${res.status}`);
    return res.json();
  }

  return {
    sessions: {
      list: () => get<Session[]>("/sessions"),
      get: (id: string) => get<SessionDetail>(`/sessions/${id}`),
      create: (body: unknown) => post<{ id: string }>("/sessions", body),
      stop: (id: string) => post<void>(`/sessions/${id}/stop`, {}),
      delete: (id: string) => del(`/sessions/${id}`),
      map: (id: string) => get<RepoMap>(`/sessions/${id}/map`),
      events: (id: string) => get<AgentEvent[]>(`/sessions/${id}/events`),
      diff: async (id: string) => {
        const res = await fetch(`${base}/sessions/${id}/diff`, { headers: await authHeaders() });
        if (!res.ok) throw new Error(await res.text());
        return res.text();
      },
      repoMap: (repoPath: string) => get<RepoMap>(`/repo-map?repo_path=${encodeURIComponent(repoPath)}`),
    },
    analytics: {
      summary: () => get<AnalyticsSummary>("/analytics/summary"),
      costOverTime: () => get<{ date: string; cost_usd: number }[]>("/analytics/cost-over-time"),
      iterationDistribution: () => get<{ iterations: number; count: number }[]>("/analytics/iteration-distribution"),
      successRate: () => get<{ passed: number; failed: number; stopped: number }>("/analytics/success-rate"),
      topTasks: () => get<{ name: string; total_cost_usd: number; total_tokens: number; id: string }[]>("/analytics/top-tasks"),
    },
    testGen: {
      detectStack: (repo_path: string) =>
        get<{ stack: string }>(`/test-gen/detect-stack?repo_path=${encodeURIComponent(repo_path)}`),
      generate: (body: {
        description: string;
        repo_path: string;
        tech_stack?: string;
        context_files?: string[];
        model: string;
      }) => post<{
        test_files: { path: string; content: string }[];
        verify_command: string;
        implementation_spec: string;
      }>("/test-gen/generate", body),
      applyAndStart: (body: {
        repo_path: string;
        test_files: { path: string; content: string }[];
        verify_command: string;
        implementation_spec: string;
        session_name: string;
        model: string;
        max_iterations: number;
      }) => post<{ session_id: string }>("/test-gen/apply-and-start", body),
    },
    keys: {
      list: () => get<{ id: string; provider: string; label: string; created_at: string }[]>("/keys"),
      models: () => get<Record<string, { id: string; name: string }[]>>("/keys/models"),
      add: (body: { provider: string; api_key: string; label?: string }) => post<{ id: string; provider: string }>("/keys", body),
      delete: (id: string) => del(`/keys/${id}`),
    },
    pipelines: {
      list: () => get<Pipeline[]>("/pipelines"),
      save: (name: string, doc: PipelineDoc) => put<Pipeline>(`/pipelines/${encodeURIComponent(name)}`, doc),
      delete: (name: string) => del(`/pipelines/${encodeURIComponent(name)}`),
      share: (name: string, shared: boolean) => put<{ name: string; shared: boolean }>(`/pipelines/${encodeURIComponent(name)}/sharing`, { shared }),
    },
    jira: {
      code: () => post<{ code: string; expires_at: string }>("/integrations/jira/code", {}),
      links: () => get<{ id: string; site: string; created_at: string }[]>("/integrations/jira"),
      unlink: (id: string) => del(`/integrations/jira/${id}`),
      request: (token: string) => get<{ site: string }>(`/integrations/jira/request/${encodeURIComponent(token)}`),
      accept: (token: string) => post<{ linked: boolean; site: string }>(`/integrations/jira/request/${encodeURIComponent(token)}/accept`, {}),
    },
    chat: {
      list: () => get<ChatSession[]>("/chat-sessions"),
      get: (id: string) => get<ChatSessionDetail>(`/chat-sessions/${id}`),
      create: (body: unknown) => post<ChatSession>("/chat-sessions", body),
      send: (id: string, body: { prompt: string; files_context?: string[] }) =>
        post<{ message_id: string; loop_session_id: string }>(`/chat-sessions/${id}/messages`, body),
    },
  };
}

export const api = createApi(BASE, browserToken);

export const WS_BASE = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000";

// The backend expects the JWT as the first message (empty in local anonymous mode)
export function authedSocket(path: string): WebSocket {
  const ws = new WebSocket(`${WS_BASE}${path}`);
  ws.onopen = async () => ws.send(await browserToken());
  return ws;
}
