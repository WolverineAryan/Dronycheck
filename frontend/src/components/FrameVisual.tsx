"use client";

import React, { useEffect, useState } from "react";
import { cn, formatClock, formatSec, mediaUrl, spotColor, spotStatusClasses } from "@/lib/utils";
import type { Detection, FrameItem, OcrHit, WatchSpot } from "@/lib/types";

interface FrameVisualProps {
  frame?: FrameItem | null;
  watchSpots?: WatchSpot[];
  showSpots?: boolean;
  showDetections?: boolean;
  showOcrBoxes?: boolean;
  highlightOcrIndex?: number | null;
  highlightSpotId?: string | null;
  className?: string;
  aspectClass?: string;
  compact?: boolean;
}

function normalizeBox(
  bbox?: number[] | null
): [number, number, number, number] | null {
  if (!bbox || bbox.length < 4) return null;
  let [x1, y1, x2, y2] = bbox.map(Number);
  if ([x1, y1, x2, y2].some((v) => Number.isNaN(v))) return null;
  if (x1 <= 1 && y1 <= 1 && x2 <= 1 && y2 <= 1) {
    if (x2 <= x1 && x1 + x2 <= 1.2) x2 = x1 + x2;
    if (y2 <= y1 && y1 + y2 <= 1.2) y2 = y1 + y2;
    return [
      Math.max(0, Math.min(1, x1)),
      Math.max(0, Math.min(1, y1)),
      Math.max(0, Math.min(1, x2)),
      Math.max(0, Math.min(1, y2)),
    ];
  }
  return null;
}

