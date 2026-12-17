import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { EmptyState, ErrorNote, PageHeader, Spinner } from "@/components/common";
import { ServiceGraph } from "@/components/ServiceGraph";
import { Select } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import type { AffectedService, GraphData } from "@/lib/types";

export default function Explorer() {
  const [params, setParams] = useSearchParams();
  const projects = useLoad(() => api.projects(), []);
  const recent = useLoad(() => api.analyses(30), []);
  const source = params.get("analysis") ? `a:${params.get("analysis")}` : params.get("project") ? `p:${params.get("project")}` : "";
  const [graph, setGraph] = useState<GraphData | null>(null);
  const [affected, setAffected] = useState<AffectedService[] | undefined>();
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (source || !projects.data?.length) return;
    const p = projects.data.find((x) => x.service_count > 0) ?? projects.data[0];
    setParams({ project: String(p.id) }, { replace: true });
  }, [projects.data, source, setParams]);

  useEffect(() => {
    if (!source) return;
    setLoading(true);
    setErr(null);
    const [kind, id] = [source.slice(0, 1), source.slice(2)];
    const load =
      kind === "a"
        ? Promise.all([api.graph(id), api.report(id)]).then(([g, r]) => {
            setGraph(g);
            setAffected(r.affected_services);
          })
        : api.project(Number(id)).then((p) => {
            setGraph(p.architecture?.graph ?? null);
            setAffected(undefined);
          });
    load.catch((e: Error) => setErr(e.message)).finally(() => setLoading(false));
  }, [source]);

  return (
    <div>
      <PageHeader
        eyebrow="05 · dependency explorer"
        title={
          <>
            Follow the <span className="italic">wires</span>
          </>
        }
        description="Zoom, pan and drag. Click a service or an arrow to see the evidence behind it. Filter by impact state and highlight one path at a time."
        actions={
          <div className="w-80">
            <Select
              value={source}
              aria-label="Graph source"
              onChange={(e) => {
                const v = e.target.value;
                setParams(v.startsWith("a:") ? { analysis: v.slice(2) } : { project: v.slice(2) });
              }}>
              <optgroup label="Project architecture">
                {projects.data?.map((p) => (
                  <option key={p.id} value={`p:${p.id}`}>
                    {p.name}
                  </option>
                ))}
              </optgroup>
              <optgroup label="Analysis impact">
                {recent.data
                  ?.filter((a) => a.status === "completed")
                  .map((a) => (
                    <option key={a.id} value={`a:${a.id}`}>
                      {a.title} ({a.risk_level})
                    </option>
                  ))}
              </optgroup>
            </Select>
          </div>
        }
      />
      {err && <ErrorNote>{err}</ErrorNote>}
      {loading && <Spinner className="size-6" />}
      {!loading && graph && graph.nodes.length > 0 && <ServiceGraph key={source} data={graph} height="calc(100vh - 290px)" affected={affected} colorBy={source.startsWith("a:") ? "risk" : "impact"} />}
      {!loading && (!graph || graph.nodes.length === 0) && !err && <EmptyState title="Nothing to draw yet">This project has no scanned services. Upload a ZIP or open the sample.</EmptyState>}
    </div>
  );
}
