import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Logo, Scribble } from "@/components/common";

function Shell({ eyebrow, title, children }: { eyebrow: string; title: string; children: ReactNode }) {
  return (
    <div className="min-h-screen">
      <header className="mx-auto flex h-20 max-w-[900px] items-center justify-between px-5">
        <Link to="/" aria-label="DependenX home">
          <Logo />
        </Link>
        <Link to="/" className="marker px-1 text-[14px] text-muted hover:text-fg">
          ← back to DependenX
        </Link>
      </header>
      <main className="mx-auto max-w-[900px] px-5 pb-24 pt-6">
        <div className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">{eyebrow}</div>
        <h1 className="mt-3 font-display text-[clamp(44px,6vw,76px)] leading-[0.95]">{title}</h1>
        <p className="mt-3 font-mono text-xs text-subtle">Last updated 19 December 2026</p>
        <div className="mt-10 space-y-6 rounded-[22px] border-[1.5px] border-ink bg-panel p-8 text-[15.5px] leading-relaxed shadow-[6px_6px_0_var(--color-ink)] [&_h2]:font-display [&_h2]:text-3xl [&_h2]:leading-tight [&_li]:ml-5 [&_li]:list-disc">
          {children}
        </div>
        <div className="mt-8">
          <Scribble>plain words, no small print ✎</Scribble>
        </div>
      </main>
    </div>
  );
}

export function Privacy() {
  return (
    <Shell eyebrow="dependenx · privacy" title="Privacy policy">
      <p>DependenX is a change impact analyzer for microservice repositories, built as a prototype for VAYUTHON 2026. This page explains what it keeps about you.</p>
      <h2>If you sign in with Google</h2>
      <ul>
        <li>We receive your name, email address and profile picture from Google. We never see your Google password.</li>
        <li>We store them so the app can show who is signed in, and set a signed session cookie that lasts 7 days.</li>
        <li>We don't request any other Google data, and we don't sell or share your details with anyone.</li>
      </ul>
      <h2>What you upload</h2>
      <ul>
        <li>Repositories, diffs and analysis reports you create are stored on the server so you can view them and compare them in History.</li>
        <li>Uploaded code is read as text only. It is never run.</li>
        <li>If the server is set up with an AI key, a short summary of the analysis evidence (service names, changes, file and line references) may be sent to Google Gemini to reword the explanation. Whole files are not sent.</li>
      </ul>
      <h2>Your choices</h2>
      <ul>
        <li>You can use DependenX without signing in, unless the site owner has made sign-in required.</li>
        <li>You can sign out at any time from the top bar, which removes the session cookie.</li>
        <li>To have your account or projects deleted, contact the DependenX team at the support email shown on the Google sign-in screen.</li>
      </ul>
    </Shell>
  );
}

export function Terms() {
  return (
    <Shell eyebrow="dependenx · terms" title="Terms of service">
      <p>By using DependenX you agree to these terms.</p>
      <h2>A prototype</h2>
      <ul>
        <li>DependenX is a hackathon prototype, provided as it is, with no warranty and no uptime promise.</li>
        <li>Results are evidence from static analysis, not guarantees. "No detected impact" does not mean a change is safe, and the risk score is not a probability.</li>
      </ul>
      <h2>Your content</h2>
      <ul>
        <li>Only upload code and diffs that you have the right to share.</li>
        <li>Don't upload secrets such as passwords or keys. DependenX doesn't need them.</li>
        <li>Don't use DependenX to attack, overload or abuse the service or other people.</li>
      </ul>
      <h2>Changes</h2>
      <p>These terms may change as the project develops. The date at the top shows the latest version.</p>
    </Shell>
  );
}
