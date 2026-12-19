import {
  ArrowRight,
  Bot,
  Check,
  ChevronDown,
  CircleDashed,
  Database,
  Download,
  FileJson,
  FileText,
  FlaskConical,
  Info,
  Loader2,
  RotateCcw,
  Settings2,
  Signature,
  TriangleAlert,
  Waypoints,
  Wrench,
  Languages,
  X,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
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
import type { Analysis, Change, ChangedFile, DbTable, GraphData, Report } from "@/lib/types";
import { cn, FINDING_META, LEVEL_BANDS, LEVEL_HEX, RELATION_LABEL, RISK_HEX, STATE_HEX, timeAgo } from "@/lib/utils";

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
  renamed_db_column: "Column renamed",
  removed_db_column: "Column removed",
  added_db_column: "Column added",
  changed_db_column_type: "Column type changed",
  removed_db_table: "Table removed",
  added_db_table: "Table added",
};
const isDb = (c: Change) => c.kind.includes("_db_");
const isConfig = (c: Change) => c.kind.startsWith("config_");
const isEvent = (c: Change) => c.kind.includes("event");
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

/** A unified diff, coloured line by line. */
function Patch({ text }: { text: string }) {
  return (
    <pre className="max-h-[420px] overflow-auto rounded-xl border-[1.5px] border-ink bg-[#1a1813] p-3 font-mono text-[11.5px] leading-[1.55] text-[#ece4d2]">
      {text.split("\n").map((l, i) => {
        const cls = l.startsWith("+++") || l.startsWith("---")
          ? "text-[#a8a08e]"
          : l.startsWith("@@")
            ? "text-[#9fb2ff]"
            : l.startsWith("+")
              ? "bg-[#17875a]/25 text-[#d4f25a]"
              : l.startsWith("-")
                ? "bg-[#e2412a]/25 text-[#ffb4a6]"
                : "";
        return (
          <div key={i} className={cn("-mx-3 px-3 whitespace-pre", cls)}>
            {l || " "}
          </div>
        );
      })}
    </pre>
  );
}

function FileRow({ f, open, onToggle }: { f: ChangedFile; open: boolean; onToggle: () => void }) {
  return (
    <div className="border-b border-line last:border-0">
      <button onClick={onToggle} className="group flex w-full items-center gap-3 py-2.5 text-left text-[13px]" aria-expanded={open}>
        <Badge tone={f.status === "added" ? "green" : f.status === "deleted" ? "red" : "neutral"}>{f.status}</Badge>
        <span className="min-w-0 flex-1 truncate font-mono text-[12px] group-hover:text-brand" title={f.path}>
          {f.old_path && f.old_path !== f.path ? `${f.old_path} → ` : ""}
          {f.path}
        </span>
        <span className="font-mono text-[11px] text-ok">+{f.additions}</span>
        <span className="font-mono text-[11px] text-direct">−{f.deletions}</span>
        <ChevronDown className={cn("size-4 text-muted transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="rise pb-3">
          {f.patch ? <Patch text={f.patch} /> : <p className="text-[12.5px] text-muted">{f.binary ? "Binary file, no text diff." : "No text diff available for this file."}</p>}
          {f.truncated && <p className="mt-1 font-mono text-[11px] text-muted">diff cut at 400 lines</p>}
        </div>
      )}
    </div>
  );
}

