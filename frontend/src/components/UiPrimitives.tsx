"use client";

import React from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import {
  cn,
  severityClasses,
  alertStatusClasses,
  spotStatusClasses,
} from "@/lib/utils";
import type { AlertStatus, Severity, SpotStatus } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

export function SeverityBadge({
  severity,
  className,
}: {
  severity?: Severity | string;
  className?: string;
}) {
  const s = severityClasses(severity);
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider",
        s.bg,
        s.text,
        s.border,
        className
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", s.dot)} />
      {severity || "INFO"}
    </span>
  );
}

export function AlertStatusBadge({
  status,
  className,
}: {
  status?: AlertStatus | string;
  className?: string;
}) {
  const s = alertStatusClasses(status);
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider",
        s.bg,
        s.text,
        s.border,
        className
      )}
    >
      {status || "OPEN"}
    </span>
  );
}

export function SpotStatusBadge({
  status,
  className,
}: {
  status?: SpotStatus | string;
  className?: string;
}) {
  const s = spotStatusClasses(status);
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider",
        s.bg,
        s.text,
        s.border,
        className
      )}
    >
      {(status || "EMPTY").replace("_", " ")}
    </span>
  );
}

export function StatCard({
  label,
  value,
  sublabel,
}: {
  label: string;
  value: string | number;
  sublabel?: string;
  icon?: React.ComponentType<{ className?: string }>;
  accent?: "accent" | "emerald" | "cyan" | "rose" | "amber" | "sky" | "slate";
  badge?: string;
}) {
  return (
    <Card className="p-5">
      <p className="text-[11px] font-medium uppercase tracking-wider text-[var(--muted)]">
        {label}
      </p>
      <p className="hud-text mt-2 text-2xl font-semibold text-[var(--ink)]">
        {value}
      </p>
      {sublabel && (
        <p className="mt-1 truncate text-xs text-[var(--muted)]">{sublabel}</p>
      )}
    </Card>
  );
}

export const MetricCard = StatCard;

export function SectionHeader({
  title,
  subtitle,
  actions,
  className,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between",
        className
      )}
    >
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight text-[var(--ink)]">
          {title}
        </h1>
        {subtitle && (
          <p className="mt-1 text-sm text-[var(--muted)]">{subtitle}</p>
        )}
      </div>
      {actions && (
        <div className="flex flex-wrap items-center gap-2.5">{actions}</div>
      )}
    </div>
  );
}

export const PageHeader = SectionHeader;

export function SkeletonCard({ className }: { className?: string }) {
  return (
    <Card className={cn("p-5", className)}>
      <Skeleton className="h-3 w-20" />
      <Skeleton className="mt-3 h-7 w-16" />
    </Card>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  icon?: React.ComponentType<{ className?: string }>;
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <Card className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <h3 className="text-sm font-semibold text-[var(--ink)]">{title}</h3>
      {description && (
        <p className="mt-1 max-w-sm text-xs text-[var(--muted)]">{description}</p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </Card>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="neu-raised-sm flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-rose-500/25 px-4 py-3 text-sm text-[var(--danger)]">
      <div className="flex items-center gap-2">
        <AlertCircle className="h-4 w-4 shrink-0" />
        <span className="font-medium">{message}</span>
      </div>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </Button>
      )}
    </div>
  );
}
