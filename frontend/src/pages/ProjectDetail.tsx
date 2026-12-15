import { ArrowLeft, ArrowRight, RefreshCw } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AnalysisRow } from "@/components/AnalysisRow";
import { ConfidenceBadge, EmptyState, ErrorNote, EvidenceLine, PageHeader, Spinner, useReveal } from "@/components/common";
import { DeleteProjectButton, UploadZipButton } from "@/components/ProjectActions";
import { ServiceGraph } from "@/components/ServiceGraph";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import { timeAgo } from "@/lib/utils";

export default function ProjectDetail() {
  const id = Number(useParams().id);
  const nav = useNavigate();
  const { data: p, error, loading, setData } = useLoad(() => api.project(id), [id]);
  const analyses = useLoad(() => api.projectAnalyses(id), [id]);
  const [rescanning, setRescanning] = useState(false);
  useReveal([p]);

  if (loading && !p) return <Spinner className="size-6" />;
  if (error && !p) return <ErrorNote>{error}</ErrorNote>;
  if (!p) return null;
  const graph = p.architecture?.graph;

  return (
    <div>
      <Link to="/projects" className="marker mb-4 inline-flex items-center gap-1 px-1 text-[13px] text-muted">
        <ArrowLeft className="size-3.5" /> all projects
      </Link>
      <PageHeader
        eyebrow={`${p.source_type} · ${p.is_git ? `git · ${p.branches.length} branches` : "no git history"} · scanned ${timeAgo(p.scanned_at)}`}
        title={p.name}
        description={p.description || p.github_repo || undefined}
        actions={
          <>
            {p.source_type !== "sample" && <UploadZipButton project={p} onDone={setData} />}
            <Button
              variant="secondary"
              size="sm"
              disabled={rescanning || !p.file_count}
              onClick={async () => {
                setRescanning(true);
                try {
                  setData(await api.rescan(p.id));
                } finally {
                  setRescanning(false);
                }
              }}>
              <RefreshCw className={rescanning ? "animate-spin" : ""} /> Rescan
            </Button>
            <DeleteProjectButton project={p} onDeleted={() => nav("/projects")} />
            <Button asChild>
              <Link to={`/projects/${p.id}/analyze`}>
                Analyze a change <ArrowRight />
              </Link>
            </Button>
          </>
        }
      />

      {p.scan_warnings.length > 0 && (
        <div className="mb-6 rounded-xl border-[1.5px] border-indirect bg-indirect/10 px-4 py-3 text-[13px]">
          {p.scan_warnings.map((w, i) => (
            <div key={i}>{w}</div>
          ))}
        </div>
      )}

      {p.service_count === 0 ? (
        <EmptyState title="No services found yet" action={p.source_type !== "sample" ? <UploadZipButton project={p} onDone={setData} variant="default" /> : undefined}>
          {p.source_type === "github"
            ? "The GitHub repository is connected. Analyses download the two refs you compare. Upload a ZIP too if you want the architecture map here."
            : "Upload a ZIP of a repository whose services have an openapi.yaml, a dependenx.yaml or Python code DependenX can read."}
        </EmptyState>
      ) : (
        <Tabs defaultValue="graph">
          <TabsList>
            <TabsTrigger value="graph">Architecture</TabsTrigger>
            <TabsTrigger value="services">Services · {p.service_count}</TabsTrigger>
            <TabsTrigger value="deps">Dependencies · {p.dependency_count}</TabsTrigger>
            <TabsTrigger value="analyses">Analyses · {analyses.data?.length ?? p.analysis_count}</TabsTrigger>
          </TabsList>
          <TabsContent value="graph">{graph && <ServiceGraph data={graph} height={560} />}</TabsContent>
          <TabsContent value="services">
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {p.services.map((s, i) => (
                <Card key={s.key} hover className="reveal p-5" style={{ ["--d" as string]: `${i * 50}ms` }}>
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[11px] text-muted">{s.key}</span>
                    <Badge tone={s.criticality === "critical" ? "red" : s.criticality === "high" ? "orange" : "neutral"}>{s.criticality}</Badge>
                  </div>
                  <div className="mt-3 font-display text-3xl leading-none">{s.name}</div>
                  <p className="mt-2 text-[13px] text-muted">{s.description || "No description."}</p>
                  <div className="mt-4 space-y-1 font-mono text-[11px] text-muted">
                    <div>path · {s.path}</div>
                    {s.owner && <div>owner · {s.owner}</div>}
                    <div>contract · {s.openapi_file ?? "none found"}</div>
                  </div>
                </Card>
              ))}
            </div>
          </TabsContent>
          <TabsContent value="deps">
            <Card>
              <CardContent className="pt-2">
                {p.dependencies.map((d, i) => (
                  <div key={i} className="grid gap-2 border-b border-line py-4 last:border-0 md:grid-cols-[260px_1fr]">
                    <div>
                      <div className="text-[14px] font-medium">
                        {p.services.find((s) => s.key === d.consumer)?.name ?? d.consumer} <span className="text-muted">uses</span> {p.services.find((s) => s.key === d.provider)?.name ?? d.provider}
                      </div>
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        <Badge>{d.type}</Badge>
                        <ConfidenceBadge value={d.confidence} />
                      </div>
                    </div>
                    <div className="space-y-1.5">
                      <p className="text-[13px] text-muted">{d.description}</p>
                      {d.evidence.slice(0, 1).map((ev, j) => (
                        <EvidenceLine key={j} ev={ev} />
                      ))}
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          </TabsContent>
          <TabsContent value="analyses">
            <Card>
              <CardContent className="pt-2">
                {analyses.data?.length ? (
                  analyses.data.map((a) => <AnalysisRow key={a.id} a={a} showProject={false} />)
                ) : (
                  <div className="py-8">
                    <EmptyState title="No analyses for this project yet" />
                  </div>
                )}
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      )}
    </div>
  );
}
