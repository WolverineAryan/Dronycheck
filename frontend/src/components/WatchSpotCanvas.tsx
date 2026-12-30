"use client";

import React, { useRef, useState } from "react";
import {
  MousePointer2,
  Pentagon,
  Square,
  Undo2,
  Trash2,
  Check,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn, mediaUrl, spotColor } from "@/lib/utils";
import type { Point2D, WatchSpot } from "@/lib/types";

type DrawMode = "box" | "polygon" | "inspect";

interface WatchSpotCanvasProps {
  imageUrl?: string | null;
  frameLabel?: string;
  watchSpots: WatchSpot[];
  draftPolygon: Point2D[];
  onDraftChange: (poly: Point2D[]) => void;
  selectedSpotId?: string | null;
  onSelectSpot?: (spotId: string | null) => void;
  className?: string;
}

export function WatchSpotCanvas({
  imageUrl,
  frameLabel,
  watchSpots,
  draftPolygon,
  onDraftChange,
  selectedSpotId,
  onSelectSpot,
  className,
}: WatchSpotCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [mode, setMode] = useState<DrawMode>("box");
  const [dragStart, setDragStart] = useState<Point2D | null>(null);
  const [dragCurrent, setDragCurrent] = useState<Point2D | null>(null);
  const [cursorNorm, setCursorNorm] = useState<Point2D | null>(null);
  const [imgError, setImgError] = useState(false);

  const src = mediaUrl(imageUrl);

  const getNormPoint = (e: React.PointerEvent<HTMLDivElement>): Point2D => {
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) return [0, 0];
    const x = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const y = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    return [Number(x.toFixed(4)), Number(y.toFixed(4))];
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    const pt = getNormPoint(e);
    if (mode === "box") {
      e.currentTarget.setPointerCapture(e.pointerId);
      setDragStart(pt);
      setDragCurrent(pt);
    } else if (mode === "polygon") {
      onDraftChange([...draftPolygon, pt]);
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const pt = getNormPoint(e);
    setCursorNorm(pt);
    if (mode === "box" && dragStart) {
      setDragCurrent(pt);
    }
  };

  const handlePointerUp = () => {
    if (mode === "box" && dragStart && dragCurrent) {
      const [x1, y1] = dragStart;
      const [x2, y2] = dragCurrent;
      const minX = Math.min(x1, x2);
      const maxX = Math.max(x1, x2);
      const minY = Math.min(y1, y2);
      const maxY = Math.max(y1, y2);
      if (maxX - minX > 0.025 && maxY - minY > 0.025) {
        onDraftChange([
          [Number(minX.toFixed(4)), Number(minY.toFixed(4))],
          [Number(maxX.toFixed(4)), Number(minY.toFixed(4))],
          [Number(maxX.toFixed(4)), Number(maxY.toFixed(4))],
          [Number(minX.toFixed(4)), Number(maxY.toFixed(4))],
        ]);
      }
      setDragStart(null);
      setDragCurrent(null);
    }
  };

  const previewBoxPoly: Point2D[] | null =
    mode === "box" && dragStart && dragCurrent
      ? [
          [Math.min(dragStart[0], dragCurrent[0]), Math.min(dragStart[1], dragCurrent[1])],
          [Math.max(dragStart[0], dragCurrent[0]), Math.min(dragStart[1], dragCurrent[1])],
          [Math.max(dragStart[0], dragCurrent[0]), Math.max(dragStart[1], dragCurrent[1])],
          [Math.min(dragStart[0], dragCurrent[0]), Math.max(dragStart[1], dragCurrent[1])],
        ]
      : null;

  const activeDraft = previewBoxPoly || draftPolygon;

  return (
    <div className={cn("space-y-3", className)}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="neu-inset inline-flex items-center gap-1 rounded-xl p-1">
          <Button
            type="button"
            variant={mode === "box" ? "secondary" : "ghost"}
            size="sm"
            onClick={() => setMode("box")}
            className={cn(
              "h-7 rounded-lg px-2.5 text-xs",
              mode === "box" && "text-[var(--accent)]"
            )}
          >
            <Square className="h-3.5 w-3.5" />
            Box
          </Button>
          <Button
            type="button"
            variant={mode === "polygon" ? "secondary" : "ghost"}
            size="sm"
            onClick={() => setMode("polygon")}
            className={cn(
              "h-7 rounded-lg px-2.5 text-xs",
              mode === "polygon" && "text-[var(--accent)]"
            )}
          >
            <Pentagon className="h-3.5 w-3.5" />
            Polygon
          </Button>
          <Button
            type="button"
            variant={mode === "inspect" ? "secondary" : "ghost"}
            size="sm"
            onClick={() => setMode("inspect")}
            className={cn(
              "h-7 rounded-lg px-2.5 text-xs",
              mode === "inspect" && "text-[var(--accent)]"
            )}
          >
            <MousePointer2 className="h-3.5 w-3.5" />
            Select
          </Button>
        </div>

        <div className="flex items-center gap-1.5">
          {cursorNorm && (
            <span className="neu-inset hidden rounded-lg px-2 py-1 hud-text text-[10px] text-[var(--muted)] sm:inline-block">
              {cursorNorm[0].toFixed(2)}, {cursorNorm[1].toFixed(2)}
            </span>
          )}
          {draftPolygon.length > 0 && (
            <>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onDraftChange(draftPolygon.slice(0, -1))}
                className="h-8 px-2.5 text-xs"
              >
                <Undo2 className="h-3.5 w-3.5" />
                Undo
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => onDraftChange([])}
                className="h-8 px-2.5 text-xs text-[var(--danger)] hover:bg-[var(--danger-soft)] hover:text-[var(--danger)]"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Clear
              </Button>
            </>
          )}
        </div>
      </div>

      <div
        ref={containerRef}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerLeave={() => {
          setCursorNorm(null);
          if (dragStart) handlePointerUp();
        }}
        className={cn(
          "neu-inset relative aspect-video w-full overflow-hidden rounded-2xl select-none touch-none",
          mode === "inspect" ? "cursor-default" : "cursor-crosshair"
        )}
      >
        {src && !imgError ? (
          <img
            src={src}
            alt={frameLabel || "Baseline frame"}
            draggable={false}
            onError={() => setImgError(true)}
            className="h-full w-full object-cover pointer-events-none"
          />
        ) : (
          <div className="subtle-grid-bg relative flex h-full w-full flex-col items-center justify-center bg-gradient-to-br from-[#F4F6FA] to-[#E5EAF2] p-6 text-center pointer-events-none">
            <div className="pointer-events-none absolute left-3 top-3 h-4 w-4 border-l border-t border-slate-400/50" />
            <div className="pointer-events-none absolute right-3 top-3 h-4 w-4 border-r border-t border-slate-400/50" />
            <div className="pointer-events-none absolute bottom-3 left-3 h-4 w-4 border-b border-l border-slate-400/50" />
            <div className="pointer-events-none absolute bottom-3 right-3 h-4 w-4 border-b border-r border-slate-400/50" />
            <div className="rounded-xl bg-white/80 px-4 py-2.5 shadow-sm backdrop-blur-sm">
              <p className="text-xs font-medium text-[var(--ink-secondary)]">
                {frameLabel || "Reference canvas"}
              </p>
            </div>
          </div>
        )}

        <svg
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          className="absolute inset-0 h-full w-full pointer-events-none"
        >
          {watchSpots.map((spot, idx) => {
            if (!spot.polygon || spot.polygon.length < 3) return null;
            const selected = spot.id === selectedSpotId;
            const color = selected ? "#2563EB" : spotColor(idx);
            const pts = spot.polygon.map(([x, y]) => `${x * 100},${y * 100}`).join(" ");
            return (
              <g key={spot.id}>
                <polygon
                  points={pts}
                  fill={color}
                  fillOpacity={selected ? 0.2 : 0.1}
                  stroke={color}
                  strokeWidth={selected ? 0.85 : 0.55}
                />
                {spot.polygon.map(([x, y], pi) => (
                  <circle
                    key={pi}
                    cx={x * 100}
                    cy={y * 100}
                    r={selected ? 0.9 : 0.6}
                    fill={color}
                    stroke="#FFFFFF"
                    strokeWidth={0.25}
                  />
                ))}
              </g>
            );
          })}

          {activeDraft.length > 0 && (
            <g>
              {activeDraft.length >= 3 ? (
                <polygon
                  points={activeDraft.map(([x, y]) => `${x * 100},${y * 100}`).join(" ")}
                  fill="#2563EB"
                  fillOpacity={0.14}
                  stroke="#2563EB"
                  strokeWidth={0.75}
                  strokeDasharray="1.8 1"
                />
              ) : (
                <polyline
                  points={activeDraft.map(([x, y]) => `${x * 100},${y * 100}`).join(" ")}
                  fill="none"
                  stroke="#2563EB"
                  strokeWidth={0.75}
                  strokeDasharray="1.8 1"
                />
              )}
              {activeDraft.map(([x, y], idx) => (
                <circle
                  key={`draft-${idx}`}
                  cx={x * 100}
                  cy={y * 100}
                  r={1.05}
                  fill="#2563EB"
                  stroke="#FFFFFF"
                  strokeWidth={0.4}
                />
              ))}
            </g>
          )}
        </svg>

        {watchSpots.map((spot, idx) => {
          if (!spot.polygon?.length) return null;
          const minX = Math.min(...spot.polygon.map((p) => p[0]));
          const minY = Math.min(...spot.polygon.map((p) => p[1]));
          const selected = spot.id === selectedSpotId;
          const color = selected ? "#2563EB" : spotColor(idx);
          return (
            <button
              key={`lbl-${spot.id}`}
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onSelectSpot?.(spot.id);
              }}
              style={{
                left: `${Math.max(1, Math.min(82, minX * 100))}%`,
                top: `${Math.max(1, Math.min(88, minY * 100))}%`,
              }}
              className={cn(
                "absolute inline-flex items-center gap-1.5 rounded-lg bg-white/92 px-2 py-0.5 text-[10px] font-semibold text-[var(--ink)] shadow-sm backdrop-blur-sm transition",
                selected && "ring-2 ring-[var(--accent)]"
              )}
            >
              <span
                className="h-1.5 w-1.5 rounded-full"
                style={{ backgroundColor: color }}
              />
              {spot.name}
            </button>
          );
        })}

        <div className="pointer-events-none absolute bottom-2.5 left-2.5 inline-flex items-center gap-1.5 rounded-lg bg-white/88 px-2.5 py-1 text-[10px] font-medium text-[var(--ink-secondary)] shadow-sm backdrop-blur-sm">
          {draftPolygon.length >= 3 ? (
            <>
              <Check className="h-3 w-3 text-[var(--accent)]" />
              <span>{draftPolygon.length} pts ready</span>
            </>
          ) : mode === "box" ? (
            <span>Drag to draw</span>
          ) : mode === "polygon" ? (
            <span>Click points ({draftPolygon.length}/3)</span>
          ) : (
            <span>Select a spot</span>
          )}
        </div>
      </div>
    </div>
  );
}