export function FrameVisual({
  frame,
  watchSpots = [],
  showSpots = true,
  showDetections = true,
  showOcrBoxes = false,
  highlightOcrIndex = null,
  highlightSpotId = null,
  className,
  aspectClass = "aspect-video",
  compact = false,
}: FrameVisualProps) {
  const [imgError, setImgError] = useState(false);
  const src = mediaUrl(frame?.image_url || frame?.thumbnail_url);

  useEffect(() => {
    setImgError(false);
  }, [src]);

  const showImage = Boolean(src) && !imgError;

  const hasAlertSpot = frame?.spot_states?.some(
    (s) => s.status === "EXTRA_OBJECT" || s.status === "DWELLING"
  );

  return (
    <div
      className={cn(
        "relative w-full overflow-hidden rounded-2xl bg-[var(--surface-inset)] select-none",
        aspectClass,
        className
      )}
    >
      {showImage ? (
        <img
          src={src!}
          alt={frame?.caption || `Frame ${frame?.frame_index ?? 0}`}
          onError={() => setImgError(true)}
          className="h-full w-full object-cover"
        />
      ) : (
        <div className="subtle-grid-bg relative flex h-full w-full flex-col justify-between overflow-hidden bg-gradient-to-br from-[#F4F6FA] via-[#EDF0F6] to-[#E4E9F2] p-3">
          <div className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 border-l border-t border-slate-400/50" />
          <div className="pointer-events-none absolute right-2.5 top-2.5 h-3.5 w-3.5 border-r border-t border-slate-400/50" />
          <div className="pointer-events-none absolute bottom-2.5 left-2.5 h-3.5 w-3.5 border-b border-l border-slate-400/50" />
          <div className="pointer-events-none absolute bottom-2.5 right-2.5 h-3.5 w-3.5 border-b border-r border-slate-400/50" />

          <div className="relative z-10 flex items-center justify-between gap-2 text-[10px]">
            <span className="rounded-md bg-white/80 px-2 py-0.5 font-medium uppercase tracking-wider text-[var(--ink-secondary)] shadow-sm backdrop-blur-sm">
              {frame?.zone_id || frame?.telemetry?.zone_id || "Sector"}
            </span>
            <span className="hud-text rounded-md bg-white/80 px-2 py-0.5 text-[var(--muted)] shadow-sm backdrop-blur-sm">
              {formatClock(frame?.timestamp || frame?.telemetry?.timestamp)} · {formatSec(frame?.sec)}
            </span>
          </div>

          {!compact && (
            <div className="relative z-10 mx-auto max-w-[78%] rounded-xl bg-white/82 px-5 py-3.5 text-center shadow-sm backdrop-blur-sm">
              <p className="hud-text text-[10px] font-medium uppercase tracking-wider text-[var(--muted)]">
                Frame #{frame?.frame_index ?? 0}
              </p>
              <p className="mt-1 text-xs leading-relaxed text-[var(--ink)] sm:text-sm">
                {frame?.caption || "No activity recorded."}
              </p>
              {frame?.ocr_text && (
                <p className="mt-1.5 truncate hud-text text-[10px] text-[var(--accent)]">
                  {frame.ocr_text}
                </p>
              )}
            </div>
          )}

          <div className="relative z-10 flex items-center justify-between hud-text text-[10px] text-[var(--muted)]">
            <span>
              {frame?.telemetry?.altitude_m ?? 0}m · {Math.round(frame?.telemetry?.heading_deg ?? 0)}°
            </span>
            <span className={hasAlertSpot ? "font-medium text-[var(--warning)]" : ""}>
              {frame?.detections?.length ?? 0} obj · {frame?.ocr_hits?.length ?? 0} ocr
            </span>
          </div>
        </div>
      )}

      <svg
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        className="pointer-events-none absolute inset-0 h-full w-full"
      >
        {showSpots &&
          watchSpots.map((spot, idx) => {
            if (!spot.polygon || spot.polygon.length < 3) return null;
            const state = frame?.spot_states?.find(
              (st) => st.spot_id === spot.id || st.spot_name === spot.name
            );
            const stroke = state
              ? spotStatusClasses(state.status).stroke
              : spotColor(idx);
            const isHighlighted = highlightSpotId === spot.id;
            const pts = spot.polygon
              .map(([x, y]) => `${x * 100},${y * 100}`)
              .join(" ");
            return (
              <g key={spot.id}>
                <polygon
                  points={pts}
                  fill={stroke}
                  fillOpacity={isHighlighted ? 0.2 : 0.08}
                  stroke={stroke}
                  strokeWidth={isHighlighted ? 0.85 : 0.55}
                  strokeDasharray={state?.status === "EMPTY" ? "1.8 1.2" : undefined}
                />
              </g>
            );
          })}

        {showDetections &&
          (frame?.detections || []).map((det: Detection, idx: number) => {
            const box = normalizeBox(det.bbox);
            if (!box) return null;
            const [x1, y1, x2, y2] = box;
            const isPerson = det.label.toLowerCase().includes("person");
            const color = isPerson ? "#D97706" : "#2563EB";
            return (
              <rect
                key={`det-${idx}`}
                x={x1 * 100}
                y={y1 * 100}
                width={Math.max(1, (x2 - x1) * 100)}
                height={Math.max(1, (y2 - y1) * 100)}
                fill={color}
                fillOpacity={0.08}
                stroke={color}
                strokeWidth={0.6}
              />
            );
          })}

        {showOcrBoxes &&
          (frame?.ocr_hits || []).map((hit: OcrHit, idx: number) => {
            const box = normalizeBox(hit.bbox || null);
            if (!box) return null;
            const [x1, y1, x2, y2] = box;
            const active = highlightOcrIndex === idx;
            return (
              <rect
                key={`ocr-${idx}`}
                x={x1 * 100}
                y={y1 * 100}
                width={Math.max(1, (x2 - x1) * 100)}
                height={Math.max(1, (y2 - y1) * 100)}
                fill={active ? "#2563EB" : "#64748B"}
                fillOpacity={active ? 0.22 : 0.1}
                stroke={active ? "#2563EB" : "#64748B"}
                strokeWidth={active ? 0.75 : 0.4}
              />
            );
          })}
      </svg>

      {!compact &&
        showSpots &&
        watchSpots.map((spot, idx) => {
          if (!spot.polygon?.length) return null;
          const minX = Math.min(...spot.polygon.map((p) => p[0]));
          const minY = Math.min(...spot.polygon.map((p) => p[1]));
          const state = frame?.spot_states?.find(
            (st) => st.spot_id === spot.id || st.spot_name === spot.name
          );
          const color = state
            ? spotStatusClasses(state.status).stroke
            : spotColor(idx);
          return (
            <div
              key={`label-spot-${spot.id}`}
              style={{
                left: `${Math.max(1, Math.min(82, minX * 100))}%`,
                top: `${Math.max(1, Math.min(90, minY * 100))}%`,
              }}
              className="pointer-events-none absolute inline-flex items-center gap-1.5 rounded-md bg-white/90 px-1.5 py-0.5 text-[10px] font-medium text-[var(--ink)] shadow-sm backdrop-blur-sm"
            >
              <span
                className="h-1.5 w-1.5 rounded-full"
                style={{ backgroundColor: color }}
              />
              <span>{spot.name}</span>
              {state && (
                <span className="text-[9px] uppercase text-[var(--muted)]">
                  {state.status.replace("_", " ")}
                </span>
              )}
            </div>
          );
        })}

      {!compact &&
        showDetections &&
        (frame?.detections || []).map((det, idx) => {
          const box = normalizeBox(det.bbox);
          if (!box) return null;
          const [x1, y1] = box;
          const isPerson = det.label.toLowerCase().includes("person");
          return (
            <div
              key={`label-det-${idx}`}
              style={{
                left: `${Math.max(1, Math.min(80, x1 * 100))}%`,
                top: `${Math.max(1, Math.min(88, y1 * 100 - 4.5))}%`,
              }}
              className={cn(
                "pointer-events-none absolute rounded-md px-1.5 py-0.5 text-[10px] font-semibold text-white shadow-sm",
                isPerson ? "bg-[#D97706]" : "bg-[#2563EB]"
              )}
            >
              {det.label}
            </div>
          );
        })}

      {frame?.vlm_invoked && !compact && (
        <div className="absolute right-2.5 top-2.5 rounded-full bg-white/90 px-2.5 py-0.5 text-[10px] font-semibold text-[var(--accent)] shadow-sm backdrop-blur-sm">
          Verified
        </div>
      )}
    </div>
  );
}
