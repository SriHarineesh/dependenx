import { ArrowRight, ArrowUpRight, Bot, Database, FileSearch, GitBranch, History, Network, Radar, ScrollText, ShieldCheck, Sigma, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import { Link, useNavigate } from "react-router-dom";
import { Logo, Scribble, useReveal } from "@/components/common";
import { DemoStrip } from "@/components/Layout";
import { ServiceGraph } from "@/components/ServiceGraph";
import { Button } from "@/components/ui/button";
import { api, IS_DEMO } from "@/lib/api";
import type { GraphData } from "@/lib/types";

/** The engine's real result for renaming Product.price_usd in Google's Online Boutique, used as the hero illustration. */
const DEMO_STATES: Record<string, { state: string; risk: "high" | "medium" | "low" }> = {
  productcatalogservice: { state: "changed", risk: "high" },
  frontend: { state: "direct", risk: "high" },
  checkoutservice: { state: "direct", risk: "high" },
};

const STEPS = [
  { icon: GitBranch, t: "Detect the change", d: "Upload a ZIP or a git diff, compare two branches or point at a GitHub pull request." },
  { icon: FileSearch, t: "Read the contracts", d: "gRPC .proto files, OpenAPI specs, event schemas, SQL migrations and the code that uses them." },
  { icon: Network, t: "Build the graph", d: "gRPC clients, HTTP calls, events, shared tables and Kubernetes wiring become one directed graph." },
  { icon: Radar, t: "Predict the impact", d: "Confirmed when code reads what changed, possible when a service only depends on it." },
  { icon: Sigma, t: "Score the risk", d: "Five weighted factors add up to 0–100: LOW, MEDIUM or HIGH. Every point is explained." },
  { icon: Bot, t: "Explain and recommend", d: "A plain-language explanation plus unit, integration and contract tests and suggested fixes." },
  { icon: ScrollText, t: "Keep the record", d: "History, PDF and JSON reports, and side-by-side comparison of two analyses." },
];

const FEATURES = [
  { icon: Upload, t: "Change detection", d: "Changed files, added and removed lines, endpoints, function signatures, config values." },
  { icon: Network, t: "Dependency graph", d: "Services as nodes, provider → consumer edges, coloured red, orange or green by risk." },
  { icon: Radar, t: "Impact prediction", d: "Direct, indirect or no detected impact, with confirmed and possible kept apart." },
  { icon: Database, t: "Schema changes", d: "Renamed, removed or retyped columns, matched against every service's SQL." },
  { icon: Sigma, t: "Risk scoring", d: "Breaking API, dependents, schema, criticality and missing tests, out of 100." },
  { icon: Bot, t: "AI explanation", d: "Turns the evidence into plain words. Optional Gemini, with a rule-based fallback." },
  { icon: ShieldCheck, t: "Test advice", d: "Unit, integration and contract tests aimed at the exact field and path." },
  { icon: History, t: "History and reports", d: "Every analysis stored with a downloadable report and a compare view." },
];

const STACK = [
  ["Frontend", "React, TypeScript, Vite, Tailwind CSS, React Flow, Recharts"],
  ["Backend", "Python, FastAPI, SQLAlchemy"],
  ["Analysis", "Python ast, PyYAML, protobuf, OpenAPI and SQL parsing, NetworkX"],
  ["AI", "Gemini API (optional), grounded in the engine's evidence"],
  ["Database", "PostgreSQL in production, SQLite on a laptop"],
  ["Delivery", "Docker Compose, GitHub API, PDF and JSON reports"],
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
        const nodes = g.nodes.map((n) => ({ ...n, state: DEMO_STATES[n.id]?.state ?? "unaffected", risk: DEMO_STATES[n.id]?.risk ?? ("low" as const) }));
        const onPath = new Set(["productcatalogservice->frontend", "productcatalogservice->checkoutservice"]);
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
      const a = await api.analyze(p.id, { mode: "branches", base_ref: "main", head_ref: "feature/rename-product-price" });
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
          <a href="#problem" className="marker hidden px-1 text-muted hover:text-fg sm:inline">Problem</a>
          <a href="#features" className="marker hidden px-1 text-muted hover:text-fg lg:inline">Features</a>
          <a href="#how" className="marker hidden px-1 text-muted hover:text-fg sm:inline">How it works</a>
          <a href="#stack" className="marker hidden px-1 text-muted hover:text-fg lg:inline">Tech stack</a>
          <SignInLink />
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
            DependenX is an AI-assisted change impact analyzer for microservices. It reads a code change, maps how your services depend on each other, and tells you which ones{" "}
            <em className="font-display text-[20px] text-fg">may</em> be affected, how risky the change is, and which tests to run, with the file and line that proves it.
          </p>
          <div className="rise mt-9 flex flex-wrap items-center gap-4" style={{ ["--d" as string]: "260ms" }}>
            <Button size="lg" asChild>
              <Link to="/dashboard">
                Get started <ArrowRight />
              </Link>
            </Button>
            <Button size="lg" variant="secondary" onClick={runDemo} disabled={starting}>
              {starting ? "Analyzing the demo…" : "Run the live demo"}
            </Button>
          </div>
          <div className="rise mt-6 flex items-center gap-3" style={{ ["--d" as string]: "340ms" }}>
            <Scribble className="-rotate-3">↑ renames price_usd → price in real Google code</Scribble>
          </div>
        </div>

        <div className="rise relative" style={{ ["--d" as string]: "200ms" }}>
          <span className="tape -top-3 left-10 z-10" />
          <span className="tape -right-3 top-24 z-10 rotate-[84deg]" />
          <div className="sheet relative overflow-hidden p-0">
            <div className="flex items-center justify-between border-b-[1.5px] border-ink bg-panel-2 px-4 py-2 font-mono text-[11px]">
              <span>online-boutique / feature/rename-product-price</span>
              <span className="rounded-full bg-direct px-2 py-0.5 font-semibold text-white">HIGH · 80</span>
            </div>
            {graph ? (
              <ServiceGraph data={graph} height={380} compact colorBy="risk" className="rounded-none border-0" />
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
                <div className="font-mono text-[10px] uppercase tracking-widest text-direct">confirmed</div>
                Frontend and Checkout call <code className="font-mono">GetPriceUsd()</code>
              </div>
              <div className="border-r border-line p-3">
                <div className="font-mono text-[10px] uppercase tracking-widest text-indirect">checked</div>
                Recommendation lists products, never reads the price
              </div>
              <div className="p-3">
                <div className="font-mono text-[10px] uppercase tracking-widest text-ok">no impact found</div>
                Cart, Ads, Email: no path from the catalog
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
            ["detect the change", "build the graph", "confirmed vs possible", "schema changes too", "score the risk", "explain it plainly", "suggest the tests", "keep the history"].map((w, i) => (
              <span key={`${k}-${i}`} className="flex items-center gap-10">
                {w}
                <span className="not-italic text-lime">✺</span>
              </span>
            )),
          )}
        </div>
      </div>

      {/* problem */}
      <section id="problem" className="mx-auto grid max-w-[1320px] gap-12 px-5 pt-24 lg:grid-cols-[1fr_1.1fr]">
        <div className="reveal">
          <Scribble>the problem</Scribble>
          <h2 className="mt-3 text-5xl font-semibold leading-[0.95] tracking-[-0.03em] md:text-6xl">
            One small change, <span className="font-display font-normal italic text-direct">three broken services.</span>
          </h2>
          <p className="mt-5 max-w-lg text-[16px] leading-relaxed text-muted">
            Microservices talk through APIs, events and shared databases. Rename a response field or a column and the services that read it fail at runtime, often after the merge, often in
            production. Developers find out who depends on what by asking around, reading old code, or waiting for an incident.
          </p>
        </div>
        <div className="reveal grid gap-4 sm:grid-cols-2" style={{ ["--d" as string]: "120ms" }}>
          {[
            ["Hidden consumers", "Nobody keeps a current list of who reads a field, so reviews miss them."],
            ["Late discovery", "The break shows up in integration or production, where it costs most to fix."],
            ["Unclear risk", "Every pull request looks the same size in a diff, safe or not."],
            ["Guessing at tests", "Teams run everything or nothing, because they can't tell what the change touches."],
          ].map(([t, d], i) => (
            <div key={t} className="sheet sheet-hover p-5" style={{ transform: `rotate(${[-0.6, 0.5, 0.4, -0.5][i]}deg)` }}>
              <div className="font-display text-[28px] leading-none">{t}</div>
              <p className="mt-2 text-[14px] text-muted">{d}</p>
            </div>
          ))}
        </div>
      </section>

      {/* solution */}
      <section className="mx-auto max-w-[1320px] px-5 pt-24">
        <div className="reveal sheet relative grid gap-8 bg-lime p-8 md:grid-cols-[auto_1fr] md:p-10">
          <span className="tape -top-3 left-12" />
          <div className="font-hand text-3xl text-direct">our solution →</div>
          <div>
            <h2 className="text-4xl font-semibold leading-[1] tracking-[-0.03em] md:text-5xl">
              Read the change, map the services, <span className="font-display font-normal italic">show who may break</span> before you merge.
            </h2>
            <p className="mt-4 max-w-3xl text-[16px] leading-relaxed">
              DependenX diffs your contracts and code, builds a dependency graph from real calls, events and queries, and checks whether each dependent actually uses what changed. You get
              a risk score with its reasons, a plain-language explanation, and the tests to run. It never executes your code.
            </p>
          </div>
        </div>
      </section>

      {/* features */}
      <section id="features" className="mx-auto max-w-[1320px] px-5 pt-24">
        <div className="reveal mb-10 flex flex-wrap items-end justify-between gap-6">
          <h2 className="max-w-2xl text-5xl font-semibold leading-[0.95] tracking-[-0.03em] md:text-6xl">
            Main <span className="font-display font-normal italic">features</span>
          </h2>
          <p className="max-w-sm text-muted">Everything below runs on real code: Google’s open-source Online Boutique, 11 microservices in five languages.</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((f, i) => (
            <div key={f.t} className="reveal sheet sheet-hover group p-5" style={{ ["--d" as string]: `${i * 50}ms` }}>
              <f.icon className="size-6 transition-transform duration-500 group-hover:rotate-[-14deg] group-hover:scale-110" />
              <div className="mt-6 font-display text-[28px] leading-none">{f.t}</div>
              <p className="mt-2 text-[13.5px] leading-relaxed text-muted">{f.d}</p>
            </div>
          ))}
        </div>
      </section>

      {/* how it works */}
      <section id="how" className="mx-auto max-w-[1320px] px-5 py-24">
        <div className="reveal mb-12 flex flex-wrap items-end justify-between gap-6">
          <h2 className="max-w-2xl text-5xl font-semibold leading-[0.95] tracking-[-0.03em] md:text-6xl">
            How it <span className="font-display font-normal italic">works</span>, in seven steps.
          </h2>
          <p className="max-w-sm text-muted">The analysis is static and deterministic. The AI layer only explains what the engine found; it never decides who is affected.</p>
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
              ["confirmed", "Code or SQL reads the changed field. File and line shown.", "bg-direct"],
              ["possible", "Depends on the changed API or table, but no direct reference was found.", "bg-indirect"],
              ["compatible", "Depends on the changed service, but not on what changed.", "bg-ok"],
              ["no impact detected", "No dependency path found. Not a guarantee.", "bg-subtle"],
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

      {/* tech stack */}
      <section id="stack" className="mx-auto max-w-[1320px] px-5 py-24">
        <div className="reveal mb-10">
          <h2 className="text-5xl font-semibold leading-[0.95] tracking-[-0.03em] md:text-6xl">
            Technology <span className="font-display font-normal italic">stack</span>
          </h2>
        </div>
        <div className="reveal divide-y-[1.5px] divide-ink overflow-hidden rounded-2xl border-[1.5px] border-ink bg-panel">
          {STACK.map(([k, v]) => (
            <div key={k} className="group grid gap-2 px-5 py-4 transition-colors hover:bg-lime/40 md:grid-cols-[220px_1fr]">
              <span className="font-mono text-[12px] font-semibold uppercase tracking-wider">{k}</span>
              <span className="text-[15px]">{v}</span>
            </div>
          ))}
        </div>
      </section>

      {/* get started */}
      <section className="border-t-[1.5px] border-ink bg-ink text-bg">
        <div className="mx-auto flex max-w-[1320px] flex-wrap items-center justify-between gap-8 px-5 py-20">
          <h2 className="max-w-2xl text-5xl font-semibold leading-[0.95] tracking-[-0.03em] md:text-6xl">
            See what your next change <span className="font-display font-normal italic text-lime">might break.</span>
          </h2>
          <Link
            to="/dashboard"
            className="group flex items-center gap-2 rounded-full border-[1.5px] border-bg bg-lime px-7 py-4 text-[17px] font-semibold text-ink shadow-[4px_4px_0_var(--color-bg)] transition-all hover:-translate-x-0.5 hover:-translate-y-0.5 hover:shadow-[6px_6px_0_var(--color-bg)]">
            Get started <ArrowUpRight className="size-5 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
          </Link>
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

function SignInLink() {
  const { config, user } = useAuth();
  if (!config?.google_enabled) return null;
  return user ? (
    <Link to="/login?stay=1" className="marker hidden px-1 text-muted hover:text-fg sm:inline">{user.name.split(" ")[0]}</Link>
  ) : (
    <Link to="/login" className="marker px-1 font-medium">Sign in</Link>
  );
}
