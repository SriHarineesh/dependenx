import {
  Background,
  BackgroundVariant,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Crosshair, Maximize2, Route, X } from "lucide-react";
import { memo, useEffect, useMemo, useState } from "react";
import type { AffectedService, DependencyRec, GraphData, GraphEdge, GraphNode } from "@/lib/types";
import { cn, RISK_HEX, RISK_LABEL, STATE_HEX, STATE_META } from "@/lib/utils";
import { ConfidenceBadge, EvidenceLine, StateBadge } from "./common";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";

const NODE_W = 210;
const NODE_H = 78;
const COL_GAP = 120;
const ROW_GAP = 34;

/** Layered left-to-right layout: providers left, consumers right (edges point in the direction of impact). */
function layout(nodes: GraphNode[], edges: GraphEdge[]): Record<string, { x: number; y: number }> {
  const ids = nodes.map((n) => n.id);
  const incoming: Record<string, string[]> = Object.fromEntries(ids.map((i) => [i, []]));
  const outgoing: Record<string, string[]> = Object.fromEntries(ids.map((i) => [i, []]));
  for (const e of edges) {
    if (e.source === e.target || !(e.source in incoming) || !(e.target in incoming)) continue;
    outgoing[e.source].push(e.target);
    incoming[e.target].push(e.source);
  }
  // Longest-path layering with a Kahn pass; nodes left over by cycles get layered by their placed predecessors.
  const layer: Record<string, number> = {};
  const indeg: Record<string, number> = Object.fromEntries(ids.map((i) => [i, incoming[i].length]));
  const queue = ids.filter((i) => indeg[i] === 0);
  queue.forEach((i) => (layer[i] = 0));
  while (queue.length) {
    const n = queue.shift()!;
    for (const m of outgoing[n]) {
      layer[m] = Math.max(layer[m] ?? 0, layer[n] + 1);
      if (--indeg[m] === 0) queue.push(m);
    }
  }
  for (const i of ids) {
    if (layer[i] == null) {
      const placed = incoming[i].filter((p) => layer[p] != null).map((p) => layer[p]);
      layer[i] = placed.length ? Math.max(...placed) + 1 : 0;
    }
  }
  const cols: Record<number, string[]> = {};
  for (const i of ids) (cols[layer[i]] ??= []).push(i);
  // Order each column by the average row of its predecessors to reduce crossings.
  const row: Record<string, number> = {};
  const maxCount = Math.max(...Object.values(cols).map((c) => c.length));
  const pos: Record<string, { x: number; y: number }> = {};
  Object.keys(cols)
    .map(Number)
    .sort((a, b) => a - b)
    .forEach((c) => {
      const col = cols[c];
      col.sort((a, b) => {
        const avg = (x: string) => {
          const ps = incoming[x].filter((p) => row[p] != null);
          return ps.length ? ps.reduce((s, p) => s + row[p], 0) / ps.length : 0;
        };
        return avg(a) - avg(b) || a.localeCompare(b);
      });
      const offset = ((maxCount - col.length) * (NODE_H + ROW_GAP)) / 2;
      col.forEach((id, r) => {
        row[id] = r;
        pos[id] = { x: c * (NODE_W + COL_GAP), y: offset + r * (NODE_H + ROW_GAP) };
      });
    });
  return pos;
}

export type ColorMode = "risk" | "impact";

/** The colour of a node: by risk band (red / orange / green) or by impact state. */
export function nodeHex(node: GraphNode, mode: ColorMode): string {
  if (mode === "risk" && node.risk) return RISK_HEX[node.risk] ?? RISK_HEX.low;
  return STATE_HEX[node.state] ?? STATE_HEX.unaffected;
}

type ServiceNodeData = { node: GraphNode; dimmed: boolean; selected: boolean; highlighted: boolean; mode: ColorMode };

