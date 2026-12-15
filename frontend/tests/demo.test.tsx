/** The static live-demo build: same UI, replaying recorded engine results with no backend. */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import App from "@/App";
import { demoApi } from "@/demo/demoApi";
import { api, installApi } from "@/lib/api";

const at = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );

describe("live demo build (recorded results)", () => {
  let before: typeof api;
  beforeAll(() => {
    before = { ...api } as typeof api;
    installApi(demoApi);
  });
  afterAll(() => installApi(before));

  it("replays the rename scenario with step-by-step progress", async () => {
    at("/analyze");
    const card = await screen.findByText("Rename user_id to id in User Service");
    fireEvent.click(card.closest("button")!);
    expect(await screen.findByText("Tracing the change…", undefined, { timeout: 4000 })).toBeTruthy();
    await screen.findByText(/Directly affected:/, undefined, { timeout: 8000 });
    expect(screen.getAllByText("HIGH").length).toBeGreaterThan(0);
    expect(screen.getByText(/Directly affected:/).parentElement!.textContent).toContain("Order Service");
    cleanup();
  });

  it("replays a loaded sample diff and refuses an arbitrary one with a clear message", async () => {
    const ok = await demoApi.analyze(1, { mode: "diff", diff: (await demoApi.sampleDiff("feature/add-phone-field")).diff });
    expect(ok.id).toMatch(/^AN-DEMO/);
    await expect(demoApi.analyze(1, { mode: "diff", diff: "diff --git a/x b/x" })).rejects.toThrow(/live demo/);
  });

  it("dashboard shows the recorded analyses", async () => {
    at("/dashboard");
    expect(await screen.findByText("Recent analyses")).toBeTruthy();
    cleanup();
  });
});
