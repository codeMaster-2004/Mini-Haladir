import type {
  CanonicalState,
  DecisionSummary,
  LearnedRule,
  OptimizeResponse,
  OverrideType,
} from "./types";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Request failed: ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  state: () => request<CanonicalState>("/api/warehouse/state"),
  start: () => request<CanonicalState>("/api/simulation/start", { method: "POST" }),
  pause: () => request<CanonicalState>("/api/simulation/pause", { method: "POST" }),
  advance: (minutes = 5) =>
    request<CanonicalState>("/api/simulation/advance", {
      method: "POST",
      body: JSON.stringify({ minutes }),
    }),
  reset: () => request<CanonicalState>("/api/simulation/reset", { method: "POST" }),
  disrupt: (kind = "afternoon_volume_spike") =>
    request<CanonicalState>("/api/simulation/disruption", {
      method: "POST",
      body: JSON.stringify({ kind }),
    }),
  optimize: () => request<OptimizeResponse>("/api/optimize", { method: "POST", body: "{}" }),
  override: (body: { type: OverrideType; label: string; zone_id?: string; worker_id?: string; note?: string }) =>
    request<OptimizeResponse & { impact: string | null; override: { label: string } }>("/api/override", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  accept: (action = "accepted") =>
    request<DecisionSummary & { payload: unknown }>("/api/decisions/accept", {
      method: "POST",
      body: JSON.stringify({ action }),
    }),
  decisions: () => request<{ items: DecisionSummary[] }>("/api/decisions"),
  decision: (id: string) => request<DecisionSummary & { payload: Record<string, unknown> }>(`/api/decisions/${id}`),
  feedback: () =>
    request<{
      stats: Record<string, number>;
      rules: LearnedRule[];
      learner: string;
    }>("/api/feedback"),
  acceptRule: (id: string) => request<LearnedRule>(`/api/feedback/rules/${id}/accept`, { method: "POST" }),
  rejectRule: (id: string) => request<LearnedRule>(`/api/feedback/rules/${id}/reject`, { method: "POST" }),
  integrations: () => request<{ sources: Array<Record<string, unknown>>; graph: unknown; note: string }>("/api/integrations"),
};
