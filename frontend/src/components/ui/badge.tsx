import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors",
  {
    variants: {
      variant: {
        default:
          "border-blue-500/20 bg-[var(--accent-soft)] text-[var(--accent)]",
        secondary:
          "border-slate-300/60 bg-[var(--surface-inset)] text-[var(--ink-secondary)]",
        success:
          "border-emerald-500/20 bg-[var(--success-soft)] text-[var(--success)]",
        warning:
          "border-amber-500/25 bg-[var(--warning-soft)] text-[var(--warning)]",
        destructive:
          "border-rose-500/20 bg-[var(--danger-soft)] text-[var(--danger)]",
        outline:
          "border-slate-300/70 bg-transparent text-[var(--ink-secondary)]",
      },
    },
    defaultVariants: {
      variant: "secondary",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}

export { Badge, badgeVariants };
