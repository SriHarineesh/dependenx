import {
  ArrowRight,
  Check,
  CircleDashed,
  Download,
  FileJson,
  FileText,
  FlaskConical,
  Info,
  Loader2,
  RotateCcw,
  Wrench,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ConfidenceBadge,
  ErrorNote,
  EvidenceLine,
  RiskGauge,
  Scribble,
  Spinner,
  StateBadge,
  useReveal,
} from "@/components/common";
import { ServiceGraph } from "@/components/ServiceGraph";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, IS_DEMO } from "@/lib/api";
import type { Analysis, Change, GraphData, Report } from "@/lib/types";
import { cn, LEVEL_HEX, STATE_HEX, timeAgo } from "@/lib/utils";

const KIND_LABEL: Record<string, string> = {
  removed_endpoint: "Endpoint removed",
  renamed_response_field: "Response field renamed",
  removed_response_field: "Response field removed",
  added_response_field: "Response field added",
  changed_field_type: "Field type changed",
  response_field_now_optional: "Field now optional",
  incompatible_request: "Request now incompatible",
  removed_request_field: "Request field removed",
  added_endpoint: "Endpoint added",
  removed_shared_model: "Shared model removed",
  renamed_event_field: "Event field renamed",
  removed_event_field: "Event field removed",
  changed_event_field_type: "Event field type changed",
  removed_event: "Event removed",
  config_changed: "Config changed",
  config_removed: "Config removed",
};
const kindLabel = (k: string) => KIND_LABEL[k] ?? k.replace(/_/g, " ");

function Progress({ a }: { a: Analysis }) {
  const done = a.steps.filter((s) => s.status === "done").length;
  return (
    <Card className="mx-auto max-w-2xl p-7">
      <div className="flex items-center justify-between">
        <span className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">
          {a.id}
        </span>
        <span className="font-mono text-[11px]">
          {done}/{a.steps.length}
        </span>
      </div>
      <h1 className="mt-3 font-display text-4xl leading-tight">
        {a.status === "failed" ? "The analysis stopped" : "Tracing the change…"}
      </h1>
      <p className="mt-1 text-[14px] text-muted">{a.title}</p>
      <div className="mt-5 h-2 overflow-hidden rounded-full border border-ink bg-panel-2">
        <div
          className="h-full bg-ink transition-all duration-500"
          style={{ width: `${(done / Math.max(1, a.steps.length)) * 100}%` }}
        />
      </div>
      <ol className="mt-6 space-y-1">
        {a.steps.map((s, i) => (
          <li
            key={s.key}
            className={cn(
              "flex items-start gap-3 rounded-lg px-2 py-2 transition-colors",
              s.status === "running" && "bg-lime/50",
            )}
          >
            <span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full border-[1.5px] border-ink text-[10px]">
              {s.status === "done" ? (
                <Check className="size-3" />
              ) : s.status === "running" ? (
                <Loader2 className="size-3 animate-spin" />
              ) : s.status === "failed" ? (
                <X className="size-3 text-direct" />
              ) : (
                <span className="font-mono">{i + 1}</span>
              )}
            </span>
            <div className="min-w-0">
              <div
                className={cn(
                  "text-[14px]",
                  s.status === "pending" && "text-subtle",
                )}
              >
                {s.label}
              </div>
              {s.detail && (
                <div className="truncate font-mono text-[11px] text-muted">
                  {s.detail}
                </div>
              )}
            </div>
          </li>
        ))}
      </ol>
      {a.status === "failed" && (
        <div className="mt-5 space-y-3">
          <ErrorNote>{a.error ?? "Unknown error"}</ErrorNote>
          <Button variant="secondary" asChild>
            <Link to={`/projects/${a.project_id}/analyze`}>
              <RotateCcw /> Try again
            </Link>
          </Button>
        </div>
      )}
    </Card>
  );
}

