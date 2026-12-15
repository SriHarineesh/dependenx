import { describe, expect, it } from "vitest";
import { cn, LEVEL_HEX, STATE_HEX, STATE_META, timeAgo } from "@/lib/utils";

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
});
