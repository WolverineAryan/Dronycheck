"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import { useSoc } from "@/components/AppShell";
import type {
  AlertItem,
  EventItem,
  PipelineMetrics,
  SessionSummary,
  WatchSpot,
} from "@/lib/types";
import { formatClock, formatPct, formatSec } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  AlertStatusBadge,
  EmptyState,
  SectionHeader,
  SeverityBadge,
  SkeletonCard,
  StatCard,
} from "@/components/UiPrimitives";

export default function OverviewPage() {
  const {
    sessions,
    selectedVideoId,
    selectedSessionId,
    lastEvent,
    openAnalystChat,
  } = useSoc();

  const [summary, setSummary] = useState<SessionSummary | null>(null);
  const [metrics, setMetrics] = useState<PipelineMetrics | null>(null);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [events, setEvents] = useState<EventItem[]>([]);
  const [watchSpots, setWatchSpots] = useState<WatchSpot[]>([]);
  const [loading, setLoading] = useState(true);

  const loadSessionData = useCallback(async () => {
    if (!selectedSessionId && !selectedVideoId) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [sumRes, metRes, alList, evList, spList] = await Promise.all([
        selectedSessionId
          ? api.getSessionSummary(selectedSessionId).catch(() => null)
          : Promise.resolve(null),
        selectedSessionId
          ? api.getSessionMetrics(selectedSessionId).catch(() => null)
          : Promise.resolve(null),
        api
          .getAlerts({
            session_id: selectedSessionId || undefined,
            video_id: !selectedSessionId ? selectedVideoId || undefined : undefined,
            limit: 50,
          })
          .catch(() => []),
        api
          .getEvents({
            session_id: selectedSessionId || undefined,
            video_id: !selectedSessionId ? selectedVideoId || undefined : undefined,
            limit: 100,
          })
          .catch(() => []),
        selectedVideoId
          ? api.getWatchSpots(selectedVideoId).catch(() => [])
          : Promise.resolve([]),
      ]);
      setSummary(sumRes);
      setMetrics(metRes);
      setAlerts(alList);
      setEvents(evList);
      setWatchSpots(spList);
    } finally {
      setLoading(false);
    }
  }, [selectedSessionId, selectedVideoId]);

  useEffect(() => {
    loadSessionData();
  }, [loadSessionData]);

  useEffect(() => {
    if (
      lastEvent?.event === "alert_raised" ||
      lastEvent?.event === "session_complete"
    ) {
      loadSessionData();
    }
  }, [lastEvent, loadSessionData]);

  const openAlerts = useMemo(
    () => alerts.filter((a) => a.status === "OPEN"),
    [alerts]
  );

  const activitySeries = useMemo(() => {
    if (events.length === 0) return [];
    const buckets = new Map<
      number,
      { bucket: string; sec: number; events: number }
    >();
    events.forEach((ev) => {
      const b = Math.floor((ev.sec || 0) / 10) * 10;
      const cur = buckets.get(b) || { bucket: formatSec(b), sec: b, events: 0 };
      cur.events += 1;
      buckets.set(b, cur);
    });
    return Array.from(buckets.values()).sort((a, b) => a.sec - b.sec);
  }, [events]);

  const currentSession = sessions.find((s) => s.id === selectedSessionId);
  const summaryLine =
    summary?.one_sentence_summary ||
    currentSession?.one_sentence_summary ||
    currentSession?.summary ||
    "No summary available yet.";

  const replayHref = selectedSessionId
    ? `/replay?session=${selectedSessionId}`
    : "/replay";

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Overview"
        subtitle={summaryLine}
        actions={
          <>
            <Button
              variant="default"
              size="sm"
              onClick={() =>
                openAnalystChat({
                  sessionId: selectedSessionId || null,
                  videoId: selectedVideoId || null,
                })
              }
            >
              Ask Analyst
            </Button>
            <Button variant="secondary" size="sm" asChild>
              <Link href={replayHref}>
                Replay
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </>
        }
      />

      {loading && !summary && events.length === 0 ? (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatCard
            label="Frames"
            value={metrics?.total_frames ?? currentSession?.frame_count ?? 0}
          />
          <StatCard label="Watch Spots" value={watchSpots.length} />
          <StatCard label="Open Alerts" value={openAlerts.length} />
          <StatCard
            label="VLM Saved"
            value={formatPct(metrics?.vlm_saved_pct ?? 0)}
          />
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-8">
          <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
            <CardTitle>Activity</CardTitle>
            <Link
              href="/explorer"
              className="text-xs font-medium text-[var(--accent)] hover:underline"
            >
              Index
            </Link>
          </CardHeader>
          <CardContent>
            {activitySeries.length === 0 ? (
              <div className="flex h-52 items-center justify-center text-xs text-[var(--muted)]">
                No activity recorded.
              </div>
            ) : (
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart
                    data={activitySeries}
                    margin={{ top: 6, right: 10, left: -24, bottom: 0 }}
                  >
                    <defs>
                      <linearGradient id="activityFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#2563EB" stopOpacity={0.22} />
                        <stop offset="95%" stopColor="#2563EB" stopOpacity={0.01} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid
                      strokeDasharray="3 3"
                      stroke="rgba(15, 23, 42, 0.06)"
                      vertical={false}
                    />
                    <XAxis
                      dataKey="bucket"
                      tick={{ fill: "#64748B", fontSize: 10 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fill: "#64748B", fontSize: 10 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#FAFBFD",
                        border: "1px solid rgba(15,23,42,0.08)",
                        borderRadius: "12px",
                        fontSize: "12px",
                        color: "#111827",
                      }}
                    />
                    <Area
                      type="monotone"
                      dataKey="events"
                      stroke="#2563EB"
                      strokeWidth={2}
                      fillOpacity={1}
                      fill="url(#activityFill)"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-4">
          <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
            <CardTitle>Alerts</CardTitle>
            <Link
              href="/alerts"
              className="text-xs font-medium text-[var(--accent)] hover:underline"
            >
              View all
            </Link>
          </CardHeader>
          <CardContent>
            {alerts.length === 0 ? (
              <p className="py-12 text-center text-xs text-[var(--muted)]">
                No alerts.
              </p>
            ) : (
              <div className="space-y-2.5">
                {alerts.slice(0, 4).map((a) => (
                  <Link
                    key={a.id}
                    href={`/replay?session=${a.session_id || selectedSessionId}&sec=${Math.floor(a.sec || 0)}`}
                    className="neu-raised-sm block rounded-xl p-3 transition hover:-translate-y-0.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5">
                        <SeverityBadge severity={a.severity} />
                        <AlertStatusBadge status={a.status} />
                      </div>
                      <span className="hud-text text-[10px] text-[var(--muted)]">
                        {formatSec(a.sec)}
                      </span>
                    </div>
                    <p className="mt-2 truncate text-xs font-semibold text-[var(--ink)]">
                      {a.title}
                    </p>
                  </Link>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="flex-row items-center justify-between space-y-0 pb-2">
          <CardTitle>Recent Events</CardTitle>
          <span className="hud-text text-xs text-[var(--muted)]">
            {Math.min(8, events.length)} / {events.length}
          </span>
        </CardHeader>
        <CardContent className="px-0 pb-2">
          {events.length === 0 ? (
            <div className="px-6 pb-4">
              <EmptyState
                title="No events"
                description="Run analysis in Studio to populate events."
              />
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="pl-6">Time</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Spot</TableHead>
                  <TableHead>Summary</TableHead>
                  <TableHead className="w-12 pr-6 text-right" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {events.slice(0, 8).map((ev) => (
                  <TableRow key={ev.id}>
                    <TableCell className="pl-6 hud-text text-xs font-medium text-[var(--ink)]">
                      {ev.timestamp ? formatClock(ev.timestamp) : formatSec(ev.sec)}
                    </TableCell>
                    <TableCell className="text-xs font-medium text-[var(--ink-secondary)]">
                      {ev.event_type}
                    </TableCell>
                    <TableCell className="text-xs text-[var(--ink-secondary)]">
                      {ev.spot_name || "-"}
                    </TableCell>
                    <TableCell className="max-w-md truncate text-xs text-[var(--muted)]">
                      {ev.summary}
                    </TableCell>
                    <TableCell className="pr-6 text-right">
                      <Link
                        href={`/replay?session=${ev.session_id || selectedSessionId}&sec=${Math.floor(ev.sec || 0)}`}
                        className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-[var(--accent)] hover:bg-[var(--accent-soft)]"
                      >
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
