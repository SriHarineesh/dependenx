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
  potential: { label: "Potential (unverified)", color: "bg-potential", text: "text-potential", ring: "ring-potential/50" },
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
