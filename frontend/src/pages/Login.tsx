import { ArrowRight, Lock, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { DemoStrip } from "@/components/Layout";
import { ErrorNote, Logo, Scribble, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";
import { IS_DEMO } from "@/lib/api";
import { loadGoogleScript, useAuth } from "@/lib/auth";

/** Only same-site paths are allowed after sign-in, so a crafted ?next= can't send people elsewhere. */
function safeNext(v: string | null) {
  return v && v.startsWith("/") && !v.startsWith("//") ? v : "/dashboard";
}

export default function Login() {
  const { config, user, ready, signIn, signOut } = useAuth();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const nav = useNavigate();
  const btn = useRef<HTMLDivElement>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);

  const enabled = !!config?.google_enabled;

  useEffect(() => {
    if (!enabled || user || !config) return;
    let alive = true;
    loadGoogleScript()
      .then(() => {
        if (!alive || !btn.current || !window.google) return;
        window.google.accounts.id.initialize({
          client_id: config.google_client_id,
          ux_mode: "popup",
          callback: async ({ credential }) => {
            setBusy(true);
            setErr(null);
            try {
              await signIn(credential);
              nav(next, { replace: true });
            } catch (e) {
              setErr(e instanceof Error ? e.message : "Sign-in failed. Try again.");
            } finally {
              setBusy(false);
            }
          },
        });
        btn.current.innerHTML = "";
        window.google.accounts.id.renderButton(btn.current, { theme: "outline", size: "large", shape: "pill", text: "continue_with", width: 300 });
        setLoaded(true);
      })
      .catch((e: Error) => alive && setErr(e.message));
    return () => {
      alive = false;
    };
  }, [enabled, user, config, signIn, nav, next]);

  if (ready && user && params.get("stay") !== "1") return <Navigate to={next} replace />;

  return (
    <div className="min-h-screen overflow-x-clip">
      {IS_DEMO && <DemoStrip />}
      <header className="mx-auto flex h-20 max-w-[1320px] items-center justify-between px-5">
        <Link to="/" aria-label="DependenX home">
          <Logo />
        </Link>
        <Link to="/" className="marker px-1 text-[14px] text-muted hover:text-fg">
          ← back to the overview
        </Link>
      </header>

      <main className="mx-auto grid max-w-[1320px] items-center gap-12 px-5 pb-20 pt-6 lg:grid-cols-[1.1fr_1fr] lg:pt-16">
        <section className="rise">
          <span className="inline-flex items-center gap-2 rounded-full border-[1.5px] border-ink bg-panel px-3 py-1 font-mono text-[11px] uppercase tracking-[0.12em]">
            <span className="size-2 rounded-full bg-direct" /> sign in
          </span>
          <h1 className="mt-6 font-display text-[clamp(48px,6.4vw,92px)] leading-[0.92] tracking-[-0.02em]">
            Your changes,
            <br />
            <em className="text-brand">your</em> history.
          </h1>
          <p className="mt-6 max-w-[520px] text-[17px] leading-relaxed text-muted">
            Sign in with Google to keep your analyses, reports and comparisons together. DependenX only reads your name, email address and profile
            picture from Google.
          </p>
          <ul className="mt-8 space-y-3 text-[15px]">
            <li className="flex items-start gap-3">
              <ShieldCheck className="mt-0.5 size-5 shrink-0 text-ok" /> Google checks your password. DependenX never sees it.
            </li>
            <li className="flex items-start gap-3">
              <Lock className="mt-0.5 size-5 shrink-0 text-brand" /> Your session is a signed, HttpOnly cookie that page scripts can't read.
            </li>
          </ul>
          <div className="mt-8">
            <Scribble>no password to remember ✎</Scribble>
          </div>
        </section>

        <section className="relative">
          <div className="absolute -top-3 left-10 h-6 w-24 -rotate-3 bg-lime/80" aria-hidden />
          <div className="rounded-[22px] border-[1.5px] border-ink bg-panel p-8 shadow-[6px_6px_0_var(--color-ink)] sm:p-10">
            <div className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">dependenx · account</div>
            {!ready ? (
              <div className="grid h-48 place-items-center">
                <Spinner className="size-6" />
              </div>
            ) : user ? (
              <div className="mt-6">
                <div className="flex items-center gap-4">
                  {user.picture ? (
                    <img src={user.picture} alt="" referrerPolicy="no-referrer" className="size-14 rounded-full border-[1.5px] border-ink" />
                  ) : (
                    <div className="grid size-14 place-items-center rounded-full border-[1.5px] border-ink bg-lime font-display text-2xl">{user.name.slice(0, 1)}</div>
                  )}
                  <div>
                    <div className="font-display text-3xl leading-tight">{user.name}</div>
                    <div className="font-mono text-xs text-muted">{user.email}</div>
                  </div>
                </div>
                <div className="mt-8 flex flex-wrap gap-3">
                  <Button asChild>
                    <Link to={next}>
                      Open the dashboard <ArrowRight />
                    </Link>
                  </Button>
                  <Button variant="outline" onClick={() => signOut()}>
                    Sign out
                  </Button>
                </div>
              </div>
            ) : (
              <div className="mt-6">
                <h2 className="font-display text-4xl leading-tight">Continue to DependenX</h2>
                {enabled ? (
                  <>
                    <p className="mt-2 text-sm text-muted">One click with your Google account.</p>
                    <div className="mt-8 flex min-h-[48px] items-center gap-3">
                      <div ref={btn} data-testid="google-button" />
                      {(!loaded || busy) && <Spinner className="size-5" />}
                    </div>
                  </>
                ) : (
                  <p className="mt-3 text-sm leading-relaxed text-muted">
                    {IS_DEMO
                      ? "Google sign-in works on the live site. This recorded demo runs without an account."
                      : "Google sign-in isn't set up on this server yet. Set GOOGLE_CLIENT_ID to turn it on."}
                  </p>
                )}
                {err && (
                  <div className="mt-5">
                    <ErrorNote>{err}</ErrorNote>
                  </div>
                )}
                {!config?.require_login && (
                  <div className="mt-8 border-t border-dashed border-line-strong pt-5">
                    <Link to={next} className="marker px-1 text-sm font-medium">
                      Continue without an account →
                    </Link>
                  </div>
                )}
                <p className="mt-6 text-xs leading-relaxed text-subtle">
                  By continuing you sign in with Google and accept the <Link to="/terms" className="underline">terms</Link> and <Link to="/privacy" className="underline">privacy policy</Link>. You can sign out at any time from the top bar.
                </p>
              </div>
            )}
          </div>
        </section>
      </main>
    </div>
  );
}