function ChangeCard({ c }: { c: Change }) {
  return (
    <div className="rounded-xl border-[1.5px] border-line-strong bg-panel p-4 transition-all hover:border-ink hover:shadow-[3px_3px_0_var(--color-ink)]">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-[11px] font-semibold">{c.id}</span>
        <Badge tone={c.breaking ? "red" : "green"}>
          {c.breaking ? "breaking" : "non-breaking"}
        </Badge>
        <span className="text-[14px] font-medium">{kindLabel(c.kind)}</span>
        <ConfidenceBadge value={c.confidence} />
      </div>
      <div className="mt-2 font-mono text-[12px] text-muted">{c.element}</div>
      {(c.previous || c.new) && (
        <div className="mt-2 flex flex-wrap items-center gap-2 font-mono text-[13px]">
          {c.previous && (
            <span className="rounded bg-direct/10 px-1.5 text-direct line-through decoration-2">
              {c.previous}
            </span>
          )}
          {c.previous && c.new && (
            <ArrowRight className="size-3.5 text-muted" />
          )}
          {c.new && (
            <span className="rounded bg-ok/10 px-1.5 text-ok">{c.new}</span>
          )}
        </div>
      )}
      <p className="mt-2 text-[13px] leading-relaxed">{c.description}</p>
      {c.evidence.length > 0 && (
        <div className="mt-3 space-y-1.5">
          {c.evidence.map((ev, i) => (
            <EvidenceLine key={i} ev={ev} />
          ))}
        </div>
      )}
    </div>
  );
}

