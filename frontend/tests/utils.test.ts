import { describe, expect, it } from "vitest";
import { cn, FINDING_META, LEVEL_BANDS, LEVEL_HEX, RISK_HEX, STATE_HEX, STATE_META, timeAgo } from "@/lib/utils";

describe("utils", () => {
  it("merges class names, later Tailwind classes win", () => {
    expect(cn("px-2", false && "hidden", "px-4")).toBe("px-4");
  });
  it("formats recent times", () => {
    expect(timeAgo(new Date().toISOString())).toBe("just now");
    expect(timeAgo(new Date(Date.now() - 5 * 60_000).toISOString())).toBe("5 min ago");
    expect(timeAgo(null)).toBe("");
  });
  it("has a color and label for every impact state and risk level", () => {
    for (const s of ["changed", "direct", "indirect", "potential", "unaffected"]) {
      expect(STATE_HEX[s]).toMatch(/^#/);
      expect(STATE_META[s].label.length).toBeGreaterThan(0);
    }
    for (const l of ["LOW", "MEDIUM", "HIGH"]) expect(LEVEL_HEX[l]).toMatch(/^#/);
  });
  it("uses the blueprint's risk bands and graph colours", () => {
    expect(LEVEL_BANDS.map((b) => `${b.level} ${b.from}-${b.to}`)).toEqual(["LOW 0-29", "MEDIUM 30-59", "HIGH 60-100"]);
    expect(RISK_HEX.high).toBe(STATE_HEX.direct); // red
    expect(RISK_HEX.medium).toBe(STATE_HEX.indirect); // orange
    expect(RISK_HEX.low).toBe(LEVEL_HEX.LOW); // green
    for (const f of ["changed", "confirmed", "possible", "compatible", "none"]) expect(FINDING_META[f].label.length).toBeGreaterThan(0);
  });
});
