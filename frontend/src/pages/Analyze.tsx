import { ClipboardPaste, CloudUpload, FileArchive, GitBranch, GitPullRequest, Sparkles, Zap } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ErrorNote, PageHeader, Scribble, Spinner, useReveal } from "@/components/common";
import { UploadZipButton } from "@/components/ProjectActions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import type { ProjectDetail, Scenario } from "@/lib/types";
import { cn } from "@/lib/utils";

type Mode = "upload" | "scenario" | "branches" | "diff" | "github" | "zip";

const MODES: { key: Mode; label: string; icon: typeof GitBranch; note: string; group: "B" | "A" }[] = [
  { key: "upload", label: "Upload changes", icon: CloudUpload, note: "ZIP repository or .diff", group: "B" },
  { key: "scenario", label: "Prepared scenarios", icon: Sparkles, note: "ShopLite sample, one click", group: "B" },
  { key: "diff", label: "Paste a diff", icon: ClipboardPaste, note: "git diff output", group: "B" },
  { key: "branches", label: "Compare branches", icon: GitBranch, note: "base ← head", group: "A" },
  { key: "github", label: "GitHub repository", icon: GitPullRequest, note: "branch, commit or PR", group: "A" },
  { key: "zip", label: "Add a ZIP to this project", icon: FileArchive, note: "repo with .git", group: "A" },
];