function Results({
  a,
  report,
  graph,
}: {
  a: Analysis;
  report: Report;
  graph: GraphData;
}) {
  const s = report.summary;
  useReveal([report]);
  const affected = report.affected_services.filter(
    (x) => x.state !== "changed",
  );
  const order = ["direct", "indirect", "potential", "unaffected"];
  affected.sort((x, y) => order.indexOf(x.state) - order.indexOf(y.state));

  return (
    <div>
      {/* header */}
      <div className="grid gap-6 lg:grid-cols-[1fr_auto]">
        <div className="rise">
          <div className="mb-2 flex flex-wrap items-center gap-2 font-mono text-[11px] uppercase tracking-[0.14em] text-muted">
            <Link to={`/projects/${a.project_id}`} className="marker px-1">
              {a.project_name}
            </Link>
            <span>·</span>
            <span>{a.id}</span>
            <span>·</span>
            <span>{a.mode}</span>
            <span>·</span>
            <span>{timeAgo(a.finished_at)}</span>
          </div>
          <h1 className="font-display text-[44px] leading-[0.98] md:text-[56px]">
            {a.title}
          </h1>
          <p className="mt-4 max-w-3xl text-[16px] leading-relaxed">
            {s.headline}
          </p>
          <div className="mt-5 flex flex-wrap items-center gap-2">
            {IS_DEMO ? (
              <span className="rounded-full border border-dashed border-line-strong px-3 py-1.5 text-[12.5px] text-muted">
                PDF and JSON export work in the local app
              </span>
            ) : (
              <>
                <Button variant="secondary" size="sm" asChild>
                  <a
                    href={api.reportUrl(a.id, "pdf")}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <FileText /> PDF report
                  </a>
                </Button>
                <Button variant="secondary" size="sm" asChild>
                  <a href={api.reportUrl(a.id, "json")}>
                    <FileJson /> JSON
                  </a>
                </Button>
              </>
            )}
            <Button variant="ghost" size="sm" asChild>
              <Link to={`/projects/${a.project_id}/analyze`}>
                <RotateCcw /> Analyze another change
              </Link>
            </Button>
          </div>
        </div>
        <div
          className="rise sheet relative flex items-center gap-5 self-start p-5"
          style={{ ["--d" as string]: "120ms", rotate: "1deg" }}
        >
          <span className="tape -top-3 right-8" />
          <RiskGauge score={s.risk_score} level={s.risk_level} />
          <div className="space-y-1.5 text-[13px]">
            {(
              [
                ["changed", s.changed_services.length],
                ["direct", s.direct.length],
                ["indirect", s.indirect.length],
                ["potential", s.potential.length],
                ["unaffected", s.unaffected.length],
              ] as const
            ).map(([k, v]) => (
              <div key={k} className="flex items-center gap-2">
                <span
                  className="size-2.5 rounded-full border border-ink"
                  style={{ background: STATE_HEX[k] }}
                />
                <span className="w-20 text-muted">{k}</span>
                <span className="font-display text-xl leading-none">{v}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <Tabs defaultValue="overview" className="mt-10">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="graph">Graph</TabsTrigger>
          <TabsTrigger value="files">
            Changed files · {report.changed_files.length}
          </TabsTrigger>
          <TabsTrigger value="breaking">
            Breaking · {report.breaking_changes.length}
          </TabsTrigger>
          <TabsTrigger value="affected">
            Affected ·{" "}
            {s.direct.length + s.indirect.length + s.potential.length}
          </TabsTrigger>
          <TabsTrigger value="paths">
            Paths · {report.dependency_paths.length}
          </TabsTrigger>
          <TabsTrigger value="risk">Risk</TabsTrigger>
          <TabsTrigger value="tests">
            Tests · {report.recommended_tests.length}
          </TabsTrigger>
          <TabsTrigger value="evidence">Evidence</TabsTrigger>
        </TabsList>

        {/* overview */}
        <TabsContent value="overview">
          <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
            <ServiceGraph
              data={graph}
              height={430}
              affected={report.affected_services}
            />
            <div className="space-y-4">
              <Card className="p-5">
                <CardTitle>In plain words</CardTitle>
                <ul className="mt-3 space-y-2.5 text-[14px]">
                  <li>
                    <strong>
                      {s.changed_services.join(", ") || "No service"}
                    </strong>{" "}
                    changed {s.changed_files} file
                    {s.changed_files === 1 ? "" : "s"} with {s.contract_changes}{" "}
                    contract change
                    {s.contract_changes === 1 ? "" : "s"}, {s.breaking_changes}{" "}
                    of them breaking.
                  </li>
                  {s.direct.length > 0 && (
                    <li>
                      <span className="text-direct">Directly affected:</span>{" "}
                      {s.direct.join(", ")}. Code reads what changed.
                    </li>
                  )}
                  {s.indirect.length > 0 && (
                    <li>
                      <span className="text-indirect">
                        Indirectly affected:
                      </span>{" "}
                      {s.indirect.join(", ")}. The value reaches them through
                      another service.
                    </li>
                  )}
                  {s.potential.length > 0 && (
                    <li>
                      <span className="text-potential">
                        Potentially affected:
                      </span>{" "}
                      {s.potential.join(", ")}. Declared links only, no code
                      call seen.
                    </li>
                  )}
                  {s.unaffected.length > 0 && (
                    <li className="text-muted">
                      No impact detected for {s.unaffected.join(", ")}. That
                      isn't a guarantee.
                    </li>
                  )}
                </ul>
              </Card>
              {report.corrective_actions.length > 0 && (
                <Card className="bg-lime/60 p-5">
                  <CardTitle className="flex items-center gap-2">
                    <Wrench className="size-3.5" /> How to make it safe
                  </CardTitle>
                  <ul className="mt-3 space-y-3">
                    {report.corrective_actions.slice(0, 4).map((c, i) => (
                      <li key={i} className="text-[13.5px]">
                        <span className="font-medium">{c.action}</span>
                        <span className="block text-muted">{c.why}</span>
                      </li>
                    ))}
                  </ul>
                </Card>
              )}
              {report.warnings.length > 0 && (
                <div className="rounded-xl border-[1.5px] border-indirect bg-indirect/10 p-4 text-[13px]">
                  {report.warnings.map((w, i) => (
                    <div key={i}>{w}</div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </TabsContent>

        <TabsContent value="graph">
          <ServiceGraph
            data={graph}
            height={640}
            affected={report.affected_services}
          />
        </TabsContent>

        {/* files + all contract changes */}
        <TabsContent value="files">
          <div className="grid gap-6 lg:grid-cols-[1fr_1.3fr]">
            <Card>
              <CardHeader>
                <CardTitle>Changed files</CardTitle>
              </CardHeader>
              <CardContent>
                {report.changed_files.map((f) => (
                  <div
                    key={f.path}
                    className="flex items-center gap-3 border-b border-line py-2.5 text-[13px] last:border-0"
                  >
                    <Badge
                      tone={
                        f.status === "added"
                          ? "green"
                          : f.status === "deleted"
                            ? "red"
                            : "neutral"
                      }
                    >
                      {f.status}
                    </Badge>
                    <span
                      className="min-w-0 flex-1 truncate font-mono text-[12px]"
                      title={f.path}
                    >
                      {f.old_path && f.old_path !== f.path
                        ? `${f.old_path} → `
                        : ""}
                      {f.path}
                    </span>
                    <span className="font-mono text-[11px] text-ok">
                      +{f.additions}
                    </span>
                    <span className="font-mono text-[11px] text-direct">
                      −{f.deletions}
                    </span>
                  </div>
                ))}
              </CardContent>
            </Card>
            <div className="space-y-3">
              <h3 className="font-display text-3xl">Every contract change</h3>
              {report.changes.length === 0 && (
                <p className="text-[14px] text-muted">
                  No contract-level change detected in OpenAPI, event schemas,
                  shared models or handler code.
                </p>
              )}
              {report.changes.map((c) => (
                <ChangeCard key={c.id} c={c} />
              ))}
            </div>
          </div>
        </TabsContent>

        <TabsContent value="breaking">
          {report.breaking_changes.length === 0 ? (
            <Card className="bg-ok/10 p-8 text-center">
              <div className="font-display text-4xl">
                No breaking contract change found
              </div>
              <p className="mt-2 text-[14px] text-muted">
                Additive and compatible changes only. Run the recommended tests
                anyway.
              </p>
            </Card>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              {report.breaking_changes.map((c) => (
                <ChangeCard key={c.id} c={c} />
              ))}
            </div>
          )}
        </TabsContent>

        <TabsContent value="affected">
          <div className="grid gap-4 lg:grid-cols-2">
            {affected.map((sv, i) => (
              <div
                key={sv.service}
                className="reveal sheet p-5"
                style={{
                  ["--d" as string]: `${i * 60}ms`,
                  boxShadow: `3px 3px 0 ${sv.state === "unaffected" ? "var(--color-ink)" : STATE_HEX[sv.state]}`,
                }}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-display text-3xl leading-none">
                    {sv.name}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <StateBadge state={sv.state} />
                    <ConfidenceBadge value={sv.confidence} />
                    <Badge>{sv.criticality}</Badge>
                  </div>
                </div>
                {sv.reasons.map((r, j) => (
                  <div key={j} className="mt-4">
                    <p className="text-[14px] leading-relaxed">
                      {r.explanation}
                    </p>
                    {r.path.length > 1 && (
                      <div className="mt-1.5 font-mono text-[11px] text-muted">
                        path: {r.path.join(" → ")}
                      </div>
                    )}
                    <div className="mt-2 space-y-1.5">
                      {r.evidence.map((ev, k) => (
                        <EvidenceLine key={k} ev={ev} />
                      ))}
                    </div>
                  </div>
                ))}
                {sv.notes.map((n, j) => (
                  <p key={j} className="mt-3 flex gap-2 text-[13px] text-muted">
                    <Info className="mt-0.5 size-3.5 shrink-0" />
                    {n}
                  </p>
                ))}
              </div>
            ))}
          </div>
        </TabsContent>

        <TabsContent value="paths">
          {report.dependency_paths.length === 0 ? (
            <p className="text-[14px] text-muted">
              No dependency path carries this change to another service.
            </p>
          ) : (
            <div className="space-y-4">
              {report.dependency_paths.map((p, i) => (
                <Card
                  key={i}
                  hover
                  className="reveal p-5"
                  style={{ ["--d" as string]: `${i * 60}ms` }}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[11px] font-semibold">
                      {p.change_id}
                    </span>
                    <StateBadge state={p.kind} />
                  </div>
                  <div className="mt-4 flex flex-wrap items-center gap-2">
                    {p.names.map((n, j) => (
                      <span key={j} className="flex items-center gap-2">
                        <span
                          className="rounded-full border-[1.5px] border-ink px-3 py-1 text-[14px] font-medium"
                          style={{
                            background:
                              j === 0
                                ? "color-mix(in oklab, var(--color-changed) 15%, transparent)"
                                : j === p.names.length - 1
                                  ? `color-mix(in oklab, ${STATE_HEX[p.kind] ?? "#888"} 18%, transparent)`
                                  : undefined,
                          }}
                        >
                          {n}
                        </span>
                        {j < p.names.length - 1 && (
                          <span className="flex items-center gap-1 font-mono text-[11px] text-muted">
                            {p.steps[j]?.field && (
                              <span>{p.steps[j].field}</span>
                            )}
                            <ArrowRight className="size-4 text-fg" />
                          </span>
                        )}
                      </span>
                    ))}
                  </div>
                  <div className="mt-4 space-y-3">
                    {p.steps.map((st, j) => (
                      <div
                        key={j}
                        className="border-l-2 border-dashed border-line-strong pl-3"
                      >
                        <div className="text-[13px]">
                          <span className="text-muted">hop {j + 1}:</span>{" "}
                          {st.from} → {st.to}
                          {st.field && (
                            <>
                              {" "}
                              reading{" "}
                              <code className="font-mono">{st.field}</code>
                            </>
                          )}
                        </div>
                        {st.propagation && (
                          <div className="mt-1 text-[12px] text-muted">
                            carried on as{" "}
                            <code className="font-mono">
                              {st.propagation.to_field}
                            </code>{" "}
                            via {st.propagation.channel}
                          </div>
                        )}
                        <div className="mt-1.5 space-y-1">
                          {st.evidence.map((ev, k) => (
                            <EvidenceLine key={k} ev={ev} />
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>

        <TabsContent value="risk">
          <div className="grid gap-6 lg:grid-cols-[auto_1fr]">
            <Card className="flex flex-col items-center p-6">
              <RiskGauge
                score={report.risk.score}
                level={report.risk.level}
                size={200}
              />
              <div className="mt-3 flex gap-1 font-mono text-[10px]">
                {(["LOW 0–34", "MEDIUM 35–69", "HIGH 70–100"] as const).map(
                  (t) => (
                    <span
                      key={t}
                      className="rounded-full border px-2 py-0.5"
                      style={{
                        borderColor: LEVEL_HEX[t.split(" ")[0]],
                        color: LEVEL_HEX[t.split(" ")[0]],
                      }}
                    >
                      {t}
                    </span>
                  ),
                )}
              </div>
              <Scribble className="mt-4 max-w-[220px] text-center text-lg text-muted">
                a weighted score, not a probability
              </Scribble>
            </Card>
            <Card className="p-6">
              <CardTitle>Where the points come from</CardTitle>
              <div className="mt-4 space-y-4">
                {report.risk.factors.map((f, i) => (
                  <div key={i}>
                    <div className="flex items-baseline justify-between gap-4">
                      <span className="text-[14px] font-medium">
                        {f.factor}
                      </span>
                      <span className="font-display text-2xl">+{f.points}</span>
                    </div>
                    <div className="mt-1.5 h-2.5 overflow-hidden rounded-full border border-ink bg-panel-2">
                      <div
                        className="h-full rounded-full bg-ink transition-all duration-700"
                        style={{ width: `${Math.min(100, f.points * 2)}%` }}
                      />
                    </div>
                    <div className="mt-1 text-[12.5px] text-muted">
                      {f.detail}
                    </div>
                  </div>
                ))}
              </div>
              <p className="mt-6 border-t border-dashed border-line-strong pt-4 text-[13.5px] leading-relaxed">
                {report.risk.explanation}
              </p>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="tests">
          {report.recommended_tests.length === 0 ? (
            <p className="text-[14px] text-muted">
              No specific tests suggested.
            </p>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {report.recommended_tests.map((t, i) => (
                <Card
                  key={i}
                  hover
                  className="reveal p-5"
                  style={{ ["--d" as string]: `${i * 50}ms` }}
                >
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider">
                      <FlaskConical className="size-3.5" /> {t.kind}
                    </span>
                    <Badge
                      tone={
                        t.priority === "high"
                          ? "red"
                          : t.priority === "medium"
                            ? "orange"
                            : "neutral"
                      }
                    >
                      {t.priority}
                    </Badge>
                  </div>
                  <div className="mt-3 text-[16px] font-medium leading-snug">
                    {t.title}
                  </div>
                  <p className="mt-2 text-[13px] text-muted">{t.reason}</p>
                  <div className="mt-3 font-mono text-[11px] text-subtle">
                    {t.service_name}
                    {t.change_id && ` · ${t.change_id}`}
                  </div>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>

        <TabsContent value="evidence">
          <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
            <Card>
              <CardHeader>
                <CardTitle>
                  Dependencies the analysis used · {report.dependencies.length}
                </CardTitle>
              </CardHeader>
              <CardContent>
                {report.dependencies.map((d, i) => (
                  <div
                    key={i}
                    className="border-b border-line py-3 last:border-0"
                  >
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge>{d.type}</Badge>
                      <ConfidenceBadge value={d.confidence} />
                      <span className="text-[13px]">{d.description}</span>
                    </div>
                    <div className="mt-1.5 space-y-1">
                      {d.evidence.slice(0, 2).map((ev, k) => (
                        <EvidenceLine key={k} ev={ev} />
                      ))}
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
            <div className="space-y-4">
              <Card className="p-5">
                <CardTitle>Known limits of this result</CardTitle>
                <ul className="mt-3 list-disc space-y-1.5 pl-4 text-[13px] text-muted">
                  {report.limitations.map((l, i) => (
                    <li key={i}>{l}</li>
                  ))}
                </ul>
              </Card>
              {report.cycles.length > 0 && (
                <Card className="p-5">
                  <CardTitle>Dependency cycles</CardTitle>
                  {report.cycles.map((c, i) => (
                    <div key={i} className="mt-2 font-mono text-[12px]">
                      {c.join(" → ")}
                    </div>
                  ))}
                </Card>
              )}
              <div className="flex items-center gap-2 font-mono text-[11px] text-muted">
                <Download className="size-3.5" /> analysis took{" "}
                {report.duration_ms} ms
              </div>
            </div>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function AnalysisResult() {
  const id = useParams().id!;
  const [a, setA] = useState<Analysis | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [graph, setGraph] = useState<GraphData | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    setA(null);
    setReport(null);
    setGraph(null);
    setErr(null);
    const poll = async () => {
      try {
        const x = await api.analysis(id);
        if (!alive) return;
        setA(x);
        if (x.status === "completed") {
          const [r, g] = await Promise.all([api.report(id), api.graph(id)]);
          if (alive) {
            setReport(r);
            setGraph(g);
          }
        } else if (x.status !== "failed") {
          timer = setTimeout(poll, 500);
        }
      } catch (e) {
        if (alive) setErr((e as Error).message);
      }
    };
    poll();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [id]);

  if (err) return <ErrorNote>{err}</ErrorNote>;
  if (!a)
    return (
      <div className="grid min-h-[40vh] place-items-center">
        <Spinner className="size-6" />
      </div>
    );
  if (a.status !== "completed" || !report || !graph)
    return a.status === "completed" ? (
      <div className="grid min-h-[40vh] place-items-center">
        <CircleDashed className="size-6 animate-spin text-muted" />
      </div>
    ) : (
      <Progress a={a} />
    );
  return <Results a={a} report={report} graph={graph} />;
}
