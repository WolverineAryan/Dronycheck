"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ChevronLeft,
  ChevronRight,
  RotateCcw,
  ScanText,
  Search,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import { useSoc } from "@/components/AppShell";
import { FrameVisual } from "@/components/FrameVisual";
import {
  EmptyState,
  SectionHeader,
  SkeletonCard,
  SpotStatusBadge,
} from "@/components/UiPrimitives";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import type { FrameItem, SessionItem, VideoItem, WatchSpot } from "@/lib/types";
import { formatClock, formatSec } from "@/lib/utils";

const OBJECT_PRESETS = ["all", "person", "vehicle", "truck", "car", "van", "package"];
const PAGE_SIZE = 24;

function ExplorerContent() {
  const searchParams = useSearchParams();
  const { selectedVideoId, selectedSessionId } = useSoc();
  const [watchSpots, setWatchSpots] = useState<WatchSpot[]>([]);

  const [spotId, setSpotId] = useState(searchParams.get("spot") || "");
  const [objectClass, setObjectClass] = useState("all");
  const [ocrQ, setOcrQ] = useState("");
  const [semanticQ, setSemanticQ] = useState(searchParams.get("q") || "");
  const [startSec, setStartSec] = useState("");
  const [endSec, setEndSec] = useState("");
  const [offset, setOffset] = useState(0);

  const [frames, setFrames] = useState<FrameItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setSpotId("");
    setOffset(0);
    if (!selectedVideoId) {
      setWatchSpots([]);
      return;
    }
    api
      .getWatchSpots(selectedVideoId)
      .then(setWatchSpots)
      .catch(() => setWatchSpots([]));
  }, [selectedVideoId]);

  const fetchFrames = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getFrames({
        session_id: selectedSessionId || undefined,
        video_id: !selectedSessionId ? selectedVideoId || undefined : undefined,
        spot_id: spotId || undefined,
        object_class: objectClass !== "all" ? objectClass : undefined,
        ocr_q: ocrQ.trim() || undefined,
        q: semanticQ.trim() || undefined,
        start_sec: startSec !== "" ? Number(startSec) : undefined,
        end_sec: endSec !== "" ? Number(endSec) : undefined,
        limit: PAGE_SIZE,
        offset,
      });
      setFrames(res.items);
      setTotal(res.total);
    } catch {
      setFrames([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }, [selectedSessionId, selectedVideoId, spotId, objectClass, ocrQ, semanticQ, startSec, endSec, offset]);

  useEffect(() => {
    const timer = setTimeout(fetchFrames, 180);
    return () => clearTimeout(timer);
  }, [fetchFrames]);

  const resetFilters = () => {
    setSpotId("");
    setObjectClass("all");
    setOcrQ("");
    setSemanticQ("");
    setStartSec("");
    setEndSec("");
    setOffset(0);
  };

  const histogram = useMemo(() => {
    if (frames.length === 0) return [];
    const maxS = Math.max(...frames.map((f) => f.sec || 0), 10);
    const bucketSize = Math.max(1, Math.ceil(maxS / 12));
    const map = new Map<number, { label: string; sec: number; frames: number }>();
    frames.forEach((f) => {
      const b = Math.floor((f.sec || 0) / bucketSize) * bucketSize;
      const entry = map.get(b) || { label: formatSec(b), sec: b, frames: 0 };
      entry.frames += 1;
      map.set(b, entry);
    });
    return Array.from(map.values()).sort((a, b) => a.sec - b.sec);
  }, [frames]);

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Index"
        subtitle="Search indexed frames by description, OCR text, spot, or time."
        actions={
          <Button variant="secondary" onClick={resetFilters}>
            <RotateCcw className="h-3.5 w-3.5" />
            Reset
          </Button>
        }
      />

      <Card className="p-5 space-y-4">
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
          <div className="relative lg:col-span-5">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--muted)]" />
            <Input
              value={semanticQ}
              onChange={(e) => {
                setSemanticQ(e.target.value);
                setOffset(0);
              }}
              placeholder="Query (e.g. truck entering gate)"
              className="pl-10"
            />
          </div>

          <div className="relative lg:col-span-3">
            <ScanText className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--muted)]" />
            <Input
              value={ocrQ}
              onChange={(e) => {
                setOcrQ(e.target.value);
                setOffset(0);
              }}
              placeholder="OCR keyword"
              className="pl-10"
            />
          </div>

          <div className="lg:col-span-2">
            <Input
              type="number"
              min={0}
              value={startSec}
              onChange={(e) => {
                setStartSec(e.target.value);
                setOffset(0);
              }}
              placeholder="Start sec"
              className="hud-text"
            />
          </div>

          <div className="lg:col-span-2">
            <Input
              type="number"
              min={0}
              value={endSec}
              onChange={(e) => {
                setEndSec(e.target.value);
                setOffset(0);
              }}
              placeholder="End sec"
              className="hud-text"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Select
            value={spotId}
            onChange={(e) => {
              setSpotId(e.target.value);
              setOffset(0);
            }}
            disabled={watchSpots.length === 0}
          >
            <option value="">All Spots</option>
            {watchSpots.map((sp) => (
              <option key={sp.id} value={sp.id}>
                {sp.name}
              </option>
            ))}
          </Select>

          <Select
            value={objectClass}
            onChange={(e) => {
              setObjectClass(e.target.value);
              setOffset(0);
            }}
            className="capitalize"
          >
            {OBJECT_PRESETS.map((cls) => (
              <option key={cls} value={cls} className="capitalize">
                {cls === "all" ? "All Classes" : cls}
              </option>
            ))}
          </Select>
        </div>

        <div className="flex items-center justify-end">
          <span className="hud-text text-xs text-[var(--muted)]">
            {total} results
          </span>
        </div>
      </Card>

      {histogram.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle>Distribution</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="h-32 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={histogram}>
                  <CartesianGrid
                    strokeDasharray="3 3"
                    vertical={false}
                    stroke="rgba(15, 23, 42, 0.06)"
                  />
                  <XAxis
                    dataKey="label"
                    stroke="#64748B"
                    fontSize={10}
                    tickLine={false}
                    axisLine={false}
                  />
                  <YAxis
                    stroke="#64748B"
                    fontSize={10}
                    tickLine={false}
                    axisLine={false}
                    allowDecimals={false}
                  />
                  <Tooltip
                    cursor={{ fill: "rgba(37, 99, 235, 0.06)" }}
                    contentStyle={{
                      backgroundColor: "#FAFBFD",
                      borderColor: "rgba(15, 23, 42, 0.08)",
                      borderRadius: "12px",
                      fontSize: "12px",
                      color: "#111827",
                      boxShadow: "4px 6px 14px rgba(148, 163, 184, 0.25)",
                    }}
                  />
                  <Bar dataKey="frames" name="Frames" fill="#2563EB" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      )}

      {loading ? (
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <SkeletonCard key={i} className="h-56" />
          ))}
        </div>
      ) : frames.length === 0 ? (
        <EmptyState
          icon={Search}
          title="No matching frames"
          description="Adjust filters or try another query."
        />
      ) : (
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {frames.map((frame) => {
            const topSpot =
              frame.spot_states?.find((s) => s.status !== "EMPTY") ||
              frame.spot_states?.[0];
            return (
              <Link
                key={frame.id}
                href={`/replay?session=${frame.session_id || selectedSessionId}&sec=${Math.floor(frame.sec)}`}
                className="group block"
              >
                <Card className="flex h-full flex-col overflow-hidden transition-transform duration-150 group-hover:-translate-y-0.5">
                  <div className="relative">
                    <FrameVisual
                      frame={frame}
                      showSpots={false}
                      showDetections={true}
                      compact={true}
                      className="rounded-b-none rounded-t-2xl"
                    />
                    <span className="absolute left-2.5 top-2.5 rounded-md bg-white/90 px-2 py-0.5 hud-text text-[10px] font-semibold text-[var(--ink)] shadow-sm backdrop-blur-sm">
                      {formatSec(frame.sec)} · #{frame.frame_index}
                    </span>
                    {frame.similarity_score !== null &&
                      frame.similarity_score !== undefined && (
                        <Badge
                          variant="default"
                          className="absolute right-2.5 top-2.5 bg-white/92 backdrop-blur-sm"
                        >
                          {(frame.similarity_score * 100).toFixed(0)}%
                        </Badge>
                      )}
                  </div>

                  <div className="flex flex-1 flex-col gap-2 p-4">
                    <div className="flex items-center justify-between gap-2 text-[10px]">
                      <span className="hud-text text-[var(--muted)]">
                        {formatClock(frame.timestamp)} · {frame.zone_id || "—"}
                      </span>
                      {topSpot && <SpotStatusBadge status={topSpot.status} />}
                    </div>

                    <p className="line-clamp-2 text-xs leading-snug text-[var(--ink)]">
                      {frame.caption || "Indexed frame"}
                    </p>

                    {frame.ocr_text && (
                      <p className="truncate hud-text text-[10px] text-[var(--accent)]">
                        {frame.ocr_text}
                      </p>
                    )}

                    <div className="mt-auto flex items-center justify-between pt-2 text-[11px] text-[var(--muted)]">
                      <span className="hud-text">
                        {frame.detections?.length ?? 0} obj · {frame.ocr_hits?.length ?? 0} ocr
                      </span>
                      <span className="font-medium text-[var(--accent)] opacity-80 group-hover:opacity-100">
                        Replay
                      </span>
                    </div>
                  </div>
                </Card>
              </Link>
            );
          })}
        </div>
      )}

      {total > PAGE_SIZE && (
        <div className="neu-raised flex items-center justify-between rounded-2xl px-5 py-3 text-xs">
          <span className="hud-text text-[var(--muted)]">
            {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={offset === 0}
              onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Prev
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={offset + PAGE_SIZE >= total}
              onClick={() => setOffset((o) => o + PAGE_SIZE)}
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function ExplorerPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-5">
          <SkeletonCard className="h-28" />
          <SkeletonCard className="h-80" />
        </div>
      }
    >
      <ExplorerContent />
    </Suspense>
  );
}
