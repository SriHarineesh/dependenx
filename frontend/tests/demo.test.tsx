/** The static live-demo build: same UI, replaying recorded engine results with no backend. */
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "../src/lib/auth";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import App from "@/App";
import { demoApi } from "@/demo/demoApi";
import { api, installApi } from "@/lib/api";

const at = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );

const S1 = "Scenario 1: rename Product.price_usd to price in demo.proto";

describe("live demo build (recorded results)", () => {
  let before: typeof api;
  beforeAll(() => {
    before = { ...api } as typeof api;
    installApi(demoApi);
  });
  afterAll(() => installApi(before));

  it("replays the price_usd rename with progress, the impact table and AI advice", async () => {
    at("/analyze");
    fireEvent.click(await screen.findByText("Prepared scenarios"));
    const card = await screen.findByText(S1);
    fireEvent.click(card.closest("button")!);
    expect(await screen.findByText("Tracing the change…", undefined, { timeout: 4000 })).toBeTruthy();
    await screen.findByText("In plain words", undefined, { timeout: 8000 });
    expect(screen.getAllByText("HIGH").length).toBeGreaterThan(0);

    const impactTab = screen.getByRole("tab", { name: /Impact results/ });
    fireEvent.mouseDown(impactTab);
    fireEvent.click(impactTab);
    const table = await screen.findByRole("table");
    const row = (name: string) => within(table).getByText(name).closest("tr")!;
    expect(row("Frontend").textContent).toContain("Confirmed");
    expect(row("Checkout Service").textContent).toContain("Confirmed");
    expect(row("Recommendation Service").textContent).toContain("Compatible");
    expect(row("Cart Service").textContent).toContain("No detected impact");

    const aiTab = screen.getByRole("tab", { name: /AI recommendations/ });
    fireEvent.mouseDown(aiTab);
    fireEvent.click(aiTab);
    expect(await screen.findByText("Recommended contract tests")).toBeTruthy();
    expect(screen.getByText("Suggested code changes")).toBeTruthy();
    cleanup();
  });

  it("replays a prepared diff upload and refuses an arbitrary one with a clear message", async () => {
    const d = (await demoApi.sampleDiff("feature/remove-empty-cart")).diff;
    const out = await demoApi.uploadChange(new File([d], "cart.diff"), { project_id: 1, source_service: "cartservice" });
    expect(out.kind).toBe("analysis");
    if (out.kind === "analysis") {
      expect(out.analysis_id).toMatch(/^AN-DEMO/);
      expect((await demoApi.analysis(out.analysis_id)).source_service).toBe("cartservice");
    }
    await expect(demoApi.analyze(1, { mode: "diff", diff: "diff --git a/x b/x" })).rejects.toThrow(/live demo/);
    await expect(demoApi.uploadChange(new File(["PK"], "repo.zip"), {})).rejects.toThrow(/laptop/);
  });

  it("history lists analyses and compares two", async () => {
    const rows = (await demoApi.history()).analyses;
    expect(rows.length).toBeGreaterThanOrEqual(4);
    const high = rows.find((r) => r.title === S1)!;
    const fixed = rows.find((r) => r.title.startsWith("Bonus"))!;
    const cmp = await demoApi.compare(high.analysis_id, fixed.analysis_id);
    expect(cmp.risk_delta).toBeLessThan(0);
    expect(cmp.services.find((s) => s.name === "Frontend")).toMatchObject({ a: "confirmed", b: "changed" });
    at("/history");
    expect(await screen.findByText(/on record/)).toBeTruthy();
    cleanup();
  });

  it("dashboard shows the blueprint's counters", async () => {
    at("/dashboard");
    expect(await screen.findByText("Total services")).toBeTruthy();
    expect(screen.getByText("Changes detected")).toBeTruthy();
    expect(screen.getByText("Affected services")).toBeTruthy();
    expect(screen.getByText("Dependency overview")).toBeTruthy();
    expect(await screen.findByText("Recent analyses")).toBeTruthy();
    cleanup();
  });
  it("shows the sign-in page with a guest option when Google is off", async () => {
    at("/login");
    expect(await screen.findByText("Continue to DependenX")).toBeTruthy();
    expect(screen.getByText(/Google sign-in works on the live site|isn.t set up on this server yet/)).toBeTruthy();
    expect(screen.getByText(/Continue without an account/)).toBeTruthy();
    cleanup();
  });
});
