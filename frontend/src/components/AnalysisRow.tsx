import { ArrowUpRight } from "lucide-react";
import { Link } from "react-router-dom";
import type { Analysis } from "@/lib/types";
import { timeAgo } from "@/lib/utils";
import { RiskBadge, Spinner } from "./common";
import { Badge } from "./ui/badge";

export function AnalysisRow({ a, showProject = true }: { a: Analysis; showProject?: boolean }) {
  return (
    <Link
      to={`/analyses/${a.id}`}
      className="group grid grid-cols-[1fr_auto] items-center gap-3 border-b border-line px-1 py-3 transition-all duration-200 last:border-0 hover:bg-lime/40 hover:px-3 sm:grid-cols-[1fr_auto_auto_auto]">
      <div className="min-w-0">
        <div className="truncate text-[14px] font-medium">{a.title}</div>
        <div className="mt-0.5 flex items-center gap-2 font-mono text-[11px] text-muted">
          <span>{a.id}</span>
          {showProject && a.project_name && <span className="truncate">· {a.project_name}</span>}
        </div>
      </div>
      <Badge className="hidden sm:inline-flex">{a.mode}</Badge>
      <span className="hidden font-mono text-[11px] text-subtle sm:block">{timeAgo(a.created_at)}</span>
      <span className="flex items-center gap-2">
        {a.status === "completed" ? (
          <RiskBadge level={a.risk_level} score={a.risk_score} />
        ) : a.status === "failed" ? (
          <Badge tone="red">failed</Badge>
        ) : (
          <Badge tone="brand">
            <Spinner className="size-3 text-brand" /> {a.status}
          </Badge>
        )}
        <ArrowUpRight className="size-4 text-subtle transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-fg" />
      </span>
    </Link>
  );
}
