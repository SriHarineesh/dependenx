/**
 * End-to-end smoke test: renders the real app against a running backend.
 * Start the backend first (uvicorn app.main:app --port 8000), then:
 *   VITE_API_URL=http://127.0.0.1:8000 npm test
 * Skipped automatically when the backend isn't reachable.
 */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import App from "@/App";

const API = import.meta.env.VITE_API_URL as string | undefined;
let up = false;
beforeAll(async () => {
  if (!API) return;
  try {
    up = (await fetch(`${API}/api/health`)).ok;
  } catch {
    up = false;
  }
});
afterEach(cleanup);

const errors: unknown[] = [];
vi.spyOn(console, "error").mockImplementation((...a) => {
  const msg = String(a[0]);
  // jsdom can't measure layout; these warnings come from Recharts/React Flow sizing, not our code.
  if (/width\(0\)|height\(0\)|React Flow parent container needs a width/i.test(msg)) return;
  errors.push(a);
});

function at(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

describe.runIf(!!API)("DependenX UI against the live API", () => {
  it("landing page renders the hero and the example graph", async (ctx) => {
    if (!up) ctx.skip();
    at("/");
    expect(await screen.findByText("breaks")).toBeTruthy();
    await screen.findAllByText("Order Service", undefined, { timeout: 8000 });
  });

  it("dashboard shows counts from the database", async (ctx) => {
    if (!up) ctx.skip();
    at("/dashboard");
    expect(await screen.findByText("Services mapped", undefined, { timeout: 8000 })).toBeTruthy();
    expect(await screen.findByText("Recent analyses")).toBeTruthy();
  });

  it("projects page lists the ShopLite sample", async (ctx) => {
    if (!up) ctx.skip();
    at("/projects");
    expect(await screen.findByText("ShopLite e-commerce (sample)", undefined, { timeout: 8000 })).toBeTruthy();
  });

  it("runs the user_id rename scenario from the UI and shows HIGH risk with Order direct and Payment indirect", async (ctx) => {
    if (!up) ctx.skip();
    at("/analyze");
    const card = await screen.findByText("Rename user_id to id in User Service", undefined, { timeout: 8000 });
    fireEvent.click(card.closest("button")!);
    await screen.findByText(/Directly affected:/, undefined, { timeout: 15000 });
    expect(screen.getAllByText("HIGH").length).toBeGreaterThan(0);
    expect(screen.getByText(/Directly affected:/).parentElement!.textContent).toContain("Order Service");
    expect(screen.getByText(/Indirectly affected:/).parentElement!.textContent).toContain("Payment Service");
    fireEvent.mouseDown(screen.getByRole("tab", { name: /Risk/ }));
    fireEvent.click(screen.getByRole("tab", { name: /Risk/ }));
    expect(await screen.findByText("Where the points come from")).toBeTruthy();
  });

  it("runs the non-breaking scenario and shows LOW risk", async (ctx) => {
    if (!up) ctx.skip();
    at("/analyze");
    const card = await screen.findByText("Add optional phone field to User", undefined, { timeout: 8000 });
    fireEvent.click(card.closest("button")!);
    await screen.findByText("In plain words", undefined, { timeout: 15000 });
    expect(screen.getAllByText("LOW").length).toBeGreaterThan(0);
  });

  it("explorer draws the architecture graph", async (ctx) => {
    if (!up) ctx.skip();
    at("/explorer");
    await screen.findAllByText("Inventory Service", undefined, { timeout: 8000 });
  });

  it("logged no React errors", () => {
    expect(errors).toEqual([]);
  });
});
