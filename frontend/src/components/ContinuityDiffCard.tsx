"use client";

import React from "react";
import { ArrowRight, Layers } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { cn, formatDuration, mediaUrl } from "@/lib/utils";
import type { SpotState } from "@/lib/types";
import { SpotStatusBadge } from "./UiPrimitives";

interface ContinuityDiffCardProps {
  spotState: SpotState;
  baselineCropFallback?: string | null;
  currentCropFallback?: string | null;
  className?: string;
}

function CropBox({
  label,
  url,
  highlight = false,
}: {
  label: string;
  url?: string | null;
  highlight?: boolean;
}) {
  const full = mediaUrl(url);
  return (
    <div
      className={cn(
        "neu-inset overflow-hidden rounded-xl",
        highlight && "ring-1 ring-[var(--accent)]/35"
      )}
    >
      <div className="px-2.5 py-1 text-[10px] font-medium uppercase tracking-wider text-[var(--muted)]">
        {label}
      </div>
      <div className="subtle-grid-bg flex aspect-[16/10] items-center justify-center bg-[var(--surface-inset)]">
        {full ? (
          <img src={full} alt={label} className="h-full w-full object-cover" />
        ) : (
          <Layers className="h-4 w-4 text-[var(--muted)]/50" />
        )}
      </div>
    </div>
  );
}

export function ContinuityDiffCard({
  spotState,
  baselineCropFallback,
  currentCropFallback,
  className,
}: ContinuityDiffCardProps) {
  const diffPct = Math.max(
    0,
    Math.min(100, spotState.ssim_diff <= 1 ? spotState.ssim_diff * 100 : spotState.ssim_diff)
  );
  const diffLabel =
    diffPct >= 45
      ? "High"
      : diffPct >= 20
        ? "Medium"
        : diffPct >= 5
          ? "Low"
          : "None";

  return (
    <Card className={cn("p-4", className)}>
      <div className="flex items-center justify-between gap-2">
        <p className="truncate text-sm font-semibold text-[var(--ink)]">
          {spotState.spot_name}
        </p>
        <SpotStatusBadge status={spotState.status} />
      </div>

      <div className="mt-3.5 grid grid-cols-[1fr_auto_1fr] items-center gap-2">
        <CropBox
          label="Baseline"
          url={spotState.baseline_crop_url || baselineCropFallback}
        />
        <ArrowRight className="h-3.5 w-3.5 text-[var(--muted)]" />
        <CropBox
          label="Current"
          url={spotState.current_crop_url || currentCropFallback}
          highlight={
            spotState.status === "EXTRA_OBJECT" || spotState.status === "DWELLING"
          }
        />
      </div>

      <div className="mt-3.5">
        <div className="mb-1.5 flex items-center justify-between text-[11px]">
          <span className="font-medium text-[var(--muted)]">Scene change</span>
          <span className="font-semibold text-[var(--ink)]">{diffLabel}</span>
        </div>
        <div className="neu-inset h-2 w-full overflow-hidden rounded-full">
          <div
            className={cn(
              "h-full rounded-full transition-all duration-300",
              diffPct >= 45
                ? "bg-[var(--danger)]"
                : diffPct >= 20
                  ? "bg-[var(--warning)]"
                  : "bg-[var(--success)]"
            )}
            style={{ width: `${Math.max(2, diffPct)}%` }}
          />
        </div>
      </div>

      <div className="mt-3.5 grid grid-cols-2 gap-2.5">
        <div className="neu-inset rounded-xl px-3 py-2">
          <p className="text-[10px] font-medium uppercase tracking-wider text-[var(--muted)]">
            Dwell
          </p>
          <p className="hud-text mt-0.5 text-sm font-semibold text-[var(--ink)]">
            {formatDuration(spotState.dwell_sec)}
          </p>
        </div>
        <div className="neu-inset rounded-xl px-3 py-2">
          <p className="text-[10px] font-medium uppercase tracking-wider text-[var(--muted)]">
            Entries
          </p>
          <p className="hud-text mt-0.5 text-sm font-semibold text-[var(--ink)]">
            {spotState.entry_count}×
          </p>
        </div>
      </div>

      {spotState.object_labels?.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {spotState.object_labels.map((lbl, idx) => (
            <Badge key={`${lbl}-${idx}`} variant="default">
              {lbl}
            </Badge>
          ))}
        </div>
      )}

      {spotState.note && (
        <p className="mt-3 text-xs leading-relaxed text-[var(--ink-secondary)]">
          {spotState.note}
        </p>
      )}
    </Card>
  );
}
