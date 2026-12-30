"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  Crosshair,
  Eye,
  Layers,
  Pause,
  Play,
  ScanText,
  SkipBack,
  SkipForward,
  Sparkles,
} from "lucide-react";
import { api } from "@/lib/api";
import { useSoc } from "@/components/AppShell";
import { FrameVisual } from "@/components/FrameVisual";
import { TelemetryHUD } from "@/components/TelemetryHUD";
import { OcrInspector } from "@/components/OcrInspector";
import { ContinuityDiffCard } from "@/components/ContinuityDiffCard";
import { EmptyState, SectionHeader, SkeletonCard } from "@/components/UiPrimitives";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { EventItem, FrameItem, SessionItem, WatchSpot } from "@/lib/types";
import { cn, formatSec } from "@/lib/utils";

function ReplayContent() {
  const searchParams = useSearchParams();
  const initialSession = searchParams.get("session") || "";
  const initialSec = Number(searchParams.get("sec") || 0);
  const {
    selectedVideoId,
    selectedSessionId,
    setActiveSession,
    openAnalystChat,
  } = useSoc();
  const [frames, setFrames] = useState<FrameItem[]>([]);
  const [events, setEvents] = useState<EventItem[]>([]);
  const [watchSpots, setWatchSpots] = useState<WatchSpot[]>([]);
  const [loading, setLoading] = useState(true);

  const [currentIdx, setCurrentIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<1 | 2 | 4>(1);

  const [showSpots, setShowSpots] = useState(true);
  const [showDetections, setShowDetections] = useState(true);
  const [showOcrBoxes, setShowOcrBoxes] = useState(false);
  const [highlightOcrIdx, setHighlightOcrIdx] = useState<number | null>(null);

  useEffect(() => {
    if (initialSession && initialSession !== selectedSessionId) {
      setActiveSession(initialSession);
    }
  }, [initialSession]);

  const loadReplay = useCallback(
    async (sid: string) => {
      if (!sid) {
        setLoading(false);
        return;
      }
      setLoading(true);
      try {
        const [frRes, evList] = await Promise.all([
          api.getFrames({ session_id: sid, limit: 500 }),
          api.getEvents({ session_id: sid, limit: 200 }).catch(() => []),
        ]);
        const sorted = [...frRes.items].sort((a, b) => a.sec - b.sec);
        setFrames(sorted);
        setEvents(evList);

        const vid = sorted[0]?.video_id;
        if (vid) {
          const spots = await api.getWatchSpots(vid).catch(() => []);
          setWatchSpots(spots);
        } else {
          setWatchSpots([]);
        }

        if (initialSec > 0 && sorted.length > 0) {
          const matchIdx = sorted.findIndex((f) => Math.floor(f.sec) >= Math.floor(initialSec));
          setCurrentIdx(matchIdx >= 0 ? matchIdx : 0);
        } else {
          setCurrentIdx(0);
        }
      } finally {
        setLoading(false);
      }
    },
    [initialSec]
  );

  useEffect(() => {
    loadReplay(selectedSessionId);
  }, [selectedSessionId, loadReplay]);

  useEffect(() => {
    if (!playing || frames.length === 0) return;
    const ms = Math.round(1000 / speed);
    const id = setInterval(() => {
      setCurrentIdx((idx) => {
        if (idx >= frames.length - 1) {
          setPlaying(false);
          return idx;
        }
        return idx + 1;
      });
    }, ms);
    return () => clearInterval(id);
  }, [playing, speed, frames.length]);

  const currentFrame = frames[currentIdx] || null;
  const currentSecEvents = useMemo(() => {
    if (!currentFrame) return [];
    return events.filter((e) => Math.floor(e.sec) === Math.floor(currentFrame.sec));
  }, [events, currentFrame]);

  const eventSecs = useMemo(
    () => new Set(events.map((e) => Math.floor(e.sec))),
    [events]
  );

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Replay"
        actions={
          <Button
            variant="default"
            size="sm"
            onClick={() =>
              openAnalystChat({
                sessionId: selectedSessionId || null,
                videoId: currentFrame?.video_id || selectedVideoId || null,
                prompt: currentFrame
                  ? `What happened at ${formatSec(currentFrame.sec)}?`
                  : undefined,
              })
            }
          >
            Ask Analyst
          </Button>
        }
      />

      {loading ? (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
          <SkeletonCard className="h-96 xl:col-span-8" />
          <SkeletonCard className="h-96 xl:col-span-4" />
        </div>
      ) : frames.length === 0 ? (
        <EmptyState
          title="No frames available"
          description="Run analysis in Studio or pick another session."
        />
      ) : (
        <>
          <TelemetryHUD
            telemetry={currentFrame?.telemetry}
            sec={currentFrame?.sec}
            frameIndex={currentFrame?.frame_index}
            timestamp={currentFrame?.timestamp}
            zoneId={currentFrame?.zone_id}
            activeSpot={
              currentFrame?.spot_states?.find((s) => s.status !== "EMPTY") ||
              currentFrame?.spot_states?.[0] ||
              null
            }
          />

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            <div className="space-y-5 xl:col-span-8">
              <Card className="p-4 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="neu-inset inline-flex items-center gap-1 rounded-xl p-1">
                    <Button
                      type="button"
                      variant={showSpots ? "secondary" : "ghost"}
                      size="sm"
                      onClick={() => setShowSpots((v) => !v)}
                      className={cn(
                        "h-7 rounded-lg px-2.5 text-xs",
                        showSpots && "text-[var(--accent)]"
                      )}
                    >
                      <Crosshair className="h-3.5 w-3.5" />
                      Spots
                    </Button>
                    <Button
                      type="button"
                      variant={showDetections ? "secondary" : "ghost"}
                      size="sm"
                      onClick={() => setShowDetections((v) => !v)}
                      className={cn(
                        "h-7 rounded-lg px-2.5 text-xs",
                        showDetections && "text-[var(--accent)]"
                      )}
                    >
                      <Eye className="h-3.5 w-3.5" />
                      Boxes
                    </Button>
                    <Button
                      type="button"
                      variant={showOcrBoxes ? "secondary" : "ghost"}
                      size="sm"
                      onClick={() => setShowOcrBoxes((v) => !v)}
                      className={cn(
                        "h-7 rounded-lg px-2.5 text-xs",
                        showOcrBoxes && "text-[var(--accent)]"
                      )}
                    >
                      <ScanText className="h-3.5 w-3.5" />
                      OCR
                    </Button>
                  </div>
                  <span className="hud-text text-xs text-[var(--muted)]">
                    {currentIdx + 1} / {frames.length}
                  </span>
                </div>

                <FrameVisual
                  frame={currentFrame}
                  watchSpots={watchSpots}
                  showSpots={showSpots}
                  showDetections={showDetections}
                  showOcrBoxes={showOcrBoxes}
                  highlightOcrIndex={highlightOcrIdx}
                />

                <div className="space-y-3 pt-1">
                  <div className="space-y-1.5">
                    <input
                      type="range"
                      min={0}
                      max={Math.max(0, frames.length - 1)}
                      value={currentIdx}
                      onChange={(e) => {
                        setPlaying(false);
                        setCurrentIdx(Number(e.target.value));
                      }}
                      className="neu-scrubber w-full"
                    />
                    <div className="neu-inset relative h-1.5 w-full rounded-full">
                      {frames.map((f, idx) =>
                        eventSecs.has(Math.floor(f.sec)) ? (
                          <button
                            key={f.id}
                            type="button"
                            onClick={() => setCurrentIdx(idx)}
                            style={{
                              left: `${(idx / Math.max(1, frames.length - 1)) * 100}%`,
                            }}
                            title={`Event at ${formatSec(f.sec)}`}
                            className="absolute top-0 h-1.5 w-1.5 -translate-x-1/2 rounded-full bg-[var(--warning)] transition hover:bg-[var(--accent)]"
                          />
                        ) : null
                      )}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <Button
                        type="button"
                        variant="secondary"
                        size="icon"
                        onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                      >
                        <SkipBack className="h-4 w-4" />
                      </Button>
                      <Button
                        type="button"
                        onClick={() => setPlaying((p) => !p)}
                        className="min-w-24"
                      >
                        {playing ? (
                          <Pause className="h-4 w-4 fill-current" />
                        ) : (
                          <Play className="h-4 w-4 fill-current" />
                        )}
                        {playing ? "Pause" : "Play"}
                      </Button>
                      <Button
                        type="button"
                        variant="secondary"
                        size="icon"
                        onClick={() =>
                          setCurrentIdx((i) => Math.min(frames.length - 1, i + 1))
                        }
                      >
                        <SkipForward className="h-4 w-4" />
                      </Button>
                      <div className="neu-inset ml-1 inline-flex items-center rounded-xl p-0.5">
                        {([1, 2, 4] as const).map((sp) => (
                          <button
                            key={sp}
                            type="button"
                            onClick={() => setSpeed(sp)}
                            className={cn(
                              "rounded-lg px-2.5 py-1 hud-text text-[11px] font-medium transition",
                              speed === sp
                                ? "bg-[var(--surface-elevated)] text-[var(--accent)] shadow-sm"
                                : "text-[var(--muted)] hover:text-[var(--ink)]"
                            )}
                          >
                            {sp}×
                          </button>
                        ))}
                      </div>
                    </div>

                    <span className="hud-text text-xs text-[var(--ink-secondary)]">
                      {formatSec(currentFrame?.sec)} / {formatSec(frames[frames.length - 1]?.sec)}
                    </span>
                  </div>
                </div>

                {currentFrame?.caption && (
                  <div className="neu-inset rounded-xl px-4 py-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] font-medium uppercase tracking-wider text-[var(--muted)]">
                        Summary
                      </span>
                      {currentFrame.vlm_invoked && currentFrame.vlm_reason && (
                        <Badge variant="default">{currentFrame.vlm_reason}</Badge>
                      )}
                    </div>
                    <p className="mt-1 text-sm text-[var(--ink)]">
                      {currentFrame.caption}
                    </p>
                  </div>
                )}
              </Card>

              <Card>
                <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
                  <CardTitle>Events</CardTitle>
                  <div className="flex items-center gap-2">
                    {currentSecEvents.length > 0 && (
                      <Badge variant="warning">
                        {currentSecEvents.length} active
                      </Badge>
                    )}
                    <Badge variant="secondary">{events.length}</Badge>
                  </div>
                </CardHeader>
                <CardContent>
                  {events.length === 0 ? (
                    <p className="text-xs text-[var(--muted)]">No events logged.</p>
                  ) : (
                    <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
                      {events.map((ev) => {
                        const isCurrent =
                          currentFrame &&
                          Math.floor(ev.sec) === Math.floor(currentFrame.sec);
                        return (
                          <button
                            key={ev.id}
                            type="button"
                            onClick={() => {
                              const idx = frames.findIndex(
                                (f) => Math.floor(f.sec) >= Math.floor(ev.sec)
                              );
                              if (idx >= 0) setCurrentIdx(idx);
                            }}
                            className={cn(
                              "neu-raised-sm flex w-full items-center justify-between gap-3 rounded-xl px-3.5 py-2.5 text-left text-xs transition",
                              isCurrent && "ring-1 ring-[var(--accent)]"
                            )}
                          >
                            <div className="flex min-w-0 items-center gap-3">
                              <span className="hud-text shrink-0 font-semibold text-[var(--accent)]">
                                {formatSec(ev.sec)}
                              </span>
                              <span className="truncate text-[var(--ink)]">
                                {ev.summary}
                              </span>
                            </div>
                            <Badge variant="secondary" className="shrink-0 uppercase">
                              {ev.event_type}
                            </Badge>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>

            <div className="xl:col-span-4">
              <Tabs defaultValue="diff" className="w-full">
                <TabsList className="grid w-full grid-cols-3">
                  <TabsTrigger value="diff">
                    <Layers className="h-3.5 w-3.5" />
                    Diff
                  </TabsTrigger>
                  <TabsTrigger value="ocr">
                    <ScanText className="h-3.5 w-3.5" />
                    OCR
                  </TabsTrigger>
                  <TabsTrigger value="objects">
                    <Eye className="h-3.5 w-3.5" />
                    Objects
                  </TabsTrigger>
                </TabsList>

                <TabsContent value="diff" className="space-y-4">
                  {(currentFrame?.spot_states || []).length > 0 ? (
                    currentFrame!.spot_states.map((st) => (
                      <ContinuityDiffCard
                        key={st.spot_id}
                        spotState={st}
                        baselineCropFallback={
                          watchSpots.find((w) => w.id === st.spot_id)?.baseline_crop_url
                        }
                      />
                    ))
                  ) : (
                    <EmptyState
                      icon={Layers}
                      title="No spot diffs"
                      description="Add watch spots in Studio to compare frames."
                    />
                  )}
                </TabsContent>

                <TabsContent value="ocr">
                  <OcrInspector
                    ocrText={currentFrame?.ocr_text}
                    ocrHits={currentFrame?.ocr_hits || []}
                    onHoverHit={(idx) => {
                      setHighlightOcrIdx(idx);
                      if (idx !== null) setShowOcrBoxes(true);
                    }}
                  />
                </TabsContent>

                <TabsContent value="objects">
                  <Card>
                    <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
                      <CardTitle>Objects</CardTitle>
                      <Badge variant="secondary">
                        {currentFrame?.detections?.length ?? 0}
                      </Badge>
                    </CardHeader>
                    <CardContent className="space-y-2.5">
                      {(currentFrame?.detections || []).length === 0 ? (
                        <p className="text-xs text-[var(--muted)]">
                          No objects detected.
                        </p>
                      ) : (
                        currentFrame!.detections.map((d, idx) => (
                          <div
                            key={idx}
                            className="neu-raised-sm rounded-xl p-3 text-xs"
                          >
                            <div className="flex items-center justify-between">
                              <span className="font-semibold text-[var(--ink)]">
                                {d.label}
                                {d.track_id ? ` #${d.track_id}` : ""}
                              </span>
                              <span className="hud-text text-[var(--accent)] font-medium">
                                {Math.round((d.confidence ?? 0) * 100)}%
                              </span>
                            </div>
                            {d.bbox && (
                              <p className="mt-1 hud-text text-[10px] text-[var(--muted)]">
                                [{d.bbox.map((v) => Number(v).toFixed(2)).join(", ")}]
                              </p>
                            )}
                            {d.attributes && Object.keys(d.attributes).length > 0 && (
                              <div className="mt-2 flex flex-wrap gap-1.5">
                                {Object.entries(d.attributes).map(([k, v]) =>
                                  v !== null && v !== undefined && v !== "" ? (
                                    <Badge key={k} variant="outline" className="hud-text">
                                      {k}: {String(v)}
                                    </Badge>
                                  ) : null
                                )}
                              </div>
                            )}
                          </div>
                        ))
                      )}
                    </CardContent>
                  </Card>
                </TabsContent>
              </Tabs>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export default function ReplayPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-5">
          <SkeletonCard className="h-20" />
          <SkeletonCard className="h-96" />
        </div>
      }
    >
      <ReplayContent />
    </Suspense>
  );
}
