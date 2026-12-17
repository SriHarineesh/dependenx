import { AlertTriangle, FileCode2, Inbox, Loader2 } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import type { Evidence } from "@/lib/types";
import { cn, LEVEL_HEX, STATE_META } from "@/lib/utils";
import { Badge } from "./ui/badge";

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("group/logo flex items-center gap-2", className)}>
      <svg viewBox="0 0 36 36" className="size-8 transition-transform duration-500 group-hover/logo:rotate-[-12deg]" aria-hidden>
        <rect x="1.5" y="1.5" width="33" height="33" rx="9" fill="var(--color-lime)" stroke="var(--color-ink)" strokeWidth="1.5" />
        <path d="M11 18 24.5 10.5M11 18l13.5 7.5" stroke="var(--color-ink)" strokeWidth="1.6" strokeLinecap="round" />
        <circle cx="11" cy="18" r="3.6" fill="var(--color-changed)" stroke="var(--color-ink)" strokeWidth="1.3" />
        <circle cx="25" cy="10.5" r="3.6" fill="var(--color-direct)" stroke="var(--color-ink)" strokeWidth="1.3" />
        <circle cx="25" cy="25.5" r="3.6" fill="var(--color-indirect)" stroke="var(--color-ink)" strokeWidth="1.3" />
      </svg>
      <span className="text-[17px] font-semibold tracking-tight">
        Dependen<span className="font-display text-[22px] italic text-direct">X</span>
      </span>
    </span>
  );
}

export function RiskBadge({ level, score, className }: { level?: string | null; score?: number | null; className?: string }) {
  if (!level) return <Badge className={className}>n/a</Badge>;
  const tone = level === "HIGH" ? "red" : level === "MEDIUM" ? "orange" : "green";
  return (
    <Badge tone={tone} className={cn("font-semibold", className)}>
      {level}
      {score != null && <span className="font-mono opacity-80">· {score}</span>}
    </Badge>
  );
}

export function StateBadge({ state }: { state: string }) {
  const meta = STATE_META[state] ?? STATE_META.unaffected;
  const tone = state === "direct" ? "red" : state === "indirect" ? "orange" : state === "changed" ? "brand" : state === "potential" ? "violet" : "neutral";
  return (
    <Badge tone={tone}>
      <span className={cn("size-1.5 rounded-full", meta.color)} />
      {meta.label}
    </Badge>
  );
}

export function ConfidenceBadge({ value }: { value?: string | null }) {
  if (!value) return null;
  const tone = value === "confirmed" || value === "high" ? "green" : value === "inferred" || value === "medium" || value === "declared" ? "orange" : "violet";
  return <Badge tone={tone}>{value}</Badge>;
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn("size-4 animate-spin text-muted", className)} />;
}

export function PageHeader({ title, description, actions, eyebrow }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; eyebrow?: ReactNode }) {
  return (
    <div className="rise mb-8 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <div className="mb-2 font-mono text-[11px] uppercase tracking-[0.18em] text-muted">{eyebrow}</div>}
        <h1 className="font-display text-[44px] leading-[0.95] tracking-tight md:text-[54px]">{title}</h1>
        {description && <p className="mt-3 max-w-2xl text-[15px] leading-relaxed text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function EmptyState({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border-[1.5px] border-dashed border-line-strong bg-panel/50 px-6 py-14 text-center">
      <div className="mb-3 grid size-10 place-items-center rounded-lg bg-panel-2 text-muted">{icon ?? <Inbox className="size-5" />}</div>
      <div className="font-display text-2xl">{title}</div>
      {children && <div className="mt-1 max-w-md text-sm text-muted">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-start gap-2 rounded-xl border-[1.5px] border-direct bg-direct/10 px-3 py-2 text-sm text-direct">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" />
      <div>{children}</div>
    </div>
  );
}

export function EvidenceLine({ ev }: { ev: Evidence }) {
  return (
    <div className="flex items-start gap-2 rounded-lg border border-line-strong bg-[#1a1813] px-2.5 py-1.5 font-mono text-[11.5px] leading-5 text-[#ece4d2] transition-colors hover:border-ink">
      <FileCode2 className="mt-0.5 size-3.5 shrink-0 text-[#a8a08e]" />
      <div className="min-w-0 flex-1">
        <span className="break-all text-[#9fb2ff]">{ev.file}</span>
        {ev.line != null && <span className="text-[#d4f25a]">:{ev.line}</span>}
        {ev.side && <span className="ml-2 rounded bg-white/10 px-1 text-[10px] uppercase text-[#a8a08e]">{ev.side}</span>}
        <span className="ml-2 rounded bg-white/10 px-1 text-[10px] uppercase text-[#a8a08e]">{ev.kind}</span>
        {ev.snippet && <div className="truncate">{ev.snippet}</div>}
      </div>
    </div>
  );
}

export function RiskGauge({ score, level, size = 132 }: { score: number; level: string; size?: number }) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const arc = c * 0.75;
  const val = arc * (Math.min(100, Math.max(0, score)) / 100);
  const color = LEVEL_HEX[level] ?? "#5b8cff";
  return (
    <svg viewBox="0 0 132 132" width={size} height={size} role="img" aria-label={`Risk ${score} of 100, ${level}`}>
      <g transform="rotate(135 66 66)">
        <circle cx="66" cy="66" r={r} fill="none" stroke="var(--color-line)" strokeWidth="10" strokeDasharray={`${arc} ${c}`} strokeLinecap="round" />
        <circle cx="66" cy="66" r={r} fill="none" stroke={color} strokeWidth="10" strokeDasharray={`${val} ${c}`} strokeLinecap="round"
          style={{ transition: "stroke-dasharray .6s ease" }} />
      </g>
      <text x="66" y="66" textAnchor="middle" fill="var(--color-ink)" fontSize="38" fontFamily="var(--font-display)">{score}</text>
      <text x="66" y="86" textAnchor="middle" fill={color} fontSize="10.5" fontWeight="700" letterSpacing="2" fontFamily="var(--font-mono)">{level}</text>
    </svg>
  );
}

/** Adds .is-in to every .reveal child when it scrolls into view. */
export function useReveal(deps: unknown[] = []) {
  useEffect(() => {
    const els = Array.from(document.querySelectorAll<HTMLElement>(".reveal:not(.is-in)"));
    if (!("IntersectionObserver" in window)) {
      els.forEach((e) => e.classList.add("is-in"));
      return;
    }
    const io = new IntersectionObserver(
      (entries) => entries.forEach((en) => en.isIntersecting && (en.target.classList.add("is-in"), io.unobserve(en.target))),
      { rootMargin: "0px 0px -8% 0px", threshold: 0.08 },
    );
    els.forEach((e) => io.observe(e));
    return () => io.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}

/** Counts up to a number once on mount. */
export function CountUp({ value, duration = 900 }: { value: number; duration?: number }) {
  const [n, setN] = useState(0);
  useEffect(() => {
    let raf = 0;
    const t0 = performance.now();
    const tick = (t: number) => {
      const p = Math.min(1, (t - t0) / duration);
      setN(Math.round(value * (1 - Math.pow(1 - p, 3))));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, duration]);
  return <>{n}</>;
}

export function Scribble({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn("font-hand text-[22px] leading-none text-direct", className)}>{children}</span>;
}
