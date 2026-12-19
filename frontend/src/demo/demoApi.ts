import { ApiError, type Api } from "@/lib/api";
import type { Analysis, Comparison, Dashboard, GraphData, HistoryRow, Project, ProjectDetail, Report, Scenario, Step } from "@/lib/types";
import rec from "./recorded.json";

type Recorded = {
  samples: { project: { name: string; description: string }; scenarios: Scenario[] };
  scenario_runs: Record<string, string>;
  analyses: Record<string, { analysis: Analysis; report: Report; graph: GraphData }>;
  health: { status: string; database: string; github_token_configured: boolean };
  dashboard: Dashboard;
  projects: Project[];
  project: ProjectDetail;
  project_analyses: Analysis[];
  recent: Analysis[];
  history: HistoryRow[];
  comparisons: Record<string, Comparison>;
  sample_graph: GraphData;
  diffs: Record<string, string>;
  github_status: { token_configured: boolean; note: string };
};
const R = rec as unknown as Recorded;
const LOCAL_ONLY = "This live page replays results recorded from the real DependenX engine. Run the app on your laptop (bash start.sh) to analyze your own repos, diffs and pull requests.";
const STEP_MS = 380;

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const wait = (ms = 120) => new Promise((r) => setTimeout(r, ms));
const runs = new Map<string, { source: string; started: number }>();
let seq = 0;

function view(id: string): Analysis {
  const run = runs.get(id);
  const base = R.analyses[run?.source ?? id];
  if (!base) throw new ApiError(404, "Analysis not found");
  const a = clone(base.analysis);
  if (!run) return a;
  a.id = id;
  const now = Date.now();
  const n = a.steps.length;
  const done = Math.min(n, Math.floor((now - run.started) / STEP_MS));
  a.created_at = a.started_at = new Date(run.started).toISOString();
  if (done < n) {
    a.status = "running";
    a.risk_score = a.risk_level = null;
    a.summary = null;
    a.finished_at = null;
    a.steps = a.steps.map((s: Step, i) => ({ ...s, status: i < done ? "done" : i === done ? "running" : "pending", detail: i < done ? s.detail : null }));
  } else {
    a.finished_at = new Date(run.started + n * STEP_MS).toISOString();
  }
  return a;
}

const titles = new Map<string, string>();
const sources = new Map<string, string | undefined>();

function start(source: string, title?: string, sourceService?: string): Analysis {
  const id = `AN-DEMO${String(++seq).padStart(4, "0")}`;
  runs.set(id, { source, started: Date.now() });
  if (title) titles.set(id, title);
  sources.set(id, sourceService);
  return decorate(view(id));
}

function decorate(a: Analysis): Analysis {
  if (titles.has(a.id)) a.title = titles.get(a.id)!;
  if (sources.has(a.id)) a.source_service = sources.get(a.id) ?? null;
  return a;
}

const sourceOf = (id: string) => runs.get(id)?.source ?? id;

/** Recorded history plus anything replayed in this tab, newest first. */
function history(): HistoryRow[] {
  const replayed = [...runs.keys()].reverse().map((id): HistoryRow | null => {
    const base = R.history.find((h) => h.analysis_id === sourceOf(id));
    const a = decorate(view(id));
    return base ? { ...base, analysis_id: id, title: a.title, created_at: a.created_at, status: a.status, source_service: a.source_service ?? null } : null;
  });
  return [...replayed.filter((x) => x != null), ...clone(R.history)];
}

function diffBranch(text: string): string | undefined {
  const t = text.trim();
  return Object.keys(R.diffs).find((b) => R.diffs[b].trim() === t);
}

const local = async (): Promise<never> => {
  await wait();
  throw new ApiError(400, LOCAL_ONLY);
};

export const demoApi: Api = {
  health: async () => R.health,
  authConfig: async () => ({ google_client_id: "", google_enabled: false, require_login: false }),
  me: async () => ({ user: null }),
  googleLogin: async () => {
    throw new ApiError(400, "Google sign-in works on the live site, not in this recorded demo.");
  },
  logout: async () => undefined,
  dashboard: async () => (await wait(), clone(R.dashboard)),
  projects: async () => (await wait(), clone(R.projects)),
  project: async (id) => {
    await wait();
    if (id !== R.project.id) throw new ApiError(404, "Project not found");
    return clone(R.project);
  },
  createProject: async (body) => (body.source === "sample" ? clone(R.project) : local()),
  deleteProject: local,
  upload: local,
  rescan: async () => clone(R.project),
  projectAnalyses: async () => clone(R.project_analyses),
  analyze: async (_id, body) => {
    await wait(200);
    let branch: string | undefined;
    if (body.mode === "branches") {
      if (body.base_ref !== "main") throw new ApiError(400, "In the live demo, compare a scenario branch against main.");
      branch = body.head_ref;
    } else if (body.mode === "diff") {
      branch = diffBranch(body.diff ?? "");
      if (!branch) throw new ApiError(400, "The live demo can only replay the four sample diffs (use the load buttons). " + LOCAL_ONLY);
    } else {
      return local();
    }
    const source = branch && R.scenario_runs[branch];
    if (!source) throw new ApiError(400, "That branch has no recorded result in the live demo.");
    return start(source, body.title, body.source_service);
  },
  analyses: async () => clone(R.recent),
  analysis: async (id) => (await wait(60), decorate(view(id))),
  report: async (id) => {
    const r = clone(R.analyses[sourceOf(id)].report);
    if (sources.get(id)) r.meta = { ...r.meta, source_service: sources.get(id) };
    return r;
  },
  graph: async (id) => clone(R.analyses[sourceOf(id)].graph),
  deleteAnalysis: local,
  samples: async () => clone(R.samples),
  installSample: async () => clone(R.project),
  sampleGraph: async () => clone(R.sample_graph),
  sampleDiff: async (branch) => ({ branch, diff: R.diffs[branch] ?? "" }),
  githubStatus: async () => ({ token_configured: false, note: LOCAL_ONLY }),
  githubPulls: local,
  uploadChange: async (file, opts) => {
    await wait(250);
    if (file.name.toLowerCase().endsWith(".zip")) return local();
    const branch = diffBranch(await file.text());
    const source = branch && R.scenario_runs[branch];
    if (!source) throw new ApiError(400, "The live demo can only replay the four prepared Online Boutique diffs. " + LOCAL_ONLY);
    const a = start(source, `Uploaded diff: ${file.name}`, opts.source_service);
    return { kind: "analysis", project_id: R.project.id, analysis_id: a.id, status: a.status };
  },
  history: async () => (await wait(), { analyses: history() }),
  compare: async (a, b) => {
    await wait();
    const c = R.comparisons[`${sourceOf(a)}|${sourceOf(b)}`];
    if (!c) throw new ApiError(400, sourceOf(a) === sourceOf(b) ? "Those two are replays of the same recorded analysis, so they are identical." : "No recorded comparison for those two.");
    const out = clone(c);
    const rows = history();
    const fix = (x: Comparison["a"], id: string) => ({ ...x, ...(rows.find((r) => r.analysis_id === id) ?? {}), headline: x.headline });
    out.a = fix(out.a, a);
    out.b = fix(out.b, b);
    return out;
  },
  reportUrl: () => "",
};
