import { ArrowRight, ArrowUpRight, FileSearch, GitBranch, Network, Radar, ScrollText, ShieldCheck, Sigma } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Logo, Scribble, useReveal } from "@/components/common";
import { DemoStrip } from "@/components/Layout";
import { ServiceGraph } from "@/components/ServiceGraph";
import { Button } from "@/components/ui/button";
import { api, IS_DEMO } from "@/lib/api";
import type { GraphData } from "@/lib/types";

/** The engine's real result for the user_id → id rename, used as the hero illustration. */
const DEMO_STATES: Record<string, string> = {
  "user-service": "changed",
  "order-service": "direct",
  "payment-service": "indirect",
};

const STEPS = [
  { icon: GitBranch, t: "Detect the change", d: "Diff two branches, a pasted patch, a GitHub PR or an uploaded repository." },
  { icon: FileSearch, t: "Read the contracts", d: "OpenAPI specs, event schemas, shared models and the code that handles them." },
  { icon: Network, t: "Trace dependencies", d: "HTTP calls, event subscriptions, manifests and compose wiring become one graph." },
  { icon: Radar, t: "Find who is affected", d: "Direct consumers that read the changed field, then services the value flows on to." },
  { icon: Sigma, t: "Score the risk", d: "0 to 100 from severity, reach, confidence and criticality. Every point is explained." },
  { icon: ShieldCheck, t: "Suggest the tests", d: "Contract and integration tests aimed at the exact field and path that changed." },
  { icon: ScrollText, t: "Show the evidence", d: "File and line for every claim. No evidence, no claim." },
];