const ServiceNode = memo(function ServiceNode({ data }: NodeProps<Node<ServiceNodeData>>) {
  const { node, dimmed, selected, highlighted, mode } = data;
  const color = nodeHex(node, mode);
  const affected = mode === "risk" ? node.risk != null : node.state !== "unaffected";
  return (
    <div
      className={cn(
        "relative rounded-xl border-[1.5px] bg-elevated px-3 py-2.5 transition-all duration-200 hover:-translate-y-0.5",
        dimmed ? "opacity-25" : "opacity-100",
        selected ? "ring-2 ring-offset-2 ring-offset-bg" : "",
      )}
      style={{
        width: NODE_W,
        borderColor: "var(--color-ink)",
        background: affected ? `color-mix(in oklab, ${color} 12%, var(--color-elevated))` : undefined,
        boxShadow: `${highlighted ? 5 : 3}px ${highlighted ? 5 : 3}px 0 ${affected ? color : "var(--color-ink)"}`,
        ["--tw-ring-color" as string]: color,
      }}>
      <Handle type="target" position={Position.Left} className="!size-2 !border-[1.5px] !border-ink !bg-elevated" />
      <div className="flex items-center gap-2">
        <span className={cn("size-2.5 shrink-0 rounded-full border border-ink", node.state === "direct" && "pulse-ring")} style={{ background: color }} />
        <span className="truncate text-[13px] font-semibold text-fg">{node.name}</span>
        {mode === "risk" && node.state === "changed" && (
          <span className="ml-auto rounded-full border border-ink bg-changed px-1.5 font-mono text-[9px] uppercase text-white">changed</span>
        )}
      </div>
      <div className="mt-1.5 flex items-center justify-between text-[11px]">
        <span className="font-mono text-[10.5px]" style={{ color: affected ? color : "var(--color-muted)" }}>
          {mode === "risk" && node.risk ? `${RISK_LABEL[node.risk] ?? node.risk} · ${node.state === "unaffected" ? "no impact found" : node.state}` : (STATE_META[node.state]?.label ?? node.state)}
        </span>
        <span className="rounded-full border border-line-strong px-1.5 py-px font-mono text-[10px] text-muted">{node.criticality}</span>
      </div>
      <Handle type="source" position={Position.Right} className="!size-2 !border-[1.5px] !border-ink !bg-elevated" />
    </div>
  );
});

const nodeTypes = { service: ServiceNode };

const EDGE_DASH: Record<string, string | undefined> = { confirmed: undefined, inferred: "7 5", declared: "2 5" };

export interface ServiceGraphProps {
  data: GraphData;
  height?: number | string;
  compact?: boolean;
  affected?: AffectedService[];
  className?: string;
  /** Start in risk colours (red / orange / green) or impact-state colours. */
  colorBy?: ColorMode;
}

export function ServiceGraph(props: ServiceGraphProps) {
  return (
    <ReactFlowProvider>
      <GraphInner {...props} />
    </ReactFlowProvider>
  );
}

const FILTERS = ["changed", "direct", "indirect", "potential", "unaffected"] as const;