function SchemaDiff({ before, after }: { before: DbTable[]; after: DbTable[] }) {
  const names = Array.from(new Set([...before.map((t) => t.table), ...after.map((t) => t.table)]));
  return (
    <div className="space-y-4">
      {names.map((n) => {
        const b = before.find((t) => t.table === n);
        const a = after.find((t) => t.table === n);
        const bc = new Map((b?.columns ?? []).map((c) => [c.name, c.type]));
        const ac = new Map((a?.columns ?? []).map((c) => [c.name, c.type]));
        const cols = Array.from(new Set([...bc.keys(), ...ac.keys()]));
        return (
          <div key={n} className="overflow-hidden rounded-xl border-[1.5px] border-ink">
            <div className="flex items-center justify-between border-b border-ink bg-panel-2 px-3 py-1.5 font-mono text-[11.5px]">
              <span className="font-semibold">{n}</span>
              <span className="text-muted">owned by {a?.owner ?? b?.owner ?? "unknown"}</span>
            </div>
            <div className="divide-y divide-line font-mono text-[12px]">
              {cols.map((c) => {
                const gone = bc.has(c) && !ac.has(c);
                const added = !bc.has(c) && ac.has(c);
                const retyped = bc.has(c) && ac.has(c) && bc.get(c) !== ac.get(c);
                return (
                  <div key={c} className={cn("flex items-center justify-between px-3 py-1", gone && "bg-direct/10 text-direct", added && "bg-ok/10 text-ok", retyped && "bg-indirect/10 text-indirect")}>
                    <span>
                      {gone ? "− " : added ? "+ " : "  "}
                      {c}
                    </span>
                    <span className="text-[11px] opacity-80">{retyped ? `${bc.get(c)} → ${ac.get(c)}` : (ac.get(c) ?? bc.get(c))}</span>
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function Section({ icon: Icon, title, count, children }: { icon: typeof Info; title: string; count?: number; children: ReactNode }) {
  return (
    <Card className="p-5">
      <CardTitle className="flex items-center gap-2">
        <Icon className="size-4" /> {title}
        {count != null && <span className="font-mono text-[11px] text-muted">· {count}</span>}
      </CardTitle>
      <div className="mt-3">{children}</div>
    </Card>
  );
}

const TABS = ["overview", "workspace", "dependencies", "impact", "ai", "risk", "evidence"] as const;

function Results({ a, report, graph }: { a: Analysis; report: Report; graph: GraphData }) {
  const s = report.summary;
  const [params, setParams] = useSearchParams();
  const tab = TABS.includes(params.get("tab") as (typeof TABS)[number]) ? (params.get("tab") as string) : "overview";
  const [openFile, setOpenFile] = useState<string | null>(report.changed_files[0]?.path ?? null);
  useReveal([report, tab]);
  const affected = report.affected_services.filter((x) => x.state !== "changed");
  const order = ["direct", "indirect", "potential", "unaffected"];
  affected.sort((x, y) => order.indexOf(x.state) - order.indexOf(y.state));
  const apiChanges = report.changes.filter((c) => !isDb(c) && !isConfig(c) && !isEvent(c));
  const eventChanges = report.changes.filter(isEvent);
  const dbChanges = report.changes.filter(isDb);
  const configChanges = report.changes.filter(isConfig);
  const fns = report.code_changes?.functions ?? [];
  const table = report.impact_table ?? [];
  const ai = report.ai;
  const tests = report.tests_by_category ?? {};
  const added = report.changed_files.reduce((n, f) => n + f.additions, 0);
  const removed = report.changed_files.reduce((n, f) => n + f.deletions, 0);
  const sourceService = (report.meta.source_service as string | undefined) ?? a.source_service ?? null;

  return (
    <div>
      {/* header */}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_auto]">
        <div className="rise">
          <div className="mb-2 flex flex-wrap items-center gap-2 font-mono text-[11px] uppercase tracking-[0.14em] text-muted">
            <Link to={`/projects/${a.project_id}`} className="marker px-1">
              {a.project_name}
            </Link>
            <span>·</span>
            <span>{a.id}</span>
            <span>·</span>
            <span>{a.mode}</span>
            {sourceService && (
              <>
                <span>·</span>
                <span>source: {sourceService}</span>
              </>
            )}
            <span>·</span>
            <span>{timeAgo(a.finished_at)}</span>
          </div>
          <h1 className="font-display text-[44px] leading-[0.98] md:text-[56px]">{a.title}</h1>
          <p className="mt-4 max-w-3xl text-[16px] leading-relaxed">{s.headline}</p>
          <div className="mt-5 flex flex-wrap items-center gap-2">
            {IS_DEMO ? (
              <span className="rounded-full border border-dashed border-line-strong px-3 py-1.5 text-[12.5px] text-muted">PDF and JSON export work in the local app</span>
            ) : (
              <>
                <Button variant="secondary" size="sm" asChild>
                  <a href={api.reportUrl(a.id, "pdf")} target="_blank" rel="noreferrer">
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
        <div className="rise sheet relative flex items-center gap-5 self-start p-5" style={{ ["--d" as string]: "120ms", rotate: "1deg" }}>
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
                <span className="size-2.5 rounded-full border border-ink" style={{ background: STATE_HEX[k] }} />
                <span className="w-20 text-muted">{k === "potential" ? "possible" : k}</span>
                <span className="font-display text-xl leading-none">{v}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <Tabs value={tab} onValueChange={(v) => setParams((p) => (p.set("tab", v), p), { replace: true })} className="mt-10">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="workspace">Change workspace · {report.changed_files.length}</TabsTrigger>
          <TabsTrigger value="dependencies">Dependency graph</TabsTrigger>
          <TabsTrigger value="impact">Impact results · {table.filter((r) => r.finding !== "changed").length}</TabsTrigger>
          <TabsTrigger value="ai">AI recommendations</TabsTrigger>
          <TabsTrigger value="risk">Risk</TabsTrigger>
          <TabsTrigger value="evidence">Evidence</TabsTrigger>
        </TabsList>

        {/* overview */}
        <TabsContent value="overview">
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
            <ServiceGraph data={graph} height={430} affected={report.affected_services} colorBy="risk" />
            <div className="space-y-4">
              <Card className="p-5">
                <CardTitle className="flex items-center gap-2">
                  <Bot className="size-4" /> In plain words
                </CardTitle>
                <p className="mt-3 text-[14.5px] leading-relaxed">{ai?.summary ?? s.headline}</p>
                <ul className="mt-3 space-y-2 text-[13.5px]">
                  {table
                    .filter((r) => r.finding !== "changed")
                    .map((r) => (
                      <li key={r.service} className="flex items-start gap-2">
                        <span className="mt-1.5 size-2 shrink-0 rounded-full border border-ink" style={{ background: RISK_HEX[r.risk] }} />
                        <span>
                          <strong>{r.name}</strong>: {FINDING_META[r.finding]?.label.toLowerCase()}
                          {r.relation !== "none" && <span className="text-muted"> ({RELATION_LABEL[r.relation].toLowerCase()} dependency)</span>}
                        </span>
                      </li>
                    ))}
                </ul>
                <button onClick={() => setParams((p) => (p.set("tab", "impact"), p))} className="marker mt-3 px-1 text-[13px]">
                  see why →
                </button>
              </Card>
              {report.corrective_actions.length > 0 && (
                <Card className="bg-lime/60 p-5">
                  <CardTitle className="flex items-center gap-2">
                    <Wrench className="size-3.5" /> How to make it safe
                  </CardTitle>
                  <ul className="mt-3 space-y-3">
                    {report.corrective_actions.slice(0, 3).map((c, i) => (
                      <li key={i} className="text-[13.5px]">
                        <span className="font-medium">{c.action}</span>
                        <span className="block text-muted">{c.why}</span>
                      </li>
                    ))}
                  </ul>
                </Card>
              )}
              {report.coverage && report.coverage.languages.length > 0 && (
                <Card className="p-5">
                  <CardTitle className="flex items-center gap-2">
                    <Languages className="size-3.5" /> Languages read
                  </CardTitle>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {report.coverage.languages.map((l) => (
                      <span
                        key={l.language}
                        title={`${l.files} file(s), ${l.how}. Services: ${l.services.join(", ")}`}
                        className="rounded-full border border-line bg-panel-2 px-2.5 py-0.5 font-mono text-[11.5px] transition-colors hover:border-fg"
                      >
                        {l.language} · {l.files}
                      </span>
                    ))}
                  </div>
                  <p className="mt-3 text-[12.5px] text-muted">
                    Python is parsed with its syntax tree; every other language is read as text for addresses, URLs, gRPC clients, routes and field names.
                    {report.coverage.not_read.length > 0 && (
                      <> Not read: {report.coverage.not_read.map((n) => `${n.extension} (${n.files})`).join(", ")}.</>
                    )}
                  </p>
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

        {/* page 4: change analysis workspace */}
        <TabsContent value="workspace">
          <div className="mb-5 flex flex-wrap gap-3">
            {(
              [
                ["files", report.changed_files.length, ""],
                ["lines added", added, "text-ok"],
                ["lines removed", removed, "text-direct"],
                ["contract changes", report.changes.length, ""],
                ["breaking", report.breaking_changes.length, report.breaking_changes.length ? "text-direct" : "text-ok"],
              ] as const
            ).map(([k, v, c]) => (
              <div key={k} className="sheet px-4 py-2.5">
                <div className={cn("font-display text-3xl leading-none", c)}>{v}</div>
                <div className="mt-1 font-mono text-[10.5px] uppercase tracking-wider text-muted">{k}</div>
              </div>
            ))}
          </div>
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
            <Card>
              <CardHeader>
                <CardTitle>Changed files · click to see the diff</CardTitle>
              </CardHeader>
              <CardContent>
                {report.changed_files.map((f) => (
                  <FileRow key={f.path} f={f} open={openFile === f.path} onToggle={() => setOpenFile(openFile === f.path ? null : f.path)} />
                ))}
              </CardContent>
            </Card>
            <div className="space-y-4">
              <Section icon={Waypoints} title="API endpoints and fields" count={apiChanges.length}>
                {apiChanges.length === 0 ? (
                  <p className="text-[13px] text-muted">No API contract change in OpenAPI specs or handler code.</p>
                ) : (
                  <div className="space-y-3">
                    {apiChanges.map((c) => (
                      <ChangeCard key={c.id} c={c} />
                    ))}
                  </div>
                )}
              </Section>
              <Section icon={Signature} title="Function signatures" count={fns.length}>
                {fns.length === 0 ? (
                  <p className="text-[13px] text-muted">No top-level function or method signature changed.</p>
                ) : (
                  <div className="space-y-2">
                    {fns.map((f, i) => (
                      <div key={i} className="rounded-xl border border-line-strong bg-panel-2 p-3">
                        <div className="flex flex-wrap items-center gap-2 text-[12px]">
                          <Badge tone={f.kind === "removed" ? "red" : f.kind === "added" ? "green" : "orange"}>{f.kind}</Badge>
                          <span className="font-mono">
                            {f.file}
                            {f.line != null && `:${f.line}`}
                          </span>
                        </div>
                        {f.before && <div className="mt-2 rounded bg-direct/10 px-2 py-1 font-mono text-[12px] text-direct">− {f.before}</div>}
                        {f.after && <div className="mt-1 rounded bg-ok/10 px-2 py-1 font-mono text-[12px] text-ok">+ {f.after}</div>}
                      </div>
                    ))}
                  </div>
                )}
              </Section>
              <Section icon={Database} title="Database fields" count={dbChanges.length}>
                {dbChanges.length === 0 ? (
                  <p className="text-[13px] text-muted">No table or column changed in the SQL migrations.</p>
                ) : (
                  <div className="space-y-3">
                    {dbChanges.map((c) => (
                      <ChangeCard key={c.id} c={c} />
                    ))}
                    {report.database && <SchemaDiff before={report.database.before} after={report.database.after} />}
                  </div>
                )}
              </Section>
              <Section icon={Settings2} title="Configuration and events" count={configChanges.length + eventChanges.length}>
                {configChanges.length + eventChanges.length === 0 ? (
                  <p className="text-[13px] text-muted">No configuration value or event schema changed.</p>
                ) : (
                  <div className="space-y-3">
                    {[...eventChanges, ...configChanges].map((c) => (
                      <ChangeCard key={c.id} c={c} />
                    ))}
                  </div>
                )}
              </Section>
            </div>
          </div>
        </TabsContent>

        {/* page 5: dependency visualization */}
        <TabsContent value="dependencies">
          <ServiceGraph data={graph} height={600} affected={report.affected_services} colorBy="risk" />
          {report.dependency_paths.length > 0 && (
            <div className="mt-6 space-y-4">
              <h3 className="font-display text-3xl">How the change travels</h3>
              {report.dependency_paths.map((p, i) => (
                <Card key={i} hover className="reveal p-5" style={{ ["--d" as string]: `${i * 60}ms` }}>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[11px] font-semibold">{p.change_id}</span>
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
                          }}>
                          {n}
                        </span>
                        {j < p.names.length - 1 && (
                          <span className="flex items-center gap-1 font-mono text-[11px] text-muted">
                            {p.steps[j]?.field && <span>{p.steps[j].field}</span>}
                            <ArrowRight className="size-4 text-fg" />
                          </span>
                        )}
                      </span>
                    ))}
                  </div>
                  <div className="mt-4 space-y-3">
                    {p.steps.map((st, j) => (
                      <div key={j} className="border-l-2 border-dashed border-line-strong pl-3">
                        <div className="text-[13px]">
                          <span className="text-muted">hop {j + 1}:</span> {st.from} → {st.to}
                          {st.field && (
                            <>
                              {" "}
                              reading <code className="font-mono">{st.field}</code>
                            </>
                          )}
                        </div>
                        {st.propagation && (
                          <div className="mt-1 text-[12px] text-muted">
                            carried on as <code className="font-mono">{st.propagation.to_field}</code> via {st.propagation.channel}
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

        {/* page 6: impact analysis results */}
        <TabsContent value="impact">
          <Card className="overflow-hidden p-0">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-left text-[14px]">
                <thead>
                  <tr className="border-b-[1.5px] border-ink bg-panel-2 font-mono text-[11px] uppercase tracking-wider text-muted">
                    <th className="px-4 py-3 font-medium">Service</th>
                    <th className="px-4 py-3 font-medium">Impact</th>
                    <th className="px-4 py-3 font-medium">Finding</th>
                    <th className="px-4 py-3 font-medium">Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {table.map((r, i) => (
                    <tr key={r.service} className="reveal border-b border-line align-top transition-colors last:border-0 hover:bg-lime/25" style={{ ["--d" as string]: `${i * 50}ms` }}>
                      <td className="px-4 py-3.5">
                        <div className="flex items-center gap-2 font-medium">
                          <span className="size-2.5 shrink-0 rounded-full border border-ink" style={{ background: RISK_HEX[r.risk] }} title={`${r.risk} risk`} />
                          {r.name}
                        </div>
                        <div className="mt-0.5 pl-[18px] font-mono text-[10.5px] text-muted">{r.criticality} criticality</div>
                      </td>
                      <td className="px-4 py-3.5">
                        <span className={cn("font-mono text-[12px] font-semibold uppercase", r.relation === "none" ? "text-muted" : r.relation === "changed" ? "text-changed" : "")}>
                          {r.relation === "none" ? "No detected impact" : RELATION_LABEL[r.relation]}
                        </span>
                      </td>
                      <td className="px-4 py-3.5">
                        <Badge tone={FINDING_META[r.finding]?.tone}>{FINDING_META[r.finding]?.label}</Badge>
                      </td>
                      <td className="max-w-[520px] px-4 py-3.5 text-[13px] leading-relaxed">
                        {r.reason}
                        {r.evidence && (
                          <div className="mt-2">
                            <EvidenceLine ev={r.evidence} />
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-[12.5px] text-muted">
            {(["confirmed", "possible", "compatible", "none"] as const).map((k) => (
              <span key={k}>
                <strong className="text-fg">{FINDING_META[k].label}:</strong> {FINDING_META[k].note}
              </span>
            ))}
          </div>
          <p className="mt-3 flex items-start gap-2 text-[13px]">
            <TriangleAlert className="mt-0.5 size-4 shrink-0 text-indirect" />A dependency does not mean a service will fail. Only "confirmed" rows have code that reads what changed.
          </p>

          <h3 className="mt-10 font-display text-3xl">Service by service</h3>
          <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            {affected.map((sv, i) => (
              <div
                key={sv.service}
                className="reveal sheet p-5"
                style={{ ["--d" as string]: `${i * 60}ms`, boxShadow: `3px 3px 0 ${sv.state === "unaffected" ? "var(--color-ink)" : STATE_HEX[sv.state]}` }}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-display text-3xl leading-none">{sv.name}</div>
                  <div className="flex items-center gap-1.5">
                    <StateBadge state={sv.state} />
                    <ConfidenceBadge value={sv.confidence} />
                    <Badge>{sv.criticality}</Badge>
                  </div>
                </div>
                {sv.reasons.map((r, j) => (
                  <div key={j} className="mt-4">
                    <p className="text-[14px] leading-relaxed">{r.explanation}</p>
                    {r.path.length > 1 && <div className="mt-1.5 font-mono text-[11px] text-muted">path: {r.path.join(" → ")}</div>}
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

        {/* page 7: AI recommendations */}
        <TabsContent value="ai">
          {ai && (
            <div className="grid gap-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
              <div className="space-y-4">
                <div className="sheet relative p-6" style={{ rotate: "-0.4deg" }}>
                  <span className="tape -top-3 left-10" />
                  <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] uppercase tracking-[0.14em] text-muted">
                    <Bot className="size-4" /> explanation · {ai.source === "gemini" ? `Gemini ${ai.model ?? ""}` : "rule-based from the evidence"}
                  </div>
                  <p className="mt-3 font-display text-[28px] leading-[1.15]">{ai.summary}</p>
                  {ai.note && <p className="mt-3 text-[12.5px] text-muted">{ai.note}</p>}
                </div>
                {ai.impact_explanation.length > 0 && (
                  <Section icon={Info} title="Why each service may be affected">
                    <ul className="space-y-2.5 text-[14px] leading-relaxed">
                      {ai.impact_explanation.map((t, i) => (
                        <li key={i}>{t}</li>
                      ))}
                    </ul>
                  </Section>
                )}
                {ai.potential_failures.length > 0 && (
                  <Section icon={TriangleAlert} title="Potential consequences">
                    <ul className="list-disc space-y-1.5 pl-5 text-[14px]">
                      {ai.potential_failures.map((t, i) => (
                        <li key={i}>{t}</li>
                      ))}
                    </ul>
                  </Section>
                )}
                {report.corrective_actions.length > 0 && (
                  <Section icon={Wrench} title="Suggested code changes" count={report.corrective_actions.length}>
                    <div className="space-y-4">
                      {report.corrective_actions.map((c, i) => (
                        <div key={i}>
                          <div className="text-[14px] font-medium">{c.action}</div>
                          <div className="text-[13px] text-muted">{c.why}</div>
                          {c.code && <Patch text={c.code} />}
                        </div>
                      ))}
                    </div>
                  </Section>
                )}
              </div>
              <div className="space-y-4">
                {(["unit", "integration", "contract"] as const).map((k) => (
                  <Section key={k} icon={FlaskConical} title={`Recommended ${k} tests`} count={tests[k]?.length ?? 0}>
                    {(tests[k] ?? []).length === 0 ? (
                      <p className="text-[13px] text-muted">None needed for this change.</p>
                    ) : (
                      <div className="space-y-3">
                        {tests[k].map((t, i) => (
                          <div key={i} className="rounded-xl border border-line-strong bg-panel-2 p-3 transition-colors hover:border-ink">
                            <div className="flex items-start justify-between gap-2">
                              <div className="text-[14px] font-medium leading-snug">{t.title}</div>
                              <Badge tone={t.priority === "high" ? "red" : t.priority === "medium" ? "orange" : "neutral"}>{t.priority}</Badge>
                            </div>
                            <p className="mt-1.5 text-[12.5px] text-muted">{t.reason}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </Section>
                ))}
                <p className="font-hand text-lg text-muted">{ai.disclaimer}</p>
              </div>
            </div>
          )}
        </TabsContent>

        <TabsContent value="risk">
          <div className="grid gap-6 lg:grid-cols-[auto_minmax(0,1fr)]">
            <Card className="flex flex-col items-center p-6">
              <RiskGauge score={report.risk.score} level={report.risk.level} size={200} />
              <div className="mt-3 flex gap-1 font-mono text-[10px]">
                {LEVEL_BANDS.map((b) => (
                  <span key={b.level} className="rounded-full border px-2 py-0.5" style={{ borderColor: LEVEL_HEX[b.level], color: LEVEL_HEX[b.level] }}>
                    {b.level} {b.from}–{b.to}
                  </span>
                ))}
              </div>
              <Scribble className="mt-4 max-w-[220px] text-center text-lg text-muted">a weighted score, not a probability</Scribble>
            </Card>
            <Card className="p-6">
              <CardTitle>Where the points come from</CardTitle>
              <div className="mt-4 space-y-4">
                {report.risk.factors.map((f, i) => (
                  <div key={i}>
                    <div className="flex items-baseline justify-between gap-4">
                      <span className="text-[14px] font-medium">{f.factor}</span>
                      <span className="font-display text-2xl">
                        +{f.points}
                        {f.max != null && <span className="text-[15px] text-muted"> / {f.max}</span>}
                      </span>
                    </div>
                    <div className="mt-1.5 h-2.5 overflow-hidden rounded-full border border-ink bg-panel-2">
                      <div className="h-full rounded-full bg-ink transition-all duration-700" style={{ width: `${Math.min(100, (f.points / (f.max || 50)) * 100)}%` }} />
                    </div>
                    <div className="mt-1 text-[12.5px] text-muted">{f.detail}</div>
                  </div>
                ))}
              </div>
              <p className="mt-6 border-t border-dashed border-line-strong pt-4 text-[13.5px] leading-relaxed">{report.risk.explanation}</p>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="evidence">
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
            <Card>
              <CardHeader>
                <CardTitle>Dependencies the analysis used · {report.dependencies.length}</CardTitle>
              </CardHeader>
              <CardContent>
                {report.dependencies.map((d, i) => (
                  <div key={i} className="border-b border-line py-3 last:border-0">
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
                <Download className="size-3.5" /> analysis took {report.duration_ms} ms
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
