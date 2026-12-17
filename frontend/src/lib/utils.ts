import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function timeAgo(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z");
  const s = Math.max(0, (Date.now() - d.getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export const STATE_META: Record<string, { label: string; color: string; text: string; ring: string }> = {
  changed: { label: "Changed", color: "bg-changed", text: "text-changed", ring: "ring-changed/50" },
  direct: { label: "Directly affected", color: "bg-direct", text: "text-direct", ring: "ring-direct/50" },
  indirect: { label: "Indirectly affected", color: "bg-indirect", text: "text-indirect", ring: "ring-indirect/50" },
  potential: { label: "Possibly affected", color: "bg-potential", text: "text-potential", ring: "ring-potential/50" },
  unaffected: { label: "No detected impact", color: "bg-subtle", text: "text-muted", ring: "ring-line-strong" },
};

export const STATE_HEX: Record<string, string> = {
  changed: "#2b45f5",
  direct: "#e2412a",
  indirect: "#d98a06",
  potential: "#8a4fd8",
  unaffected: "#8f8776",
};

export const LEVEL_HEX: Record<string, string> = { LOW: "#17875a", MEDIUM: "#d98a06", HIGH: "#e2412a" };

/** Risk bands used by the score: LOW 0-29, MEDIUM 30-59, HIGH 60-100. */
export const LEVEL_BANDS: { level: "LOW" | "MEDIUM" | "HIGH"; from: number; to: number }[] = [
  { level: "LOW", from: 0, to: 29 },
  { level: "MEDIUM", from: 30, to: 59 },
  { level: "HIGH", from: 60, to: 100 },
];

/** Per-service risk colours on the graph: red high, orange medium, green low or no detected impact. */
export const RISK_HEX: Record<string, string> = { high: "#e2412a", medium: "#d98a06", low: "#17875a" };
export const RISK_LABEL: Record<string, string> = { high: "High", medium: "Medium", low: "Low" };

/** What the engine found for a service, as shown in the impact table. */
export const FINDING_META: Record<string, { label: string; tone: "red" | "orange" | "green" | "brand" | "violet" | "neutral"; note: string }> = {
  changed: { label: "Changed", tone: "brand", note: "Part of this change." },
  confirmed: { label: "Confirmed", tone: "red", note: "Code reads the changed element. File and line shown." },
  possible: { label: "Possible", tone: "orange", note: "Depends on the change, but no direct reference was found." },
  compatible: { label: "Compatible", tone: "green", note: "Depends on the changed service, but not on what changed." },
  none: { label: "No detected impact", tone: "neutral", note: "No dependency path was found. Not a guarantee." },
};

export const RELATION_LABEL: Record<string, string> = { changed: "Changed", direct: "Direct", indirect: "Indirect", none: "None" };
