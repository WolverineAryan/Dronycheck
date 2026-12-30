"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  CheckCircle2,
  Loader2,
  Play,
  Plus,
  ShieldAlert,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { api } from "@/lib/api";
import { useSoc } from "@/components/AppShell";
import { WatchSpotCanvas } from "@/components/WatchSpotCanvas";
import { EmptyState, SectionHeader } from "@/components/UiPrimitives";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import type {
  AnalysisMode,
  FrameItem,
  Point2D,
  VideoItem,
  WatchSpot,
} from "@/lib/types";
import { cn, formatDuration, formatSec, spotColor } from "@/lib/utils";

interface FeedLine {
  id: string;
  kind: "frame" | "event" | "alert" | "done" | "info";
  text: string;
  time: string;
}

export default function StudioPage() {
  const {
    lastEvent,
    pushToast,
    refreshHealth,
    videos,
    selectedVideoId,
    reloadCatalog,
  } = useSoc();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [frames, setFrames] = useState<FrameItem[]>([]);
  const [baselineSec, setBaselineSec] = useState<number>(0);

  const [watchSpots, setWatchSpots] = useState<WatchSpot[]>([]);
  const [selectedSpotId, setSelectedSpotId] = useState<string | null>(null);
  const [draftPolygon, setDraftPolygon] = useState<Point2D[]>([]);

  const [spotName, setSpotName] = useState("");
  const [monitoringIntent, setMonitoringIntent] = useState("");
  const [zoneId, setZoneId] = useState("main_gate");
  const [restricted, setRestricted] = useState(false);
  const [savingSpot, setSavingSpot] = useState(false);

  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);

  const [mode, setMode] = useState<AnalysisMode>("hybrid");
  const [running, setRunning] = useState(false);
  const [lastSessionId, setLastSessionId] = useState<string | null>(null);
  const [feed, setFeed] = useState<FeedLine[]>([]);

  const loadVideoDetails = useCallback(async (vid: string) => {
    if (!vid) return;
    try {
      const [spots, frRes] = await Promise.all([
        api.getWatchSpots(vid).catch(() => []),
        api
          .getFrames({ video_id: vid, limit: 120 })
          .catch(() => ({ items: [], total: 0 })),
      ]);
      setWatchSpots(spots);
      let loadedFrames = frRes.items;
      if (loadedFrames.length === 0) {
        try {
          const base = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
          const r = await fetch(`${base}/api/v1/videos/${encodeURIComponent(vid)}/preview-frames`, { cache: "no-store" });
          if (r.ok) {
            const previews = (await r.json()) as FrameItem[];
            if (Array.isArray(previews) && previews.length > 0) {
              loadedFrames = previews;
            }
          }
        } catch {
          loadedFrames = [];
        }
      }
      setFrames(loadedFrames);
      setBaselineSec(loadedFrames[0]?.sec ?? 0);
    } catch {
      setWatchSpots([]);
      setFrames([]);
    }
  }, []);

  useEffect(() => {
    if (selectedVideoId) {
      setDraftPolygon([]);
      setSelectedSpotId(null);
      loadVideoDetails(selectedVideoId);
    }
  }, [selectedVideoId, loadVideoDetails]);

  useEffect(() => {
    if (!lastEvent) return;
    const now = new Date().toLocaleTimeString();
    if (lastEvent.event === "frame_processed") {
      setFeed((prev) =>
        [
          {
            id: `${Date.now()}-${Math.random()}`,
            kind: "frame" as const,
            text: `Frame #${lastEvent.data.frame_index ?? lastEvent.data.sec ?? "?"} · ${lastEvent.data.spot_count ?? 0} spots · ${lastEvent.data.ocr_hits ?? 0} OCR`,
            time: now,
          },
          ...prev,
        ].slice(0, 24)
      );
    } else if (lastEvent.event === "event_logged") {
      setFeed((prev) =>
        [
          {
            id: `${Date.now()}-${Math.random()}`,
            kind: "event" as const,
            text: String(lastEvent.data.summary || lastEvent.data.event_type || "Event logged"),
            time: now,
          },
          ...prev,
        ].slice(0, 24)
      );
    } else if (lastEvent.event === "alert_raised") {
      setFeed((prev) =>
        [
          {
            id: `${Date.now()}-${Math.random()}`,
            kind: "alert" as const,
            text: `${lastEvent.data.severity || "HIGH"}: ${lastEvent.data.title || lastEvent.data.summary}`,
            time: now,
          },
          ...prev,
        ].slice(0, 24)
      );
    } else if (lastEvent.event === "session_complete") {
      setRunning(false);
      if (lastEvent.data.session_id) setLastSessionId(String(lastEvent.data.session_id));
      setFeed((prev) =>
        [
          {
            id: `${Date.now()}-${Math.random()}`,
            kind: "done" as const,
            text: `Complete · ${lastEvent.data.frame_count ?? "all"} frames indexed.`,
            time: now,
          },
          ...prev,
        ].slice(0, 24)
      );
    }
  }, [lastEvent]);

  const handleUploadFile = async (file: File) => {
    if (!file) return;
    setUploading(true);
    try {
      const created = await api.uploadVideo(file, file.name.replace(/\.[^.]+$/, ""));
      pushToast({
        kind: "session",
        title: "Video Uploaded",
        body: `${created.title} (${created.frame_count || 0} frames)`,
      });
      await reloadCatalog(created.id);
      await refreshHealth();
    } catch (err) {
      pushToast({
        kind: "alert",
        title: "Upload Failed",
        body: (err as Error).message,
      });
    } finally {
      setUploading(false);
    }
  };

  const handleSaveSpot = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedVideoId) return;
    if (draftPolygon.length < 3) {
      pushToast({
        kind: "info",
        title: "Draw a region",
        body: "Draw a box or click at least 3 polygon points.",
      });
      return;
    }
    const cleanName = spotName.trim();
    const cleanIntent = monitoringIntent.trim();
    if (!cleanName || !cleanIntent) {
      pushToast({
        kind: "info",
        title: "Missing fields",
        body: "Enter both a spot name and monitoring intent.",
      });
      return;
    }

    const intentPayload =
      restricted && !/restricted/i.test(cleanIntent)
        ? `${cleanIntent} (restricted)`
        : cleanIntent;

    setSavingSpot(true);
    try {
      const created = await api.createWatchSpot(selectedVideoId, {
        name: cleanName,
        monitoring_intent: intentPayload,
        polygon: draftPolygon,
        baseline_frame_sec: baselineSec,
        zone_id: zoneId.trim() || undefined,
      });
      setWatchSpots((prev) => [...prev, created]);
      setDraftPolygon([]);
      setSpotName("");
      setMonitoringIntent("");
      setRestricted(false);
      pushToast({
        kind: "session",
        title: "Spot Added",
        body: `${created.name} at t=${formatSec(baselineSec)}`,
      });
    } catch (err) {
      pushToast({
        kind: "alert",
        title: "Save Failed",
        body: (err as Error).message,
      });
    } finally {
      setSavingSpot(false);
    }
  };

  const handleDeleteSpot = async (spotId: string) => {
    try {
      await api.deleteWatchSpot(spotId);
      setWatchSpots((prev) => prev.filter((s) => s.id !== spotId));
      if (selectedSpotId === spotId) setSelectedSpotId(null);
    } catch (err) {
      pushToast({
        kind: "alert",
        title: "Delete Failed",
        body: (err as Error).message,
      });
    }
  };

  const handleLaunch = async () => {
    if (!selectedVideoId) return;
    setRunning(true);
    setFeed([
      {
        id: "start",
        kind: "info",
        text: `Starting ${mode} analysis on ${selectedVideoId}...`,
        time: new Date().toLocaleTimeString(),
      },
    ]);
    try {
      const res = await api.analyzeVideo(selectedVideoId, { mode });
      const sid = res.session_id || res.id;
      if (sid) setLastSessionId(sid);

      let finalStatus = String(res.status || "running").toLowerCase();
      if (sid && finalStatus === "running") {
        const deadline = Date.now() + 180_000;
        while (Date.now() < deadline) {
          await new Promise((r) => setTimeout(r, 2000));
          const sessions = await api.getSessions().catch(() => []);
          const current = sessions.find((s) => s.id === sid);
          if (current) {
            finalStatus = String(current.status || "running").toLowerCase();
            if (finalStatus === "completed" || finalStatus === "failed") {
              break;
            }
          }
        }
      }

      setRunning(false);
      await reloadCatalog(selectedVideoId);
      await loadVideoDetails(selectedVideoId);
      await refreshHealth();

      if (finalStatus === "failed") {
        setFeed((prev) => [
          {
            id: `fail-${Date.now()}`,
            kind: "alert",
            text: `Analysis failed for session ${sid || ""}.`,
            time: new Date().toLocaleTimeString(),
          },
          ...prev,
        ]);
        pushToast({
          kind: "alert",
          title: "Analysis Failed",
          body: "Check backend logs for details.",
        });
      } else {
        setFeed((prev) => [
          {
            id: `ok-${Date.now()}`,
            kind: "done",
            text: res.message || `Session ${sid || "ready"} complete.`,
            time: new Date().toLocaleTimeString(),
          },
          ...prev,
        ]);
        pushToast({
          kind: "session",
          title: "Analysis Complete",
          body: sid ? `Session ${sid} ready.` : "Results saved.",
          href: sid ? `/replay?session=${sid}` : "/replay",
        });
      }
    } catch (err) {
      setRunning(false);
      setFeed((prev) => [
        {
          id: `err-${Date.now()}`,
          kind: "alert",
          text: (err as Error).message,
          time: new Date().toLocaleTimeString(),
        },
        ...prev,
      ]);
    }
  };

  const currentVideo = videos.find((v) => v.id === selectedVideoId);
  const baselineFrame =
    frames.find((f) => Math.floor(f.sec) === Math.floor(baselineSec)) || frames[0];
  const maxSec = Math.max(
    1,
    Math.floor(currentVideo?.duration_sec || frames[frames.length - 1]?.sec || 30)
  );

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Studio"
        subtitle="Select a video, define watch spots, and launch analysis."
        actions={
          lastSessionId ? (
            <Button variant="secondary" asChild>
              <Link href={`/replay?session=${lastSessionId}`}>
                Open Replay
                <ArrowRight className="h-4 w-4" />
              </Link>
            </Button>
          ) : null
        }
      />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="space-y-5 xl:col-span-8">
          <Card
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              const f = e.dataTransfer.files?.[0];
              if (f) handleUploadFile(f);
            }}
            className={cn(
              "p-5 space-y-4 transition",
              dragOver && "ring-2 ring-[var(--accent)]"
            )}
          >
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm font-medium text-[var(--ink-secondary)]">
                {currentVideo ? `${currentVideo.title} · ${formatDuration(currentVideo.duration_sec)}` : "No video selected"}
              </p>
              <input
                ref={fileInputRef}
                type="file"
                accept="video/mp4,video/webm,video/quicktime"
                className="hidden"
                disabled={uploading}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handleUploadFile(f);
                  e.target.value = "";
                }}
              />
              <Button
                type="button"
                variant="secondary"
                disabled={uploading}
                onClick={() => fileInputRef.current?.click()}
              >
                {uploading ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <UploadCloud className="h-4 w-4 text-[var(--accent)]" />
                )}
                {uploading ? "Uploading" : "Upload MP4"}
              </Button>
            </div>

            {videos.length === 0 ? (
              <EmptyState
                title="No videos yet"
                description="Upload an MP4 file to configure watch spots."
              />
            ) : (
              <>
                <WatchSpotCanvas
                  key={baselineFrame?.image_url || selectedVideoId || "empty"}
                  imageUrl={
                    baselineFrame?.image_url ||
                    baselineFrame?.thumbnail_url ||
                    currentVideo?.thumbnail_url
                  }
                  frameLabel={currentVideo?.title || "Reference frame"}
                  watchSpots={watchSpots}
                  draftPolygon={draftPolygon}
                  onDraftChange={setDraftPolygon}
                  selectedSpotId={selectedSpotId}
                  onSelectSpot={setSelectedSpotId}
                />

                <div className="space-y-2 pt-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-[var(--ink-secondary)]">
                      Baseline Frame
                    </span>
                    <span className="hud-text text-[var(--muted)]">
                      {formatSec(baselineSec)} / {formatSec(maxSec)}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={maxSec}
                    value={Math.min(baselineSec, maxSec)}
                    onChange={(e) => setBaselineSec(Number(e.target.value))}
                    className="neu-scrubber w-full"
                  />
                </div>
              </>
            )}
          </Card>

          {feed.length > 0 && (
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="flex items-center justify-between">
                  <span>Activity</span>
                  {running && <Badge variant="default">Running</Badge>}
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="neu-inset max-h-48 space-y-1.5 overflow-y-auto rounded-xl p-3 hud-text text-[11px]">
                  {feed.map((line) => (
                    <div
                      key={line.id}
                      className={cn(
                        "flex items-start gap-2.5",
                        line.kind === "alert"
                          ? "text-[var(--danger)]"
                          : line.kind === "done"
                            ? "text-[var(--success)]"
                            : line.kind === "event"
                              ? "text-[var(--accent)]"
                              : "text-[var(--ink-secondary)]"
                      )}
                    >
                      <span className="shrink-0 text-[var(--muted)]">{line.time}</span>
                      {line.kind === "alert" && (
                        <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      )}
                      {line.kind === "done" && (
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      )}
                      <span className="break-words">{line.text}</span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </div>

        <div className="space-y-5 xl:col-span-4">
          <Card>
            <CardHeader className="pb-4">
              <CardTitle>New Watch Spot</CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSaveSpot} className="space-y-4">
                <div className="space-y-1.5">
                  <Label htmlFor="spot-name">Name</Label>
                  <Input
                    id="spot-name"
                    value={spotName}
                    onChange={(e) => setSpotName(e.target.value)}
                    placeholder="Main gate"
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="spot-intent">Monitoring Intent</Label>
                  <Textarea
                    id="spot-intent"
                    value={monitoringIntent}
                    onChange={(e) => setMonitoringIntent(e.target.value)}
                    rows={3}
                    placeholder="Detect vehicles or loitering after hours"
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="spot-zone">Zone</Label>
                  <Input
                    id="spot-zone"
                    value={zoneId}
                    onChange={(e) => setZoneId(e.target.value)}
                    placeholder="main_gate"
                  />
                </div>

                <div className="flex items-center justify-between py-0.5">
                  <Label htmlFor="spot-restricted" className="cursor-pointer">
                    Restricted
                  </Label>
                  <Switch
                    id="spot-restricted"
                    checked={restricted}
                    onCheckedChange={setRestricted}
                  />
                </div>

                <Button
                  type="submit"
                  variant="secondary"
                  disabled={savingSpot || draftPolygon.length < 3 || !selectedVideoId}
                  className="w-full"
                >
                  {savingSpot ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Plus className="h-4 w-4" />
                  )}
                  Add Spot
                  {draftPolygon.length >= 3 && (
                    <span className="hud-text text-[11px] text-[var(--muted)]">
                      ({draftPolygon.length} pts)
                    </span>
                  )}
                </Button>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
              <CardTitle>Spots</CardTitle>
              <Badge variant="secondary">{watchSpots.length}</Badge>
            </CardHeader>
            <CardContent className="space-y-4">
              {watchSpots.length === 0 ? (
                <p className="text-xs text-[var(--muted)]">No spots added.</p>
              ) : (
                <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
                  {watchSpots.map((spot, idx) => (
                    <div
                      key={spot.id}
                      onClick={() => setSelectedSpotId(spot.id)}
                      className={cn(
                        "neu-raised-sm cursor-pointer rounded-xl p-3 transition",
                        selectedSpotId === spot.id && "ring-1 ring-[var(--accent)]"
                      )}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex min-w-0 items-center gap-2">
                          <span
                            className="h-2 w-2 shrink-0 rounded-full"
                            style={{ backgroundColor: spotColor(idx) }}
                          />
                          <p className="truncate text-xs font-semibold text-[var(--ink)]">
                            {spot.name}
                          </p>
                        </div>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleDeleteSpot(spot.id);
                          }}
                          className="h-6 w-6 rounded-lg text-[var(--muted)] hover:bg-[var(--danger-soft)] hover:text-[var(--danger)]"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                      <p className="mt-1 line-clamp-2 text-[11px] text-[var(--muted)]">
                        {spot.monitoring_intent}
                      </p>
                      <p className="mt-1 hud-text text-[10px] text-[var(--muted)]">
                        {formatSec(spot.baseline_frame_sec)} · {spot.polygon?.length ?? 0} pts
                      </p>
                    </div>
                  ))}
                </div>
              )}

              <Separator />

              <div className="space-y-3">
                <div className="space-y-1.5">
                  <Label htmlFor="analysis-mode">Mode</Label>
                  <Select
                    id="analysis-mode"
                    value={mode}
                    onChange={(e) => setMode(e.target.value as AnalysisMode)}
                  >
                    <option value="hybrid">Hybrid</option>
                    <option value="cv_only">CV Only</option>
                    <option value="ocr_only">OCR Only</option>
                  </Select>
                </div>

                <Button
                  type="button"
                  onClick={handleLaunch}
                  disabled={running || !selectedVideoId}
                  className="w-full"
                >
                  {running ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Play className="h-4 w-4 fill-current" />
                  )}
                  {running ? "Analyzing..." : "Start Analysis"}
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
