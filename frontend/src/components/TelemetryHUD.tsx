"use client";

import React from "react";
import { AlertTriangle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { cn, formatClock, formatSec } from "@/lib/utils";
import type { SpotState, Telemetry } from "@/lib/types";
import { SpotStatusBadge } from "./UiPrimitives";

interface TelemetryHUDProps {
  telemetry?: Telemetry | null;
  sec?: number;
  frameIndex?: number;
  timestamp?: string | null;
  zoneId?: string | null;
  activeSpot?: SpotState | null;
  compact?: boolean;
  className?: string;
}

export function TelemetryHUD({
  telemetry,
  sec,
  frameIndex,
  timestamp,
  zoneId,
  activeSpot,
  compact = false,
  className,
}: TelemetryHUDProps) {
  const lat = telemetry?.lat;
  const lon = telemetry?.lon;
  const alt = telemetry?.altitude_m;
  const hdg = telemetry?.heading_deg;
  const bat = telemetry?.battery_pct;
  const zone = zoneId || telemetry?.zone_id || "—";
  const ts = timestamp || telemetry?.timestamp;
  const isLowBat = bat !== null && bat !== undefined && bat < 25;

  const coordsText =
    lat !== null && lat !== undefined && lon !== null && lon !== undefined
      ? `${lat.toFixed(4)}, ${lon.toFixed(4)}`
      : "—";

  return (
    <div
      className={cn(
        "neu-raised rounded-2xl",
        compact ? "px-3.5 py-2" : "px-5 py-3",
        className
      )}
    >
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2.5">
        <div className="flex flex-col gap-0.5">
          <span className="text-[10px] font-medium uppercase tracking-wider text-[var(--muted)]">
            Time
          </span>
          <div className="flex items-center gap-2">
            <span className="hud-text text-xs font-semibold text-[var(--ink)]">
              {formatClock(ts)}
            </span>
            <span className="hud-text text-[11px] text-[var(--muted)]">
              {formatSec(sec)}
              {frameIndex !== undefined ? ` · #${frameIndex}` : ""}
            </span>
          </div>
        </div>

        <Separator orientation="vertical" className="hidden h-7 sm:block" />

        <div className="flex flex-col gap-0.5">
          <span className="text-[10px] font-medium uppercase tracking-wider text-[var(--muted)]">
            Zone
          </span>
          <span className="text-xs font-medium text-[var(--ink)]">{zone}</span>
        </div>

        <Separator orientation="vertical" className="hidden h-7 sm:block" />

        <div className="flex flex-col gap-0.5">
          <span className="text-[10px] font-medium uppercase tracking-wider text-[var(--muted)]">
            Coords
          </span>
          <span className="hud-text text-xs text-[var(--ink-secondary)]">
            {coordsText}
          </span>
        </div>

        <Separator orientation="vertical" className="hidden h-7 md:block" />

        <div className="flex flex-col gap-0.5">
          <span className="text-[10px] font-medium uppercase tracking-wider text-[var(--muted)]">
            Alt
          </span>
          <span className="hud-text text-xs font-medium text-[var(--ink)]">
            {alt !== null && alt !== undefined ? `${alt.toFixed(1)}m` : "—"}
          </span>
        </div>

        <div className="flex flex-col gap-0.5">
          <span className="text-[10px] font-medium uppercase tracking-wider text-[var(--muted)]">
            Hdg
          </span>
          <span className="hud-text text-xs font-medium text-[var(--ink)]">
            {hdg !== null && hdg !== undefined ? `${Math.round(hdg)}°` : "—"}
          </span>
        </div>

        <div className="flex flex-col gap-0.5">
          <span className="text-[10px] font-medium uppercase tracking-wider text-[var(--muted)]">
            Battery
          </span>
          <div className="flex items-center gap-2">
            <span
              className={cn(
                "hud-text text-xs font-semibold",
                isLowBat ? "text-[var(--danger)]" : "text-[var(--ink)]"
              )}
            >
              {bat !== null && bat !== undefined ? `${Math.round(bat)}%` : "—"}
            </span>
            {bat !== null && bat !== undefined && (
              <div className="neu-inset h-1.5 w-12 overflow-hidden rounded-full">
                <div
                  className={cn(
                    "h-full rounded-full transition-all",
                    isLowBat
                      ? "bg-[var(--danger)]"
                      : bat < 50
                        ? "bg-[var(--warning)]"
                        : "bg-[var(--success)]"
                  )}
                  style={{ width: `${Math.max(4, Math.min(100, bat))}%` }}
                />
              </div>
            )}
          </div>
        </div>

        {(activeSpot || telemetry?.malformed) && (
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {activeSpot && (
              <div className="flex items-center gap-2">
                <span className="text-[11px] font-medium text-[var(--muted)]">
                  {activeSpot.spot_name}
                </span>
                <SpotStatusBadge status={activeSpot.status} />
              </div>
            )}
            {telemetry?.malformed && (
              <Badge variant="warning">
                <AlertTriangle className="h-3 w-3" />
                {telemetry.warning || "Signal degraded"}
              </Badge>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
