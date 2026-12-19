import { ArrowRight, Boxes, FileDiff, GitCompareArrows, Radar, Siren } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AnalysisRow } from "@/components/AnalysisRow";
import { ServiceGraph } from "@/components/ServiceGraph";
import { CountUp, EmptyState, ErrorNote, PageHeader, Scribble, Spinner, useReveal } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import type { GraphData } from "@/lib/types";
import { LEVEL_HEX, LEVEL_BANDS } from "@/lib/utils";

const tooltipStyle = {
  background: "var(--color-panel)",
  border: "1.5px solid var(--color-ink)",
  borderRadius: 10,
  boxShadow: "3px 3px 0 var(--color-ink)",
  fontFamily: "var(--font-mono)",
  fontSize: 12,
};

export default function Dashboard() {
  const { data, error, loading } = useLoad(() => api.dashboard(), []);
  const [overview, setOverview] = useState<{ graph: GraphData; label: string; id?: string } | null>(null);
  useReveal([data]);

  // Dependency overview: the latest finished analysis in risk colours, else the sample architecture.
  useEffect(() => {
    if (!data) return;
    const last = data.recent.find((a) => a.status === "completed");
    const fallback = () => api.sampleGraph().then((g) => setOverview({ graph: g, label: "Online Boutique architecture (real code)" })).catch(() => setOverview(null));
    if (last) api.graph(last.id).then((g) => setOverview({ graph: g, label: last.title, id: last.id })).catch(fallback);
    else fallback();
  }, [data]);

  if (loading && !data)
    return (
      <div className="grid min-h-[50vh] place-items-center">
        <Spinner className="size-6" />
      </div>
    );
  if (error && !data) return <ErrorNote>{error}</ErrorNote>;
  if (!data) return null;

  const stats = [
    { label: "Total services", value: data.services, icon: Boxes, tint: "", note: `${data.dependencies} dependencies across ${data.projects} project${data.projects === 1 ? "" : "s"}` },
    { label: "Changes detected", value: data.changes_detected ?? 0, icon: FileDiff, tint: "", note: "changed files in finished analyses" },
    { label: "Affected services", value: data.affected_services ?? 0, icon: Radar, tint: "", note: "confirmed, indirect or possible" },
    { label: "High-risk changes", value: data.high_risk, icon: Siren, tint: "bg-direct text-white", note: "score 60 or more" },
    { label: "Analyses run", value: data.analyses, icon: GitCompareArrows, tint: "", note: "all time" },
  ];
  const timeline = data.timeline.map((t, i) => ({ ...t, n: i + 1 }));

  return (
    <div>
      <PageHeader
        eyebrow="overview · live from the database"
        title={
          <>
            The state of <span className="italic text-brand">your</span> services
          </>
        }
        description="Every number here is counted from stored projects and analyses. Nothing is sample data unless you ran the sample."
        actions={
          <Button asChild>
            <Link to="/analyze">
              Analyze a change <ArrowRight />
            </Link>
          </Button>
        }
      />

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
        {stats.map((s, i) => (
          <Card key={s.label} hover className={`reveal p-4 ${s.tint}`} style={{ ["--d" as string]: `${i * 60}ms` }}>
            <div className="flex items-center justify-between">
              <span className="font-mono text-[10.5px] uppercase tracking-[0.14em] opacity-70">{s.label}</span>
              <s.icon className="size-4 opacity-70" />
            </div>
            <div className="mt-4 font-display text-[56px] leading-none">
              <CountUp value={s.value} />
            </div>
            <div className="mt-1 text-[11.5px] opacity-70">{s.note}</div>
          </Card>
        ))}
      </div>

      <Card className="reveal mt-6">
        <CardHeader className="flex-row items-center justify-between">
          <CardTitle>Dependency overview</CardTitle>
          {overview && (
            <span className="flex items-center gap-3 text-[12px] text-muted">
              <span className="font-mono">{overview.label}</span>
              {overview.id && (
                <Link to={`/analyses/${overview.id}?tab=dependencies`} className="marker px-1 text-fg">
                  open →
                </Link>
              )}
            </span>
          )}
        </CardHeader>
        <CardContent>
          {overview ? (
            <ServiceGraph data={overview.graph} height={360} colorBy="risk" compact />
          ) : (
            <div className="grid h-[200px] place-items-center text-sm text-muted">
              <Spinner />
            </div>
          )}
        </CardContent>
      </Card>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_1.6fr]">
        <Card className="reveal">
          <CardHeader>
            <CardTitle>Risk distribution</CardTitle>
          </CardHeader>
          <CardContent className="h-64">
            {data.completed_analyses === 0 ? (
              <EmptyState title="No finished analyses yet">Run one to see the spread.</EmptyState>
            ) : (
              <ResponsiveContainer>
                <BarChart data={data.risk_distribution} margin={{ top: 8, right: 8, left: -24, bottom: 0 }}>
                  <CartesianGrid stroke="var(--color-line)" vertical={false} />
                  <XAxis dataKey="level" tick={{ fill: "var(--color-muted)", fontSize: 11, fontFamily: "var(--font-mono)" }} axisLine={{ stroke: "var(--color-ink)" }} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fill: "var(--color-muted)", fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip cursor={{ fill: "rgba(23,21,15,0.05)" }} contentStyle={tooltipStyle} />
                  <Bar dataKey="count" radius={[8, 8, 0, 0]} stroke="var(--color-ink)" strokeWidth={1.5} animationDuration={900}>
                    {data.risk_distribution.map((d) => (
                      <Cell key={d.level} fill={LEVEL_HEX[d.level]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
        <Card className="reveal" style={{ ["--d" as string]: "100ms" }}>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle>Risk score over time</CardTitle>
            <Scribble className="text-lg text-muted">lower is calmer</Scribble>
          </CardHeader>
          <CardContent className="h-64">
            {timeline.length === 0 ? (
              <EmptyState title="Nothing to plot yet" />
            ) : (
              <ResponsiveContainer>
                <LineChart data={timeline} margin={{ top: 8, right: 12, left: -24, bottom: 0 }}>
                  <CartesianGrid stroke="var(--color-line)" vertical={false} />
                  <XAxis dataKey="n" tick={{ fill: "var(--color-muted)", fontSize: 11 }} axisLine={{ stroke: "var(--color-ink)" }} tickLine={false} />
                  <YAxis domain={[0, 100]} ticks={[0, ...LEVEL_BANDS.slice(1).map((b) => b.from), 100]} tick={{ fill: "var(--color-muted)", fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`${v}/100`, "risk"]} labelFormatter={(_, p) => (p?.[0]?.payload as { title?: string })?.title ?? ""} />
                  <Line
                    type="monotone"
                    dataKey="risk_score"
                    stroke="var(--color-ink)"
                    strokeWidth={2}
                    dot={(p: { cx?: number; cy?: number; payload?: { risk_level: string; id: string } }) => (
                      <circle key={p.payload?.id} cx={p.cx} cy={p.cy} r={5} fill={LEVEL_HEX[p.payload?.risk_level ?? "LOW"]} stroke="var(--color-ink)" strokeWidth={1.5} />
                    )}
                    activeDot={{ r: 7, stroke: "var(--color-ink)", strokeWidth: 1.5 }}
                    animationDuration={1100}
                  />
                </LineChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      <Card className="reveal mt-6">
        <CardHeader className="flex-row items-center justify-between">
          <CardTitle>Recent analyses</CardTitle>
          <Link to="/analyze" className="marker px-1 text-[13px]">
            run another →
          </Link>
        </CardHeader>
        <CardContent>
          {data.recent.length === 0 ? (
            <EmptyState
              title="No analyses yet"
              action={
                <Button asChild>
                  <Link to="/analyze">Try the sample scenarios</Link>
                </Button>
              }>
              Google’s Online Boutique (11 real microservices in Go, C#, Node.js, Python and Java) is ready with four change scenarios.
            </EmptyState>
          ) : (
            data.recent.map((a) => <AnalysisRow key={a.id} a={a} />)
          )}
        </CardContent>
      </Card>
    </div>
  );
}
