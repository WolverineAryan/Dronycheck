"use client";

import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-xl text-sm font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--bg-canvas)] disabled:pointer-events-none disabled:opacity-50 active:scale-[0.99]",
  {
    variants: {
      variant: {
        default: "neu-accent",
        secondary:
          "neu-raised-sm text-[var(--ink)] hover:text-[var(--accent)]",
        outline:
          "border border-slate-300/70 bg-[var(--surface-elevated)] text-[var(--ink-secondary)] hover:border-[var(--accent)]/40 hover:text-[var(--ink)]",
        ghost:
          "text-[var(--ink-secondary)] hover:bg-[var(--surface-inset)] hover:text-[var(--ink)]",
        destructive:
          "bg-[var(--danger)] text-white shadow-[4px_6px_14px_rgba(225,29,72,0.22)] hover:bg-rose-700",
        soft:
          "bg-[var(--accent-soft)] text-[var(--accent)] hover:bg-blue-500/15",
      },
      size: {
        default: "h-10 px-4 py-2",
        sm: "h-8 rounded-lg px-3 text-xs",
        lg: "h-11 rounded-xl px-6 text-sm",
        icon: "h-9 w-9 rounded-xl",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";

export { Button, buttonVariants };