function GraphInner({ data, height = 560, compact = false, affected, className, colorBy = "impact" }: ServiceGraphProps) {
  const hasRisk = data.nodes.some((n) => n.risk);
  const [mode, setMode] = useState<ColorMode>(colorBy === "risk" && hasRisk ? "risk" : "impact");
  const { fitView } = useReactFlow();
  const [selected, setSelected] = useState<{ type: "node" | "edge"; id: string } | null>(null);
  const [pathIdx, setPathIdx] = useState<number | null>(null);
  const [visible, setVisible] = useState<Record<string, boolean>>(Object.fromEntries(FILTERS.map((f) => [f, true])));

  const positions = useMemo(() => layout(data.nodes, data.edges), [data]);
  const byId = useMemo(() => Object.fromEntries(data.nodes.map((n) => [n.id, n])), [data]);

  const activePath = pathIdx != null ? data.impact_paths[pathIdx] : null;
  const pathNodes = useMemo(() => new Set(activePath?.path ?? []), [activePath]);
  const pathEdges = useMemo(() => {
    const s = new Set<string>();
    activePath?.path.forEach((n, i) => i > 0 && s.add(`${activePath.path[i - 1]}->${n}`));
    return s;
  }, [activePath]);

  const shown = (n: GraphNode) => visible[n.state] ?? true;

  const nodes: Node<ServiceNodeData>[] = useMemo(
    () =>
      data.nodes.filter(shown).map((n) => ({
        id: n.id,
        type: "service",
        position: positions[n.id] ?? { x: 0, y: 0 },
        data: {
          node: n,
          dimmed: activePath ? !pathNodes.has(n.id) : false,
          highlighted: pathNodes.has(n.id),
          selected: selected?.type === "node" && selected.id === n.id,
          mode,
        },
      })),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [data, positions, activePath, pathNodes, selected, visible, mode],
  );

  const edges: Edge[] = useMemo(
    () =>
      data.edges
        .filter((e) => byId[e.source] && byId[e.target] && shown(byId[e.source]) && shown(byId[e.target]))
        .map((e) => {
          const onPath = activePath ? pathEdges.has(e.id) : e.on_impact_path;
          const target = byId[e.target];
          const targetState = target?.state;
          const color = !onPath
            ? "#8f8776"
            : mode === "risk" && target?.risk
              ? nodeHex(target, "risk")
              : STATE_HEX[targetState === "indirect" ? "indirect" : targetState === "potential" ? "potential" : "direct"];
          const isSel = selected?.type === "edge" && selected.id === e.id;
          return {
            id: e.id,
            source: e.source,
            target: e.target,
            animated: onPath,
            label: compact ? undefined : e.types.filter((t) => t !== "declared" && t !== "config").join(" · ") || e.types.join(" · "),
            labelStyle: { fill: onPath ? color : "#5e584c", fontSize: 10, fontFamily: "var(--font-mono)" },
            labelBgPadding: [4, 2] as [number, number],
            labelBgBorderRadius: 4,
            style: {
              stroke: isSel ? "#17150f" : color,
              strokeWidth: onPath || isSel ? 2.4 : 1.4,
              strokeDasharray: EDGE_DASH[e.confidence],
              opacity: activePath && !onPath ? 0.2 : 1,
            },
            markerEnd: { type: MarkerType.ArrowClosed, color: isSel ? "#17150f" : color, width: 16, height: 16 },
          };
        }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [data, byId, activePath, pathEdges, selected, visible, compact, mode],
  );

  useEffect(() => {
    const t = setTimeout(() => fitView({ padding: 0.18, duration: 300 }), 30);
    return () => clearTimeout(t);
  }, [data, visible, fitView]);

  return (
    <div className={cn("relative overflow-hidden rounded-2xl border-[1.5px] border-ink bg-panel/70 grid-bg", className)} style={{ height }}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.18 }}
        minZoom={0.3}
        maxZoom={2}
        nodesConnectable={false}
        nodesDraggable={!compact}
        zoomOnScroll={!compact}
        panOnDrag
        onNodeClick={(_, n) => !compact && setSelected({ type: "node", id: n.id })}
        onEdgeClick={(_, e) => !compact && setSelected({ type: "edge", id: e.id })}
        onPaneClick={() => setSelected(null)}
        proOptions={{ hideAttribution: true }}>
        <Background variant={BackgroundVariant.Dots} gap={22} size={1} color="#c9bfa9" />
        {!compact && <Controls showInteractive={false} position="bottom-left" />}
        {!compact && (typeof height !== "number" || height >= 520) && (
          <MiniMap
            position="bottom-right"
            pannable
            zoomable
            nodeColor={(n) => nodeHex((n.data as ServiceNodeData).node, mode)}
            maskColor="rgba(239,233,221,0.7)"
          />
        )}
      </ReactFlow>

      {!compact && (
        <div className="pointer-events-none absolute inset-x-3 top-3 flex flex-wrap items-start justify-between gap-2">
          <div className="pointer-events-auto flex flex-wrap items-center gap-1 rounded-full border-[1.5px] border-ink bg-panel p-1 shadow-[2px_2px_0_var(--color-ink)]">
            {FILTERS.map((f) => (
              <button
                key={f}
                onClick={() => setVisible((v) => ({ ...v, [f]: !v[f] }))}
                className={cn(
                  "flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] transition-all",
                  visible[f] ? "bg-ink/5 text-fg hover:bg-lime" : "text-subtle line-through hover:text-fg",
                )}
                title={visible[f] ? `Hide ${STATE_META[f].label.toLowerCase()} services` : `Show ${STATE_META[f].label.toLowerCase()} services`}>
                <span className="size-2 rounded-full" style={{ background: STATE_HEX[f] }} />
                {f === "unaffected" ? "Unaffected" : f === "potential" ? "Potential" : STATE_META[f].label.split(" ")[0]}
              </button>
            ))}
            {hasRisk && (
              <button
                onClick={() => setMode((m) => (m === "risk" ? "impact" : "risk"))}
                className="ml-1 rounded-full border border-ink px-2.5 py-1 font-mono text-[10.5px] transition-all hover:bg-lime"
                title="Switch node colours between risk level and impact state">
                colour: {mode === "risk" ? "risk" : "impact"}
              </button>
            )}
            <Button variant="ghost" size="sm" className="h-7" onClick={() => fitView({ padding: 0.18, duration: 300 })} title="Fit to view">
              <Maximize2 />
            </Button>
          </div>
          {data.impact_paths.length > 0 && (
            <div className="pointer-events-auto flex max-w-full flex-wrap items-center gap-1 rounded-full border-[1.5px] border-ink bg-panel p-1 shadow-[2px_2px_0_var(--color-ink)]">
              <Route className="ml-1 size-3.5 text-muted" />
              {data.impact_paths.map((p, i) => (
                <button
                  key={i}
                  onClick={() => setPathIdx(pathIdx === i ? null : i)}
                  className={cn(
                    "rounded-full px-2.5 py-1 font-mono text-[11px] transition-all",
                    pathIdx === i ? "bg-direct text-white" : "text-muted hover:bg-lime hover:text-fg",
                  )}
                  title={`Highlight path ${p.names.join(" → ")}`}>
                  {p.change_id}: {p.names.map((n) => n.replace(/ Service$/, "")).join(" → ")}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {!compact && <Legend mode={mode} />}

      {selected && (
        <DetailPanel
          data={data}
          selected={selected}
          affected={affected}
          onClose={() => setSelected(null)}
          onFocusPath={(path) => {
            const i = data.impact_paths.findIndex((p) => p.path.join() === path.join());
            setPathIdx(i >= 0 ? i : null);
          }}
        />
      )}
    </div>
  );
}

function Legend({ mode }: { mode: ColorMode }) {
  return (
    <div className="pointer-events-none absolute bottom-3 left-14 hidden flex-wrap items-center gap-x-4 gap-y-1 rounded-xl border-[1.5px] border-ink bg-panel px-3 py-2 text-[11px] text-muted md:flex">
      {mode === "risk"
        ? (["high", "medium", "low"] as const).map((r) => (
            <span key={r} className="flex items-center gap-1.5">
              <span className="size-2 rounded-full border border-ink/50" style={{ background: RISK_HEX[r] }} />
              {r === "low" ? "Low or no detected impact" : `${RISK_LABEL[r]} risk`}
            </span>
          ))
        : (["changed", "direct", "indirect", "potential", "unaffected"] as const).map((s) => (
            <span key={s} className="flex items-center gap-1.5">
              <span className="size-2 rounded-full border border-ink/50" style={{ background: STATE_HEX[s] }} />
              {STATE_META[s].label}
            </span>
          ))}
      <span className="flex items-center gap-1.5">
        <svg width="22" height="6"><line x1="0" y1="3" x2="22" y2="3" stroke="#5e584c" strokeWidth="1.6" /></svg>confirmed in code
      </span>
      <span className="flex items-center gap-1.5">
        <svg width="22" height="6"><line x1="0" y1="3" x2="22" y2="3" stroke="#5e584c" strokeWidth="1.6" strokeDasharray="5 3" /></svg>inferred
      </span>
      <span className="flex items-center gap-1.5">
        <svg width="22" height="6"><line x1="0" y1="3" x2="22" y2="3" stroke="#5e584c" strokeWidth="1.6" strokeDasharray="1.5 3" /></svg>declared only
      </span>
    </div>
  );
}

function DepList({ title, deps }: { title: string; deps: DependencyRec[] }) {
  if (!deps.length) return null;
  return (
    <div className="mt-4">
      <div className="mb-2 text-[11px] font-medium uppercase tracking-wider text-subtle">{title}</div>
      <div className="space-y-2">
        {deps.map((d, i) => (
          <div key={i} className="rounded-xl border border-line-strong bg-panel-2 p-2.5 transition-colors hover:border-ink">
            <div className="mb-1 flex flex-wrap items-center gap-1.5">
              <Badge>{d.type}</Badge>
              <ConfidenceBadge value={d.confidence} />
              {d.channel && <span className="font-mono text-[11px] text-muted">{d.channel}</span>}
            </div>
            <p className="text-xs leading-5 text-fg/90">{d.description}</p>
            {d.evidence.slice(0, 2).map((ev, j) => (
              <div key={j} className="mt-1.5">
                <EvidenceLine ev={ev} />
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

function DetailPanel({
  data,
  selected,
  affected,
  onClose,
  onFocusPath,
}: {
  data: GraphData;
  selected: { type: "node" | "edge"; id: string };
  affected?: AffectedService[];
  onClose: () => void;
  onFocusPath: (path: string[]) => void;
}) {
  const node = selected.type === "node" ? data.nodes.find((n) => n.id === selected.id) : undefined;
  const edge = selected.type === "edge" ? data.edges.find((e) => e.id === selected.id) : undefined;
  const name = (id: string) => data.nodes.find((n) => n.id === id)?.name ?? id;
  const info = node && affected?.find((a) => a.service === node.id);
  return (
    <aside className="rise absolute inset-y-3 right-3 z-10 flex w-[min(380px,calc(100%-1.5rem))] flex-col overflow-hidden rounded-2xl border-[1.5px] border-ink bg-panel shadow-[5px_5px_0_var(--color-ink)]">
      <div className="flex items-start justify-between gap-2 border-b border-line px-4 py-3">
        <div className="min-w-0">
          <div className="font-mono text-[10.5px] uppercase tracking-[0.16em] text-muted">{node ? "Service" : "Dependency"}</div>
          <div className="truncate font-display text-2xl leading-tight">{node ? node.name : edge ? `${name(edge.source)} → ${name(edge.target)}` : ""}</div>
        </div>
        <button onClick={onClose} className="text-muted hover:text-fg" aria-label="Close details">
          <X className="size-4" />
        </button>
      </div>
      <div className="flex-1 overflow-y-auto px-4 py-3 text-sm">
        {node && (
          <>
            <div className="flex flex-wrap items-center gap-1.5">
              <StateBadge state={node.state} />
              <Badge>criticality: {node.criticality}</Badge>
              {node.confidence && <ConfidenceBadge value={node.confidence} />}
            </div>
            {node.description && <p className="mt-3 text-xs leading-5 text-muted">{node.description}</p>}
            <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
              {node.owner && (
                <>
                  <dt className="text-subtle">Owner</dt>
                  <dd>{node.owner}</dd>
                </>
              )}
              {node.path && (
                <>
                  <dt className="text-subtle">Path</dt>
                  <dd className="font-mono">{node.path}</dd>
                </>
              )}
            </dl>
            {info && (info.reasons.length > 0 || info.notes.length > 0) && (
              <div className="mt-4">
                <div className="mb-2 text-[11px] font-medium uppercase tracking-wider text-subtle">Why</div>
                {info.reasons.map((r, i) => (
                  <div key={i} className="mb-2 rounded-xl border border-line-strong bg-panel-2 p-2.5 transition-colors hover:border-ink">
                    <p className="text-xs leading-5">{r.explanation}</p>
                    {r.evidence.slice(0, 2).map((ev, j) => (
                      <div key={j} className="mt-1.5">
                        <EvidenceLine ev={ev} />
                      </div>
                    ))}
                    {r.path.length > 1 && (
                      <button onClick={() => onFocusPath(r.path)} className="mt-2 flex items-center gap-1 text-[11px] text-brand hover:underline">
                        <Crosshair className="size-3" /> Highlight path {r.path.map(name).join(" → ")}
                      </button>
                    )}
                  </div>
                ))}
                {info.notes.map((n, i) => (
                  <p key={i} className="mb-1 text-xs leading-5 text-muted">
                    {n}
                  </p>
                ))}
              </div>
            )}
            <DepList title="Depends on (calls / consumes)" deps={data.edges.filter((e) => e.target === node.id).flatMap((e) => e.dependencies)} />
            <DepList title="Used by" deps={data.edges.filter((e) => e.source === node.id).flatMap((e) => e.dependencies)} />
          </>
        )}
        {edge && (
          <>
            <div className="flex flex-wrap gap-1.5">
              <ConfidenceBadge value={edge.confidence} />
              {edge.on_impact_path && <Badge tone="red">on impact path</Badge>}
            </div>
            <p className="mt-2 text-xs text-muted">
              Arrows point from the provider to the consumer: a change in {name(edge.source)} can reach {name(edge.target)}.
            </p>
            <DepList title="Evidence" deps={edge.dependencies} />
          </>
        )}
      </div>
    </aside>
  );
}
