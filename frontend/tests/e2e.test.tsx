/**
 * End-to-end smoke test: renders the real app against a running backend.
 * Start the backend first (uvicorn app.main:app --port 8000), then:
 *   VITE_API_URL=http://127.0.0.1:8000 npm test
 * Skipped automatically when the backend isn't reachable.
 */
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "../src/lib/auth";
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
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe.runIf(!!API)("DependenX UI against the live API", () => {
  it("landing page renders the hero and the example graph", async (ctx) => {
    if (!up) ctx.skip();
    at("/");
    expect(await screen.findByText("breaks")).toBeTruthy();
    await screen.findAllByText("Notification Service", undefined, { timeout: 8000 });
  });

  it("dashboard shows counts from the database", async (ctx) => {
    if (!up) ctx.skip();
    at("/dashboard");
    expect(await screen.findByText("Total services", undefined, { timeout: 8000 })).toBeTruthy();
    expect(await screen.findByText("Recent analyses")).toBeTruthy();
  });

  it("projects page lists the ShopLite sample", async (ctx) => {
    if (!up) ctx.skip();
    at("/projects");
    expect(await screen.findByText("ShopLite e-commerce (sample)", undefined, { timeout: 8000 })).toBeTruthy();
  });

  it("runs the payment_status rename from the UI: HIGH, Notification confirmed, Order possible", async (ctx) => {
    if (!up) ctx.skip();
    at("/analyze");
    fireEvent.click(await screen.findByText("Prepared scenarios", undefined, { timeout: 8000 }));
    const card = await screen.findByText("Scenario 1: rename payment_status to status in Payment Service", undefined, { timeout: 8000 });
    fireEvent.click(card.closest("button")!);
    await screen.findByText("In plain words", undefined, { timeout: 15000 });
    expect(screen.getAllByText("HIGH").length).toBeGreaterThan(0);
    const tab = screen.getByRole("tab", { name: /Impact results/ });
    fireEvent.mouseDown(tab);
    fireEvent.click(tab);
    const table = await screen.findByRole("table");
    expect(within(table).getByText("Notification Service").closest("tr")!.textContent).toContain("Confirmed");
    expect(within(table).getByText("Order Service").closest("tr")!.textContent).toContain("Possible");
    const risk = screen.getByRole("tab", { name: /^Risk$/ });
    fireEvent.mouseDown(risk);
    fireEvent.click(risk);
    expect(await screen.findByText("Where the points come from")).toBeTruthy();
  });

  it("runs the database scenario and shows HIGH with the schema factor", async (ctx) => {
    if (!up) ctx.skip();
    at("/analyze");
    fireEvent.click(await screen.findByText("Prepared scenarios", undefined, { timeout: 8000 }));
    const card = await screen.findByText("Scenario 3: rename customers.phone_number to phone (database)", undefined, { timeout: 8000 });
    fireEvent.click(card.closest("button")!);
    await screen.findByText("In plain words", undefined, { timeout: 15000 });
    expect(screen.getAllByText("HIGH").length).toBeGreaterThan(0);
  });

  it("history page lists analyses", async (ctx) => {
    if (!up) ctx.skip();
    at("/history");
    await screen.findAllByText(/Scenario 1/, undefined, { timeout: 8000 });
  });

  it("explorer draws the architecture graph", async (ctx) => {
    if (!up) ctx.skip();
    at("/explorer");
    await screen.findAllByText("User Service", undefined, { timeout: 8000 });
  });

  it("logged no React errors", () => {
    expect(errors).toEqual([]);
  });
  it("sign-in page loads the server's Google sign-in setting", async (ctx) => {
    if (!up) ctx.skip();
    at("/login");
    expect(await screen.findByText("Continue to DependenX")).toBeTruthy();
    await screen.findByText(/isn't set up on this server yet|One click with your Google account/);
  });
});
