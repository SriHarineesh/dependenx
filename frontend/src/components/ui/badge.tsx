import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";
import { cn } from "@/lib/utils";

const badgeVariants = cva("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[10.5px] font-medium leading-4 tracking-tight", {
  variants: {
    tone: {
      neutral: "border-line-strong bg-panel-2 text-muted",
      brand: "border-brand/30 bg-brand/10 text-brand",
      red: "border-direct/30 bg-direct/10 text-direct",
      orange: "border-indirect/30 bg-indirect/10 text-indirect",
      green: "border-ok/30 bg-ok/10 text-ok",
      violet: "border-potential/30 bg-potential/10 text-potential",
    },
  },
  defaultVariants: { tone: "neutral" },
});

export function Badge({ className, tone, ...props }: React.HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}
