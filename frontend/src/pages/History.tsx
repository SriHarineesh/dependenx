import { ArrowRight, FileJson, FileText, GitCompare, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { EmptyState, ErrorNote, PageHeader, RiskBadge, Scribble, Spinner, useReveal } from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { api, IS_DEMO } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import type { Comparison, HistoryRow } from "@/lib/types";
import { cn, FINDING_META, LEVEL_HEX } from "@/lib/utils";

function when(iso: string | null) {
  if (!iso) return "";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z");
  return d.toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

function CompareView({ c, onClose }: { c: Comparison; onClose: () => void }) {
  const delta = c.risk_delta;
  return (
    <Card className="rise relative mt-6 p-6">
      <button onClick={onClose} className="absolute right-4 top-4 text-muted hover:text-fg" aria-label="Close comparison">
        <X className="size-4" />
      </button>
      <CardTitle className="flex items-center gap-2">
        <GitCompare className="size-4" /> Comparing two analyses
      </CardTitle>
      <div className="mt-5 grid items-center gap-4 md:grid-cols-[1fr_auto_1fr]">
        {[c.a, c.b].map((x, i) => (
          <div key={x.analysis_id} className={cn("sheet p-4", i === 1 && "md:order-3")}>
            <div className="font-mono text-[10.5px] uppercase tracking-wider text-muted">
              {i === 0 ? "A" : "B"} · {when(x.created_at)}
            </div>
            <Link to={`/analyses/${x.analysis_id}`} className="marker mt-1 block px-1 font-display text-2xl leading-tight">
              {x.title}
            </Link>
            <div className="mt-2 flex items-center gap-2">
              <RiskBadge level={x.risk_level} score={x.risk_score} />
              <span className="text-[12px] text-muted">{x.changed_services.join(", ")}</span>
            </div>
            <p className="mt-2 text-[12.5px] text-muted">{x.headline}</p>
          </div>
        ))}
        <div className="text-center md:order-2">
          <div className="font-display text-5xl leading-none" style={{ color: delta > 0 ? LEVEL_HEX.HIGH : delta < 0 ? LEVEL_HEX.LOW : undefined }}>
            {delta > 0 ? "+" : ""}
            {delta}
          </div>
          <div className="mt-1 font-mono text-[10.5px] uppercase tracking-wider text-muted">risk A → B</div>
        </div>
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div>
          <div className="mb-2 font-mono text-[11px] uppercase tracking-wider text-muted">What each service got</div>
          <div className="divide-y divide-line rounded-xl border-[1.5px] border-ink">
            {c.services.map((s) => (
              <div key={s.name} className={cn("flex items-center gap-2 px-3 py-2 text-[13px]", s.changed && "bg-lime/30")}>
                <span className="flex-1 font-medium">{s.name}</span>
                <Badge tone={FINDING_META[s.a]?.tone ?? "neutral"}>{FINDING_META[s.a]?.label ?? s.a}</Badge>
                <ArrowRight className="size-3.5 text-muted" />
                <Badge tone={FINDING_META[s.b]?.tone ?? "neutral"}>{FINDING_META[s.b]?.label ?? s.b}</Badge>
              </div>
            ))}
          </div>
        </div>
        <div>
          <div className="mb-2 font-mono text-[11px] uppercase tracking-wider text-muted">Risk factors, A against B</div>
          <div className="space-y-3">
            {c.factors.map((f) => (
              <div key={f.factor}>
                <div className="flex justify-between text-[13px]">
                  <span>{f.factor}</span>
                  <span className="font-mono text-[12px]">
                    {f.a} → {f.b}
                  </span>
                </div>
                <div className="mt-1 grid gap-1">
                  <div className="h-1.5 rounded-full bg-panel-2">
                    <div className="h-full rounded-full bg-subtle" style={{ width: `${Math.min(100, (f.a / 30) * 100)}%` }} />
                  </div>
                  <div className="h-1.5 rounded-full bg-panel-2">
                    <div className="h-full rounded-full bg-ink" style={{ width: `${Math.min(100, (f.b / 30) * 100)}%` }} />
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </Card>
  );
}

export default function History() {
  const { data, error, loading } = useLoad(() => api.history(), []);
  const [picked, setPicked] = useState<string[]>([]);
  const [cmp, setCmp] = useState<Comparison | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useReveal([data]);

  const rows: HistoryRow[] = data?.analyses.filter((r) => r.status === "completed") ?? [];

  function toggle(id: string) {
    setCmp(null);
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id].slice(-2)));
  }

  async function compare() {
    if (picked.length !== 2) return;
    // A is the older analysis, B the newer one.
    const [a, b] = [...picked].sort((x, y) => (rows.find((r) => r.analysis_id === x)?.created_at ?? "").localeCompare(rows.find((r) => r.analysis_id === y)?.created_at ?? ""));
    setBusy(true);
    setErr(null);
    try {
      setCmp(await api.compare(a, b));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="04 · analysis history and reports"
        title={
          <>
            Every change, <span className="italic text-brand">on record</span>
          </>
        }
        description="Previous analyses with their date, changed services and risk. Download a report, or tick two rows to compare them."
        actions={
          <Button onClick={compare} disabled={picked.length !== 2 || busy}>
            {busy ? <Spinner className="text-bg" /> : <GitCompare />} Compare {picked.length}/2
          </Button>
        }
      />
      {(error || err) && <ErrorNote>{error ?? err}</ErrorNote>}
      {loading && !data && <Spinner className="size-6" />}
      {data && rows.length === 0 && (
        <EmptyState
          title="No finished analyses yet"
          action={
            <Button asChild>
              <Link to="/analyze">Run one</Link>
            </Button>
          }>
          Each analysis you run lands here with its report.
        </EmptyState>
      )}
      {rows.length > 0 && (
        <Card className="overflow-hidden p-0">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-[13.5px]">
              <thead>
                <tr className="border-b-[1.5px] border-ink bg-panel-2 font-mono text-[11px] uppercase tracking-wider text-muted">
                  <th className="w-10 px-4 py-3" />
                  <th className="px-3 py-3 font-medium">Date and time</th>
                  <th className="px-3 py-3 font-medium">Analysis</th>
                  <th className="px-3 py-3 font-medium">Changed services</th>
                  <th className="px-3 py-3 font-medium">Risk</th>
                  <th className="px-3 py-3 font-medium">Affected</th>
                  <th className="px-3 py-3 font-medium">Report</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr
                    key={r.analysis_id}
                    className={cn("reveal border-b border-line transition-colors last:border-0 hover:bg-lime/20", picked.includes(r.analysis_id) && "bg-lime/40")}
                    style={{ ["--d" as string]: `${i * 40}ms` }}>
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        className="size-4 accent-[var(--color-ink)]"
                        checked={picked.includes(r.analysis_id)}
                        onChange={() => toggle(r.analysis_id)}
                        aria-label={`Select ${r.title} for comparison`}
                      />
                    </td>
                    <td className="whitespace-nowrap px-3 py-3 font-mono text-[12px]">{when(r.created_at)}</td>
                    <td className="px-3 py-3">
                      <Link to={`/analyses/${r.analysis_id}`} className="marker px-1 font-medium">
                        {r.title}
                      </Link>
                      <div className="mt-0.5 px-1 font-mono text-[10.5px] text-muted">
                        {r.project} · {r.mode}
                        {r.source_service && ` · source ${r.source_service}`}
                      </div>
                    </td>
                    <td className="px-3 py-3">{r.changed_services.join(", ") || "none"}</td>
                    <td className="px-3 py-3">
                      <RiskBadge level={r.risk_level} score={r.risk_score} />
                    </td>
                    <td className="px-3 py-3 font-display text-xl">{r.affected}</td>
                    <td className="px-3 py-3">
                      {IS_DEMO ? (
                        <span className="text-[12px] text-muted">in the local app</span>
                      ) : (
                        <span className="flex gap-1.5">
                          <a href={api.reportUrl(r.analysis_id, "pdf")} target="_blank" rel="noreferrer" className="rounded-full border border-ink p-1.5 transition-colors hover:bg-lime" title="Download the PDF report">
                            <FileText className="size-3.5" />
                          </a>
                          <a href={api.reportUrl(r.analysis_id, "json")} className="rounded-full border border-ink p-1.5 transition-colors hover:bg-lime" title="Download the JSON report">
                            <FileJson className="size-3.5" />
                          </a>
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
      {rows.length > 1 && !cmp && (
        <div className="mt-4">
          <Scribble className="text-lg">tick two rows, then compare ↑</Scribble>
        </div>
      )}
      {cmp && <CompareView c={cmp} onClose={() => setCmp(null)} />}
    </div>
  );
}
