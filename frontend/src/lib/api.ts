import type { Analysis, AuthConfig, AuthUser, Comparison, Dashboard, GraphData, HistoryRow, Project, ProjectDetail, Report, Scenario } from "./types";

/** VITE_API_BASE_URL (the blueprint's name) or VITE_API_URL; empty means same origin (the Vite proxy in dev). */
const BASE = ((import.meta.env.VITE_API_BASE_URL ?? import.meta.env.VITE_API_URL) as string | undefined)?.replace(/\/$/, "") ?? "";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, init);
  } catch {
    throw new ApiError(0, "Cannot reach the DependenX API. Is the backend running on port 8000?");
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  const data = text ? JSON.parse(text) : undefined;
  if (!res.ok) {
    const detail = data?.detail;
    const msg = Array.isArray(detail) ? detail.map((d: { msg: string }) => d.msg).join("; ") : detail || res.statusText;
    throw new ApiError(res.status, msg);
  }
  return data as T;
}

const json = (body: unknown): RequestInit => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

const realApi = {
  health: () => request<{ status: string; database: string; github_token_configured: boolean; ai?: string }>("/api/health"),
  dashboard: () => request<Dashboard>("/api/dashboard"),
  projects: () => request<Project[]>("/api/projects"),
  project: (id: number) => request<ProjectDetail>(`/api/projects/${id}`),
  createProject: (body: { name: string; description?: string; source: "empty" | "sample" | "github"; github_repo?: string }) =>
    request<ProjectDetail>("/api/projects", json(body)),
  deleteProject: (id: number) => request<void>(`/api/projects/${id}`, { method: "DELETE" }),
  upload: (id: number, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<ProjectDetail>(`/api/projects/${id}/upload`, { method: "POST", body: fd });
  },
  rescan: (id: number) => request<ProjectDetail>(`/api/projects/${id}/rescan`, { method: "POST" }),
  projectAnalyses: (id: number) => request<Analysis[]>(`/api/projects/${id}/analyses`),
  analyze: (id: number, body: { mode: "branches" | "diff" | "github"; base_ref?: string; head_ref?: string; diff?: string; pr?: string; github_repo?: string; title?: string; source_service?: string }) =>
    request<Analysis>(`/api/projects/${id}/analyze`, json(body)),
  analyses: (limit = 50) => request<Analysis[]>(`/api/analyses?limit=${limit}`),
  analysis: (id: string) => request<Analysis>(`/api/analyses/${id}`),
  report: (id: string) => request<Report>(`/api/analyses/${id}/report`),
  graph: (id: string) => request<GraphData>(`/api/analyses/${id}/graph`),
  deleteAnalysis: (id: string) => request<void>(`/api/analyses/${id}`, { method: "DELETE" }),
  samples: () => request<{ project: { name: string; description: string }; scenarios: Scenario[] }>("/api/samples"),
  installSample: () => request<ProjectDetail>("/api/samples/install", { method: "POST" }),
  sampleGraph: () => request<GraphData>("/api/samples/graph"),
  sampleDiff: (branch: string) => request<{ branch: string; diff: string }>(`/api/samples/diff?branch=${encodeURIComponent(branch)}`),
  githubStatus: () => request<{ token_configured: boolean; note: string }>("/api/github/status"),
  githubPulls: (owner: string, name: string) =>
    request<{ pulls: { number: number; title: string; head: string; base: string; user: string; url: string }[]; branches: string[] }>(`/api/github/${owner}/${name}/pulls`),
  /** POST /api/repositories/upload: a .zip creates or refreshes a project, a .diff/.patch starts an analysis. */
  uploadChange: (file: File, opts: { project_id?: number; name?: string; source_service?: string }) => {
    const fd = new FormData();
    fd.append("file", file);
    if (opts.project_id != null) fd.append("project_id", String(opts.project_id));
    if (opts.name) fd.append("name", opts.name);
    if (opts.source_service) fd.append("source_service", opts.source_service);
    return request<{ kind: "repository"; project_id: number; project: ProjectDetail } | { kind: "analysis"; project_id: number; analysis_id: string; status: string }>(
      "/api/repositories/upload",
      { method: "POST", body: fd },
    );
  },
  history: () => request<{ analyses: HistoryRow[] }>("/api/history"),
  compare: (a: string, b: string) => request<Comparison>(`/api/history/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`),
  authConfig: () => request<AuthConfig>("/api/auth/config"),
  me: () => request<{ user: AuthUser | null }>("/api/auth/me", { credentials: "include" }),
  /** Sends the Google ID token from Google Identity Services; the server sets an HttpOnly session cookie. */
  googleLogin: (credential: string) => request<{ user: AuthUser }>("/api/auth/google", { ...json({ credential }), credentials: "include" }),
  logout: () => request<void>("/api/auth/logout", { method: "POST", credentials: "include" }),
  reportUrl: (id: string, format: "pdf" | "json") => `${BASE}/api/analyses/${id}/report?format=${format}${format === "json" ? "&download=true" : ""}`,
};

export type Api = typeof realApi;

/** Built with VITE_DEMO=1: a static page that replays results recorded from the real engine. */
export const IS_DEMO = import.meta.env.VITE_DEMO === "1";

let _api: Api = realApi;
export function installApi(a: Api) {
  _api = a;
}
export const api: Api = new Proxy({} as Api, { get: (_t, k: keyof Api) => _api[k] });