export default function Analyze() {
  const params = useParams();
  const nav = useNavigate();
  const projects = useLoad(() => api.projects(), []);
  const samples = useLoad(() => api.samples(), []);
  const gh = useLoad(() => api.githubStatus(), []);
  const [pid, setPid] = useState<number | null>(params.id ? Number(params.id) : null);
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [mode, setMode] = useState<Mode>("scenario");
  const [base, setBase] = useState("");
  const [head, setHead] = useState("");
  const [diff, setDiff] = useState("");
  const [pr, setPr] = useState("");
  const [repo, setRepo] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [source, setSource] = useState("");
  const [drag, setDrag] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  useReveal([project, mode]);

  // Default to the sample project, or the first one.
  useEffect(() => {
    if (pid != null || !projects.data?.length) return;
    setPid((projects.data.find((p) => p.source_type === "sample") ?? projects.data[0]).id);
  }, [projects.data, pid]);

  useEffect(() => {
    if (pid == null) return;
    setProject(null);
    api
      .project(pid)
      .then((p) => {
        setProject(p);
        setRepo(p.github_repo ?? "");
        const b = p.default_branch && p.branches.includes(p.default_branch) ? p.default_branch : p.branches[0] ?? "";
        setBase(b);
        setHead(p.branches.find((x) => x !== b) ?? "");
        setSource("");
        setMode((m) => (m === "upload" ? m : p.source_type === "sample" ? "upload" : p.source_type === "github" ? "github" : p.is_git ? "branches" : p.file_count ? "diff" : "zip"));
      })
      .catch((e: Error) => setErr(e.message));
  }, [pid]);

  const isSample = project?.source_type === "sample";
  const modes = useMemo(() => MODES.filter((m) => (m.key !== "scenario" || isSample) && (m.key !== "zip" || !isSample)), [isSample]);

  async function start(body: Parameters<typeof api.analyze>[1], key: string) {
    if (!project) return;
    setBusy(key);
    setErr(null);
    try {
      const a = await api.analyze(project.id, { ...body, source_service: source || undefined });
      nav(`/analyses/${a.id}`);
    } catch (e) {
      setErr((e as Error).message);
      setBusy(null);
    }
  }

  /** Option B from the blueprint: a .zip becomes a project, a .diff is analysed against the chosen project. */
  async function uploadFile(file: File) {
    const name = file.name.toLowerCase();
    if (!/\.(zip|diff|patch|txt)$/.test(name)) {
      setErr("Choose a .zip repository or a .diff / .patch file.");
      return;
    }
    setBusy("upload");
    setErr(null);
    try {
      const out = await api.uploadChange(file, name.endsWith(".zip") ? { name: file.name.replace(/\.zip$/i, "") } : { project_id: project?.id, source_service: source || undefined });
      if (out.kind === "analysis") {
        nav(`/analyses/${out.analysis_id}`);
        return;
      }
      projects.reload();
      setPid(out.project_id);
      setMode(out.project.is_git && out.project.branches.length > 1 ? "branches" : "diff");
      setBusy(null);
    } catch (e) {
      setErr((e as Error).message);
      setBusy(null);
    }
  }

  function submit() {
    if (mode === "branches") start({ mode: "branches", base_ref: base, head_ref: head }, "go");
    else if (mode === "diff") start({ mode: "diff", diff }, "go");
    else if (mode === "github") start({ mode: "github", pr: pr || undefined, github_repo: repo || undefined, base_ref: pr ? undefined : base || undefined, head_ref: pr ? undefined : head || undefined }, "go");
  }

  const canSubmit =
    (mode === "branches" && base && head && base !== head) || (mode === "diff" && diff.trim().length > 0) || (mode === "github" && (repo || project?.github_repo) && (pr || (base && head)));

  return (
    <div>
      <PageHeader
        eyebrow="02 · repository connection"
        title={
          <>
            What did you <span className="italic text-direct">change?</span>
          </>
        }
        description="Upload a ZIP repository or a git diff, pick the service you changed, and submit. Or compare two branches or a GitHub pull request. Nothing you upload is executed."
        actions={
          projects.data && projects.data.length > 0 ? (
            <div className="w-72">
              <Select value={pid ?? ""} onChange={(e) => setPid(Number(e.target.value))} aria-label="Project">
                {projects.data.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </Select>
            </div>
          ) : undefined
        }
      />

      {projects.error && <ErrorNote>{projects.error}</ErrorNote>}
      {projects.data?.length === 0 && (
        <ErrorNote>
          No projects yet. <button className="underline" onClick={async () => setPid((await api.installSample()).id)}>Open the ShopLite sample</button> to try it.
        </ErrorNote>
      )}
      {!project && pid != null && !err && <Spinner className="size-6" />}

      {project && (
        <div className="grid gap-6 lg:grid-cols-[250px_1fr]">
          <nav className="flex gap-2 overflow-x-auto lg:flex-col">
            <div className="hidden font-mono text-[10.5px] uppercase tracking-[0.16em] text-muted lg:block">option B · upload code changes</div>
            {modes.map((m, i) => (
              <div key={m.key} className="contents">
                {i > 0 && modes[i - 1].group !== m.group && (
                  <div className="mt-3 hidden font-mono text-[10.5px] uppercase tracking-[0.16em] text-muted lg:block">option A · git and GitHub</div>
                )}
              <button
                key={m.key}
                onClick={() => setMode(m.key)}
                className={cn(
                  "rise group flex min-w-44 items-center gap-3 rounded-xl border-[1.5px] px-3.5 py-3 text-left transition-all duration-200",
                  mode === m.key ? "border-ink bg-ink text-bg shadow-[3px_3px_0_var(--color-brand)]" : "border-line-strong bg-panel hover:-translate-y-0.5 hover:border-ink",
                )}
                style={{ ["--d" as string]: `${i * 50}ms` }}>
                <m.icon className="size-4 shrink-0 transition-transform group-hover:rotate-[-10deg]" />
                <span>
                  <span className="block text-[14px] font-medium">{m.label}</span>
                  <span className={cn("block font-mono text-[10.5px]", mode === m.key ? "text-bg/60" : "text-subtle")}>{m.note}</span>
                </span>
              </button>
              </div>
            ))}
          </nav>

          <div key={mode} className="rise min-w-0">
            {mode !== "zip" && project.services.length > 0 && (
              <div className="mb-5 flex flex-wrap items-center gap-3">
                <Label className="mb-0">Source service (the one you changed)</Label>
                <div className="w-64">
                  <Select value={source} onChange={(e) => setSource(e.target.value)} aria-label="Source service">
                    <option value="">detect it from the diff</option>
                    {project.services.map((sv) => (
                      <option key={sv.key} value={sv.key}>
                        {sv.name}
                      </option>
                    ))}
                  </Select>
                </div>
                <span className="text-[12px] text-muted">Optional. DependenX warns if the diff touches a different service.</span>
              </div>
            )}

            {mode === "upload" && (
              <div>
                <div
                  role="button"
                  tabIndex={0}
                  onClick={() => fileRef.current?.click()}
                  onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && fileRef.current?.click()}
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDrag(true);
                  }}
                  onDragLeave={() => setDrag(false)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setDrag(false);
                    const f = e.dataTransfer.files?.[0];
                    if (f) uploadFile(f);
                  }}
                  className={cn(
                    "sheet group grid cursor-pointer place-items-center border-dashed px-6 py-14 text-center transition-all",
                    drag ? "-translate-y-1 bg-lime shadow-[6px_6px_0_var(--color-ink)]" : "hover:-translate-y-0.5 hover:bg-lime/40",
                  )}>
                  {busy === "upload" ? <Spinner className="size-8 text-fg" /> : <CloudUpload className="size-10 transition-transform duration-500 group-hover:-translate-y-1 group-hover:rotate-[-8deg]" />}
                  <div className="mt-4 font-display text-[34px] leading-none">{busy === "upload" ? "Uploading…" : "Drop a ZIP or a diff here"}</div>
                  <p className="mt-3 max-w-lg text-[14px] text-muted">
                    A <strong className="text-fg">.zip</strong> becomes a new project (max 50 MB; include .git to compare branches). A <strong className="text-fg">.diff</strong> or{" "}
                    <strong className="text-fg">.patch</strong> is analysed against <strong className="text-fg">{project.name}</strong> straight away.
                  </p>
                  <input ref={fileRef} type="file" accept=".zip,.diff,.patch,.txt" className="hidden" onChange={(e) => e.target.files?.[0] && uploadFile(e.target.files[0])} />
                </div>
                {isSample && samples.data && (
                  <div className="mt-5 flex flex-wrap items-center gap-2">
                    <Scribble className="text-lg">no diff handy? use a prepared one:</Scribble>
                    {samples.data.scenarios.map((sc) => (
                      <button
                        key={sc.branch}
                        disabled={busy != null}
                        onClick={async () => {
                          const d = (await api.sampleDiff(sc.branch)).diff;
                          uploadFile(new File([d], `${sc.overlay}.diff`, { type: "text/x-diff" }));
                        }}
                        className="rounded-full border border-line-strong bg-panel px-3 py-1 font-mono text-[11px] transition-all hover:-translate-y-0.5 hover:border-ink hover:bg-lime disabled:opacity-50">
                        {sc.overlay}.diff
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
            {mode === "scenario" && samples.data && (
              <div>
                <div className="mb-4 flex items-center gap-3">
                  <h2 className="font-display text-3xl">Four changes, ready to run</h2>
                  <Scribble className="text-lg">pick one →</Scribble>
                </div>
                <div className="grid gap-4 md:grid-cols-2">
                  {samples.data.scenarios.map((s: Scenario, i) => (
                    <button
                      key={s.branch}
                      disabled={busy != null}
                      onClick={() => start({ mode: "branches", base_ref: "main", head_ref: s.branch, title: s.title }, s.branch)}
                      className="reveal sheet sheet-hover group flex flex-col items-start p-5 text-left disabled:opacity-60"
                      style={{ ["--d" as string]: `${i * 70}ms` }}>
                      <div className="flex w-full items-center justify-between">
                        <Badge tone={s.expected_level === "HIGH" ? "red" : s.expected_level === "MEDIUM" ? "orange" : "green"}>
                          expected: {s.expected_level ?? (s.expected === "breaking" ? "breaking" : "low risk")}
                        </Badge>
                        <span className="font-mono text-[10.5px] text-subtle">0{i + 1}</span>
                      </div>
                      <div className="mt-4 font-display text-[28px] leading-[1.05]">{s.title}</div>
                      <code className="mt-3 font-mono text-[11.5px] text-muted">{s.branch}</code>
                      <span className="mt-5 inline-flex items-center gap-2 rounded-full border-[1.5px] border-ink px-3 py-1 text-[13px] font-medium transition-all group-hover:bg-lime">
                        {busy === s.branch ? <Spinner className="size-3.5 text-fg" /> : <Zap className="size-3.5" />}
                        {busy === s.branch ? "Starting…" : "Analyze impact"}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {mode === "zip" && (
              <Card className="p-6">
                <h2 className="font-display text-3xl">Upload the repository</h2>
                <p className="mt-2 max-w-xl text-[14px] text-muted">
                  Zip the repository folder, <strong className="text-fg">including its .git folder</strong>, so DependenX can compare branches. Without .git you can still paste a diff against it. Max 50 MB, nothing in it is executed.
                </p>
                <div className="mt-5 flex items-center gap-3">
                  {isSample ? (
                    <span className="text-[13px] text-muted">The sample project already has its repository. Choose another project to upload.</span>
                  ) : (
                    <UploadZipButton
                      project={project}
                      variant="default"
                      onDone={(p) => {
                        setProject(p);
                        setMode(p.is_git && p.branches.length > 1 ? "branches" : "diff");
                        const b = p.default_branch && p.branches.includes(p.default_branch) ? p.default_branch : p.branches[0] ?? "";
                        setBase(b);
                        setHead(p.branches.find((x) => x !== b) ?? "");
                      }}
                    />
                  )}
                </div>
              </Card>
            )}

            {(mode === "branches" || mode === "diff" || mode === "github") && (
              <Card className="p-6">
                {mode === "branches" &&
                  (project.is_git && project.branches.length > 1 ? (
                    <div className="grid items-end gap-4 md:grid-cols-[1fr_auto_1fr]">
                      <div>
                        <Label>Base (what's deployed)</Label>
                        <Select value={base} onChange={(e) => setBase(e.target.value)}>
                          {project.branches.map((b) => (
                            <option key={b}>{b}</option>
                          ))}
                        </Select>
                      </div>
                      <span className="hidden pb-2 font-display text-3xl italic text-muted md:block">←</span>
                      <div>
                        <Label>Head (the change)</Label>
                        <Select value={head} onChange={(e) => setHead(e.target.value)}>
                          <option value="">choose a branch</option>
                          {project.branches.map((b) => (
                            <option key={b}>{b}</option>
                          ))}
                        </Select>
                      </div>
                    </div>
                  ) : (
                    <p className="text-[14px] text-muted">This project has no git history with two branches. Upload a ZIP that includes the .git folder, or paste a diff.</p>
                  ))}

                {mode === "diff" && (
                  <div>
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <Label className="mb-0">Unified diff (output of git diff), applied to the project's current files</Label>
                      {isSample && samples.data && (
                        <div className="flex flex-wrap gap-1.5">
                          {samples.data.scenarios.map((s) => (
                            <button
                              key={s.branch}
                              onClick={async () => setDiff((await api.sampleDiff(s.branch)).diff)}
                              className="rounded-full border border-line-strong px-2.5 py-0.5 font-mono text-[10.5px] transition-all hover:border-ink hover:bg-lime">
                              load {s.overlay}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                    <Textarea value={diff} onChange={(e) => setDiff(e.target.value)} className="min-h-72" placeholder={"diff --git a/services/payment_service/openapi.yaml b/services/payment_service/openapi.yaml\n--- a/...\n+++ b/...\n@@ ..."} spellCheck={false} />
                    {!project.file_count && <p className="mt-2 text-[13px] text-direct">This project has no files yet, so a diff has nothing to apply to. Upload a ZIP first.</p>}
                  </div>
                )}

                {mode === "github" && (
                  <div className="space-y-4">
                    <div className="grid gap-4 md:grid-cols-2">
                      <div>
                        <Label>Repository</Label>
                        <Input value={repo} onChange={(e) => setRepo(e.target.value)} placeholder="owner/name" />
                      </div>
                      <div>
                        <Label>Pull request (number or URL)</Label>
                        <Input value={pr} onChange={(e) => setPr(e.target.value)} placeholder="42" />
                      </div>
                    </div>
                    <p className="text-[13px] text-muted">
                      Or leave the PR empty and give two branches:{" "}
                      <Input className="mt-2 inline-block w-40" value={base} onChange={(e) => setBase(e.target.value)} placeholder="base" />{" "}
                      <Input className="inline-block w-40" value={head} onChange={(e) => setHead(e.target.value)} placeholder="head" />
                    </p>
                    {gh.data && (
                      <p className="flex items-center gap-2 font-mono text-[11px] text-muted">
                        <span className={cn("size-2 rounded-full", gh.data.token_configured ? "bg-ok" : "bg-indirect")} />
                        {gh.data.token_configured ? "server has a GitHub token" : "no token on the server: public repos only, 60 requests/hour"}
                      </p>
                    )}
                  </div>
                )}

                <div className="mt-6 flex flex-wrap items-center gap-4 border-t border-dashed border-line-strong pt-5">
                  <Button size="lg" onClick={submit} disabled={!canSubmit || busy != null} className="tracking-[0.08em]">
                    {busy ? <Spinner className="text-bg" /> : <Zap />} {busy ? "STARTING…" : "ANALYZE IMPACT"}
                  </Button>
                  <span className="text-[13px] text-muted">Nothing in the repository is executed. Takes a few seconds.</span>
                </div>
              </Card>
            )}
            {err && (
              <div className="mt-4">
                <ErrorNote>{err}</ErrorNote>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
