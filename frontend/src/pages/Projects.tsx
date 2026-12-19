import { ArrowUpRight, GitPullRequest, Package, Plus, Sparkles } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { EmptyState, ErrorNote, PageHeader, RiskBadge, Spinner, useReveal } from "@/components/common";
import { DeleteProjectButton, UploadZipButton } from "@/components/ProjectActions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Input, Label, Textarea } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import { cn, timeAgo } from "@/lib/utils";

const SOURCES = [
  { key: "empty", label: "Upload a ZIP", icon: Package, hint: "Create it, then upload a .zip of your repository." },
  { key: "github", label: "GitHub repo", icon: GitPullRequest, hint: "owner/name or a github.com URL. Public repos work without a token." },
  { key: "sample", label: "Online Boutique (real code)", icon: Sparkles, hint: "Google’s open-source 11-service shop, with four change scenarios." },
] as const;

function CreateProjectDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const nav = useNavigate();
  const [source, setSource] = useState<"empty" | "github" | "sample">("empty");
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [repo, setRepo] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const p =
        source === "sample"
          ? await api.installSample()
          : await api.createProject({ name: name.trim() || (source === "github" ? repo.trim() : "Untitled project"), description: desc, source, github_repo: source === "github" ? repo.trim() : undefined });
      onOpenChange(false);
      nav(`/projects/${p.id}`);
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogTitle>New project</DialogTitle>
        <DialogDescription>Where does the code come from?</DialogDescription>
        <form onSubmit={submit} className="mt-5 space-y-4">
          <div className="grid grid-cols-3 gap-2">
            {SOURCES.map((s) => (
              <button
                type="button"
                key={s.key}
                onClick={() => setSource(s.key)}
                className={cn(
                  "flex flex-col items-start gap-2 rounded-xl border-[1.5px] p-3 text-left text-[13px] transition-all",
                  source === s.key ? "border-ink bg-lime shadow-[3px_3px_0_var(--color-ink)]" : "border-line-strong hover:border-ink",
                )}>
                <s.icon className="size-4" />
                <span className="font-medium">{s.label}</span>
              </button>
            ))}
          </div>
          <p className="text-[13px] text-muted">{SOURCES.find((s) => s.key === source)?.hint}</p>
          {source === "github" && (
            <div>
              <Label htmlFor="repo">Repository</Label>
              <Input id="repo" required value={repo} onChange={(e) => setRepo(e.target.value)} placeholder="owner/name" autoFocus />
            </div>
          )}
          {source !== "sample" && (
            <>
              <div>
                <Label htmlFor="name">Name</Label>
                <Input id="name" value={name} onChange={(e) => setName(e.target.value)} placeholder={source === "github" ? "defaults to the repo name" : "Payments platform"} />
              </div>
              <div>
                <Label htmlFor="desc">Description</Label>
                <Textarea id="desc" value={desc} onChange={(e) => setDesc(e.target.value)} className="min-h-20 font-sans text-sm" placeholder="Optional" />
              </div>
            </>
          )}
          {err && <ErrorNote>{err}</ErrorNote>}
          <div className="flex justify-end">
            <Button type="submit" disabled={busy}>
              {busy ? <Spinner className="text-bg" /> : <Plus />} {source === "sample" ? "Open the sample" : "Create project"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export default function Projects() {
  const { data, error, loading, reload } = useLoad(() => api.projects(), []);
  const [open, setOpen] = useState(false);
  useReveal([data]);

  return (
    <div>
      <PageHeader
        eyebrow="03 · projects"
        title={
          <>
            Repositories <span className="italic">under watch</span>
          </>
        }
        description="Each project is a multi-service repository DependenX has scanned. Upload a ZIP, connect a GitHub repo or open the sample."
        actions={
          <Button onClick={() => setOpen(true)}>
            <Plus /> New project
          </Button>
        }
      />
      <CreateProjectDialog open={open} onOpenChange={setOpen} />
      {error && <ErrorNote>{error}</ErrorNote>}
      {loading && !data && <Spinner className="size-6" />}
      {data && data.length === 0 && (
        <EmptyState title="No projects yet" action={<Button onClick={() => setOpen(true)}>Create one</Button>}>
          Start with Google’s Online Boutique to see the whole flow on real code in a minute.
        </EmptyState>
      )}
      <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
        {data?.map((p, i) => (
          <div key={p.id} className="reveal sheet sheet-hover group relative flex flex-col p-5" style={{ ["--d" as string]: `${i * 70}ms`, rotate: `${[-0.4, 0.3, -0.2, 0.4][i % 4]}deg` }}>
            <div className="flex items-start justify-between gap-3">
              <Badge tone={p.source_type === "sample" ? "violet" : p.source_type === "github" ? "brand" : "neutral"}>{p.source_type}</Badge>
              <RiskBadge level={p.last_risk_level} />
            </div>
            <Link to={`/projects/${p.id}`} className="mt-4 block">
              <h3 className="flex items-start justify-between gap-2 font-display text-[32px] leading-[1.02]">
                {p.name}
                <ArrowUpRight className="mt-1 size-5 shrink-0 transition-transform duration-300 group-hover:-translate-y-1 group-hover:translate-x-1" />
              </h3>
            </Link>
            <p className="mt-2 line-clamp-2 min-h-10 text-[13px] text-muted">{p.description || p.github_repo || "No description."}</p>
            <div className="mt-5 grid grid-cols-3 border-y border-line py-3 text-center">
              {[
                ["services", p.service_count],
                ["deps", p.dependency_count],
                ["analyses", p.analysis_count],
              ].map(([k, v]) => (
                <div key={k as string}>
                  <div className="font-display text-3xl leading-none">{v}</div>
                  <div className="mt-1 font-mono text-[10px] uppercase tracking-wider text-muted">{k}</div>
                </div>
              ))}
            </div>
            <div className="mt-4 flex items-center gap-2">
              <Button size="sm" asChild>
                <Link to={`/projects/${p.id}/analyze`}>Analyze</Link>
              </Button>
              {p.source_type !== "sample" && <UploadZipButton project={p} onDone={() => reload()} />}
              <span className="ml-auto font-mono text-[10.5px] text-subtle">{timeAgo(p.scanned_at ?? p.created_at)}</span>
              <DeleteProjectButton project={p} onDeleted={() => reload()} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
