import { ArrowUpRight, Menu, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { api, IS_DEMO } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Logo } from "./common";

const NAV = [
  { to: "/dashboard", label: "Dashboard", n: "01" },
  { to: "/analyze", label: "Repository", n: "02" },
  { to: "/projects", label: "Projects", n: "03" },
  { to: "/history", label: "History", n: "04" },
  { to: "/explorer", label: "Explorer", n: "05" },
];

export function Layout() {
  const [online, setOnline] = useState<boolean | null>(null);
  const [open, setOpen] = useState(false);
  const loc = useLocation();

  useEffect(() => {
    let alive = true;
    const ping = () => api.health().then(() => alive && setOnline(true)).catch(() => alive && setOnline(false));
    ping();
    const t = setInterval(ping, 15000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);
  useEffect(() => {
    setOpen(false);
    window.scrollTo({ top: 0 });
  }, [loc.pathname]);

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-40 border-b-[1.5px] border-ink bg-bg/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-[1320px] items-center gap-6 px-5">
          <Link to="/" aria-label="DependenX home">
            <Logo />
          </Link>
          <nav className="hidden items-center gap-1 md:flex">
            {NAV.map((item) => (
              <NavLink key={item.to} to={item.to} className="group px-2 py-1">
                {({ isActive }) => (
                  <span className="marker flex items-baseline gap-1.5 px-1 text-[14px]" data-active={isActive}>
                    <span className="font-mono text-[10px] text-subtle transition-colors group-hover:text-direct">{item.n}</span>
                    <span className={cn(isActive ? "font-semibold text-fg" : "text-muted group-hover:text-fg")}>{item.label}</span>
                  </span>
                )}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <span
              className="hidden items-center gap-2 rounded-full border border-line-strong bg-panel px-3 py-1 font-mono text-[11px] text-muted sm:flex"
              title={online === false ? "The backend API is not reachable on port 8000" : "Backend API is reachable"}>
              <span className={cn("size-2 rounded-full", online == null ? "bg-subtle" : online ? "bg-ok" : "bg-direct pulse-ring")} />
              {IS_DEMO ? "recorded demo" : online == null ? "checking" : online ? "engine online" : "engine offline"}
            </span>
            <Link
              to="/analyze"
              className="hidden items-center gap-1 rounded-full border-[1.5px] border-ink bg-lime px-3.5 py-1.5 text-[13px] font-semibold shadow-[2px_2px_0_var(--color-ink)] transition-all hover:-translate-x-0.5 hover:-translate-y-0.5 hover:shadow-[4px_4px_0_var(--color-ink)] sm:flex">
              New analysis <ArrowUpRight className="size-3.5" />
            </Link>
            <button className="md:hidden" onClick={() => setOpen((o) => !o)} aria-label="Menu">
              {open ? <X className="size-5" /> : <Menu className="size-5" />}
            </button>
          </div>
        </div>
        {open && (
          <nav className="rise border-t border-line px-5 pb-4 md:hidden">
            {NAV.map((item) => (
              <NavLink key={item.to} to={item.to} className="flex items-baseline gap-3 border-b border-line py-3">
                <span className="font-mono text-[11px] text-subtle">{item.n}</span>
                <span className="font-display text-2xl">{item.label}</span>
              </NavLink>
            ))}
          </nav>
        )}
      </header>
      {IS_DEMO && <DemoStrip />}
      {online === false && (
        <div className="border-b-[1.5px] border-ink bg-direct px-5 py-2 text-center text-sm text-white">
          The DependenX engine is not reachable. Start the backend with <code className="font-mono">uvicorn app.main:app --port 8000</code> in the backend folder.
        </div>
      )}
      <main key={loc.pathname} className="mx-auto max-w-[1320px] px-5 py-10">
        <Outlet />
      </main>
      <footer className="mx-auto flex max-w-[1320px] flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-6 text-xs text-muted">
        <span className="font-mono">DependenX · change impact analysis for microservices · v2.0</span>
        <span className="font-hand text-lg text-fg/70">results are evidence, not guarantees ✎</span>
      </footer>
    </div>
  );
}

export function DemoStrip() {
  return (
    <div className="border-b-[1.5px] border-ink bg-lime px-5 py-2 text-center text-[13px]">
      Live demo: every result here was produced by the real DependenX engine on the ShopLite sample and is replayed in your browser. Run it on your laptop to analyze your own repos.
    </div>
  );
}