export default function Landing() {
  const nav = useNavigate();
  const [graph, setGraph] = useState<GraphData | null>(null);
  const [starting, setStarting] = useState(false);
  useReveal([graph]);

  useEffect(() => {
    api
      .sampleGraph()
      .then((g) => {
        const nodes = g.nodes.map((n) => ({ ...n, state: DEMO_STATES[n.id] ?? "unaffected" }));
        const onPath = new Set(["user-service->order-service", "order-service->payment-service"]);
        setGraph({
          ...g,
          nodes,
          edges: g.edges.map((e) => ({ ...e, on_impact_path: onPath.has(e.id) })),
          impact_paths: [],
        });
      })
      .catch(() => setGraph(null));
  }, []);

  async function runDemo() {
    setStarting(true);
    try {
      const p = await api.installSample();
      const a = await api.analyze(p.id, { mode: "branches", base_ref: "main", head_ref: "feature/rename-user-id" });
      nav(`/analyses/${a.id}`);
    } catch {
      nav("/analyze");
    }
  }

  return (
    <div className="min-h-screen overflow-x-clip">
      {IS_DEMO && <DemoStrip />}
      {/* top bar */}
      <header className="mx-auto flex h-20 max-w-[1320px] items-center justify-between px-5">
        <Logo />
        <nav className="flex items-center gap-5 text-[14px]">
          <a href="#how" className="marker hidden px-1 text-muted hover:text-fg sm:inline">How it works</a>
          <a href="#honest" className="marker hidden px-1 text-muted hover:text-fg sm:inline">What it won't claim</a>
          <Link to="/dashboard" className="flex items-center gap-1 rounded-full border-[1.5px] border-ink px-4 py-1.5 font-medium transition-colors hover:bg-ink hover:text-bg">
            Open app <ArrowUpRight className="size-3.5" />
          </Link>
        </nav>
      </header>

      {/* hero */}
      <section className="relative mx-auto grid max-w-[1320px] gap-10 px-5 pb-16 pt-6 lg:grid-cols-[1.05fr_1fr] lg:pt-14">
        <div className="relative">
          <div className="rise mb-6 inline-flex items-center gap-2 rounded-full border-[1.5px] border-ink bg-panel px-3 py-1 font-mono text-[11px] uppercase tracking-[0.16em]" style={{ ["--d" as string]: "0ms" }}>
            <span className="size-2 rounded-full bg-direct pulse-ring" /> change impact analyzer
          </div>
          <h1 className="rise text-[clamp(3rem,7.4vw,6.4rem)] font-semibold leading-[0.9] tracking-[-0.045em]" style={{ ["--d" as string]: "80ms" }}>
            Know what
            <br />
            <span className="relative inline-block font-display font-normal italic tracking-[-0.02em] text-direct">
              breaks
              <svg className="absolute -bottom-3 left-0 w-full" viewBox="0 0 300 24" preserveAspectRatio="none" aria-hidden>
                <path className="squiggle" d="M3 15 C 40 3, 70 23, 110 12 S 180 4, 220 14 S 280 20, 297 8" fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" />
              </svg>
            </span>{" "}
            <span className="text-fg/30">before</span>
            <br />
            you merge.
          </h1>
          <p className="rise mt-8 max-w-xl text-[17px] leading-relaxed text-muted" style={{ ["--d" as string]: "180ms" }}>
            Rename one field in one microservice and something three hops away quietly stops working. DependenX reads your contracts and code, traces who consumes what, and tells you which services{" "}
            <em className="font-display text-[20px] text-fg">may</em> be affected, with the file and line that proves it.
          </p>
          <div className="rise mt-9 flex flex-wrap items-center gap-4" style={{ ["--d" as string]: "260ms" }}>
            <Button size="lg" onClick={runDemo} disabled={starting}>
              {starting ? "Analyzing the demo…" : "Run the live demo"} <ArrowRight />
            </Button>
            <Button size="lg" variant="secondary" asChild>
              <Link to="/projects">Bring your own repo</Link>
            </Button>
          </div>
          <div className="rise mt-6 flex items-center gap-3" style={{ ["--d" as string]: "340ms" }}>
            <Scribble className="-rotate-3">↑ renames user_id → id and traces it</Scribble>
          </div>
        </div>

        <div className="rise relative" style={{ ["--d" as string]: "200ms" }}>
          <span className="tape -top-3 left-10 z-10" />
          <span className="tape -right-3 top-24 z-10 rotate-[84deg]" />
          <div className="sheet relative overflow-hidden p-0">
            <div className="flex items-center justify-between border-b-[1.5px] border-ink bg-panel-2 px-4 py-2 font-mono text-[11px]">
              <span>shoplite / feature/rename-user-id</span>
              <span className="rounded-full bg-direct px-2 py-0.5 font-semibold text-white">HIGH · 74</span>
            </div>
            {graph ? (
              <ServiceGraph data={graph} height={380} compact className="rounded-none border-0" />
            ) : (
              <div className="grid h-[380px] place-items-center p-8 text-center text-sm text-muted grid-bg">
                <div>
                  <div className="font-display text-3xl text-fg">Engine is warming up</div>
                  Start the backend to see the live graph here.
                </div>
              </div>
            )}
            <div className="grid grid-cols-3 border-t-[1.5px] border-ink text-[12px]">
              <div className="border-r border-line p-3">
                <div className="font-mono text-[10px] uppercase tracking-widest text-direct">direct</div>
                Order reads <code className="font-mono">user["user_id"]</code>
              </div>
              <div className="border-r border-line p-3">
                <div className="font-mono text-[10px] uppercase tracking-widest text-indirect">indirect</div>
                Payment gets it via Order
              </div>
              <div className="p-3">
                <div className="font-mono text-[10px] uppercase tracking-widest text-muted">no impact found</div>
                Notification reads only email, name
              </div>
            </div>
          </div>
          <Scribble className="absolute -bottom-9 right-4 rotate-2 text-brand">real output, not a mock-up</Scribble>
        </div>
      </section>

      {/* marquee */}
      <div className="relative -rotate-1 border-y-[1.5px] border-ink bg-ink py-3 text-bg">
        <div className="flex w-max animate-marquee gap-10 whitespace-nowrap font-display text-3xl italic">
          {Array.from({ length: 2 }).flatMap((_, k) =>
            ["detect the change", "trace dependencies", "direct & indirect", "explain the reason", "score the risk", "suggest the tests", "show the evidence"].map((w, i) => (
              <span key={`${k}-${i}`} className="flex items-center gap-10">
                {w}
                <span className="not-italic text-lime">✺</span>
              </span>
            )),
          )}
        </div>
      </div>

      {/* how it works */}
      <section id="how" className="mx-auto max-w-[1320px] px-5 py-24">
        <div className="reveal mb-12 flex flex-wrap items-end justify-between gap-6">
          <h2 className="max-w-2xl text-5xl font-semibold leading-[0.95] tracking-[-0.03em] md:text-6xl">
            Seven steps, <span className="font-display font-normal italic">all of them</span> real.
          </h2>
          <p className="max-w-sm text-muted">No model guesses. Static analysis of Python, OpenAPI, event schemas, manifests and docker-compose, with the evidence attached.</p>
        </div>
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((s, i) => (
            <div key={s.t} className={`reveal sheet sheet-hover group p-5 ${i === 0 ? "lg:row-span-2 bg-lime" : ""}`} style={{ ["--d" as string]: `${i * 70}ms` }}>
              <div className="flex items-start justify-between">
                <span className="font-mono text-[11px] text-muted">0{i + 1}</span>
                <s.icon className="size-6 transition-transform duration-500 group-hover:rotate-[-14deg] group-hover:scale-110" />
              </div>
              <div className={`mt-8 font-display leading-none ${i === 0 ? "text-5xl" : "text-[30px]"}`}>{s.t}</div>
              <p className="mt-3 text-[14px] leading-relaxed text-muted">{s.d}</p>
            </div>
          ))}
          <Link to="/analyze" className="reveal sheet sheet-hover group flex flex-col justify-between bg-ink p-5 text-bg" style={{ ["--d" as string]: "500ms" }}>
            <span className="font-mono text-[11px] text-bg/60">your turn</span>
            <span className="flex items-end justify-between font-display text-[34px] leading-none">
              Try a change
              <ArrowUpRight className="size-8 transition-transform duration-300 group-hover:-translate-y-1 group-hover:translate-x-1" />
            </span>
          </Link>
        </div>
      </section>

      {/* honesty */}
      <section id="honest" className="border-t-[1.5px] border-ink bg-panel/60">
        <div className="mx-auto grid max-w-[1320px] gap-12 px-5 py-24 lg:grid-cols-2">
          <div className="reveal">
            <Scribble>the fine print, up front</Scribble>
            <h2 className="mt-3 text-5xl font-semibold leading-[0.95] tracking-[-0.03em]">
              It says <span className="font-display font-normal italic text-indirect">"may be affected"</span> on purpose.
            </h2>
            <p className="mt-5 max-w-lg text-muted">
              Static analysis can't see runtime config, reflection or languages it doesn't parse. So DependenX labels every finding with how sure it is, and when it finds no path it says
              "no impact detected", never "safe".
            </p>
          </div>
          <div className="reveal space-y-3" style={{ ["--d" as string]: "120ms" }}>
            {[
              ["confirmed", "Code reads the changed field. File and line shown.", "bg-ok"],
              ["inferred", "The value flows on through another service's API or event.", "bg-indirect"],
              ["declared", "A manifest or compose file says they talk; no code call seen.", "bg-potential"],
              ["no impact detected", "Reachable, but nothing reads the changed element. Not a guarantee.", "bg-subtle"],
            ].map(([k, v, c], i) => (
              <div key={k} className="sheet sheet-hover flex items-center gap-4 p-4" style={{ transform: `rotate(${[-0.6, 0.4, -0.3, 0.5][i]}deg)` }}>
                <span className={`size-3 shrink-0 rounded-full border border-ink ${c}`} />
                <span className="w-40 shrink-0 font-mono text-[12px] font-semibold uppercase tracking-wider">{k}</span>
                <span className="text-[14px] text-muted">{v}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      <footer className="mx-auto flex max-w-[1320px] flex-wrap items-center justify-between gap-4 px-5 py-10">
        <Logo />
        <span className="font-hand text-xl text-muted">built for VAYUTHON · 19–20 Dec 2026</span>
        <Link to="/dashboard" className="marker px-1 font-medium">Open the app →</Link>
      </footer>
    </div>
  );
}
