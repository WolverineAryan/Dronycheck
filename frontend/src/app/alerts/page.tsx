"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Eye,
  Layers,
  RotateCcw,
  ScanText,
  Search,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { api } from "@/lib/api";
import { useSoc } from "@/components/AppShell";
import type { AlertItem, AlertStatus } from "@/lib/types";
import {
  formatClock,
  formatDateTime,
  formatSec,
  mediaUrl,
} from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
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
} from "@/components/UiPrimitives";

export default function AlertsPage() {
  const {
    pushToast,
    refreshHealth,
    lastEvent,
    selectedVideoId,
    selectedSessionId,
  } = useSoc();
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [updatingId, setUpdatingId] = useState<string | null>(null);

  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [spotFilter, setSpotFilter] = useState("ALL");
  const [searchQ, setSearchQ] = useState("");

  const loadAlerts = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.getAlerts({
        session_id: selectedSessionId || undefined,
        video_id: !selectedSessionId ? selectedVideoId || undefined : undefined,
        limit: 200,
      });
      setAlerts(list);
      setExpandedId(list.length > 0 ? list[0].id : null);
    } finally {
      setLoading(false);
    }
  }, [selectedSessionId, selectedVideoId]);

  useEffect(() => {
    loadAlerts();
  }, [loadAlerts]);

  useEffect(() => {
    if (lastEvent?.event === "alert_raised") {
      loadAlerts();
    }
  }, [lastEvent, loadAlerts]);

  const spotOptions = useMemo(() => {
    const s = new Set<string>();
    alerts.forEach((a) => {
      if (a.spot_name) s.add(a.spot_name);
    });
    return Array.from(s).sort();
  }, [alerts]);

  const filtered = useMemo(() => {
    const q = searchQ.trim().toLowerCase();
    return alerts.filter((a) => {
      if (severityFilter !== "ALL" && a.severity !== severityFilter)
        return false;
      if (statusFilter !== "ALL" && a.status !== statusFilter) return false;
      if (spotFilter !== "ALL" && a.spot_name !== spotFilter) return false;
      if (q) {
        const hay =
          `${a.title} ${a.summary} ${a.spot_name || ""} ${a.rule_name || ""} ${(a.ocr_evidence || []).join(" ")}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [alerts, severityFilter, statusFilter, spotFilter, searchQ]);

  const handleStatusChange = async (
    alertId: string,
    nextStatus: AlertStatus
  ) => {
    setUpdatingId(alertId);
    try {
      const updated = await api.updateAlert(alertId, nextStatus);
      setAlerts((prev) =>
        prev.map((a) =>
          a.id === alertId ? { ...a, ...updated, status: nextStatus } : a
        )
      );
      await refreshHealth();
      pushToast({
        kind: nextStatus === "RESOLVED" ? "session" : "info",
        title: `Alert ${nextStatus.toLowerCase()}`,
        body: updated.title || alertId,
      });
    } catch (err) {
      pushToast({
        kind: "alert",
        title: "Update failed",
        body: (err as Error).message,
      });
    } finally {
      setUpdatingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Alerts"
        actions={
          <Button asChild variant="secondary">
            <Link href="/rules">
              Rules
              <ArrowRight className="h-4 w-4" />
            </Link>
          </Button>
        }
      />

      <Card className="p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--muted)]" />
            <Input
              value={searchQ}
              onChange={(e) => setSearchQ(e.target.value)}
              placeholder="Search alerts or OCR text"
              className="pl-10"
            />
          </div>
          <div className="flex flex-wrap items-center gap-3 lg:flex-nowrap">
            <div className="min-w-[150px] flex-1 shrink-0 lg:flex-none">
              <Select
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                className="whitespace-nowrap"
              >
                <option value="ALL">Severity: All</option>
                <option value="CRITICAL">Critical</option>
                <option value="HIGH">High</option>
                <option value="MEDIUM">Medium</option>
                <option value="LOW">Low</option>
                <option value="INFO">Info</option>
              </Select>
            </div>
            <div className="min-w-[156px] flex-1 shrink-0 lg:flex-none">
              <Select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="whitespace-nowrap"
              >
                <option value="ALL">Status: All</option>
                <option value="OPEN">Open</option>
                <option value="ACKNOWLEDGED">Acknowledged</option>
                <option value="RESOLVED">Resolved</option>
              </Select>
            </div>
            <div className="min-w-[156px] flex-1 shrink-0 lg:flex-none">
              <Select
                value={spotFilter}
                onChange={(e) => setSpotFilter(e.target.value)}
                className="whitespace-nowrap"
              >
                <option value="ALL">Spot: All</option>
                {spotOptions.map((sp) => (
                  <option key={sp} value={sp}>
                    {sp}
                  </option>
                ))}
              </Select>
            </div>
          </div>
        </div>
      </Card>

      {loading ? (
        <Card className="space-y-3 p-5">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </Card>
      ) : filtered.length === 0 ? (
        <EmptyState icon={ShieldAlert} title="No matching alerts" />
      ) : (
        <Card className="overflow-hidden">
          <CardContent className="overflow-x-auto p-0">
            <Table className="table-auto">
              <TableHeader>
                <TableRow>
                  <TableHead className="px-3 whitespace-nowrap">Severity</TableHead>
                  <TableHead className="px-3 whitespace-nowrap">Status</TableHead>
                  <TableHead className="px-3">Alert</TableHead>
                  <TableHead className="px-3 whitespace-nowrap">Spot</TableHead>
                  <TableHead className="px-3 whitespace-nowrap">Time</TableHead>
                  <TableHead className="px-3 whitespace-nowrap text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filtered.map((a) => {
                  const isOpen = expandedId === a.id;
                  const thumbUrl = mediaUrl(
                    a.current_crop_url || a.frame_image_url
                  );
                  const baseUrl = mediaUrl(a.baseline_crop_url);

                  return (
                    <React.Fragment key={a.id}>
                      <TableRow
                        className="cursor-pointer"
                        data-state={isOpen ? "selected" : undefined}
                        onClick={() =>
                          setExpandedId((prev) => (prev === a.id ? null : a.id))
                        }
                      >
                        <TableCell className="px-3 whitespace-nowrap">
                          <SeverityBadge severity={a.severity} />
                        </TableCell>
                        <TableCell className="px-3 whitespace-nowrap">
                          <AlertStatusBadge status={a.status} />
                        </TableCell>
                        <TableCell className="max-w-[260px] px-3">
                          <div className="truncate font-medium text-[var(--ink)]">
                            {a.title}
                          </div>
                          <div className="truncate text-[11px] text-[var(--muted)]">
                            {a.summary}
                          </div>
                        </TableCell>
                        <TableCell className="max-w-[140px] truncate px-3 whitespace-nowrap text-[var(--ink-secondary)]">
                          {a.spot_name || "—"}
                        </TableCell>
                        <TableCell className="hud-text px-3 whitespace-nowrap text-[var(--muted)]">
                          {formatClock(a.timestamp)}
                        </TableCell>
                        <TableCell
                          className="px-3 whitespace-nowrap text-right"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <div className="flex items-center justify-end gap-1.5 whitespace-nowrap">
                            {a.status === "OPEN" && (
                              <Button
                                variant="outline"
                                size="sm"
                                className="h-8 shrink-0 whitespace-nowrap px-2.5 text-xs"
                                disabled={updatingId === a.id}
                                onClick={() =>
                                  handleStatusChange(a.id, "ACKNOWLEDGED")
                                }
                              >
                                Acknowledge
                              </Button>
                            )}
                            {a.status !== "RESOLVED" ? (
                              <Button
                                size="sm"
                                className="h-8 shrink-0 whitespace-nowrap px-2.5 text-xs"
                                disabled={updatingId === a.id}
                                onClick={() =>
                                  handleStatusChange(a.id, "RESOLVED")
                                }
                              >
                                Resolve
                              </Button>
                            ) : (
                              <Button
                                variant="outline"
                                size="sm"
                                className="h-8 shrink-0 whitespace-nowrap px-2.5 text-xs"
                                disabled={updatingId === a.id}
                                onClick={() => handleStatusChange(a.id, "OPEN")}
                              >
                                <RotateCcw className="h-3.5 w-3.5" />
                                Reopen
                              </Button>
                            )}
                            <Button
                              variant="ghost"
                              size="icon"
                              className="h-8 w-8 shrink-0"
                              onClick={() =>
                                setExpandedId((prev) =>
                                  prev === a.id ? null : a.id
                                )
                              }
                              aria-label={isOpen ? "Collapse" : "Expand"}
                            >
                              {isOpen ? (
                                <ChevronUp className="h-4 w-4" />
                              ) : (
                                <ChevronDown className="h-4 w-4" />
                              )}
                            </Button>
                          </div>
                        </TableCell>
                      </TableRow>

                      {isOpen && (
                        <TableRow className="bg-[var(--surface-elevated)] hover:bg-[var(--surface-elevated)]">
                          <TableCell colSpan={6} className="p-4">
                            <div className="grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-12">
                              <div className="grid min-w-0 grid-cols-2 gap-3 lg:col-span-5">
                                {[
                                  { label: "Baseline", src: baseUrl },
                                  { label: "Evidence", src: thumbUrl },
                                ].map((item) => (
                                  <div
                                    key={item.label}
                                    className="space-y-1.5"
                                  >
                                    <div className="text-[11px] font-medium uppercase tracking-wider text-[var(--muted)]">
                                      {item.label}
                                    </div>
                                    <div className="neu-inset flex aspect-video items-center justify-center overflow-hidden rounded-xl">
                                      {item.src ? (
                                        <img
                                          src={item.src}
                                          alt={item.label}
                                          className="h-full w-full object-cover"
                                        />
                                      ) : (
                                        <Layers className="h-5 w-5 text-[var(--muted)]/50" />
                                      )}
                                    </div>
                                  </div>
                                ))}
                              </div>

                              <div className="min-w-0 space-y-3 lg:col-span-7">
                                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                                  <div className="neu-inset rounded-xl p-3.5">
                                    <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
                                      Reasoning
                                    </div>
                                    <p className="mt-1.5 text-xs leading-relaxed text-[var(--ink-secondary)]">
                                      {a.vlm_reasoning || a.summary}
                                    </p>
                                  </div>
                                  <div className="neu-inset rounded-xl p-3.5">
                                    <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
                                      Action
                                    </div>
                                    <p className="mt-1.5 text-xs leading-relaxed text-[var(--ink-secondary)]">
                                      {a.recommended_action ||
                                        "Inspect sector and confirm event."}
                                    </p>
                                  </div>
                                </div>

                                {a.ocr_evidence &&
                                  a.ocr_evidence.length > 0 && (
                                    <div className="space-y-1.5">
                                      <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
                                        <ScanText className="h-3.5 w-3.5" />
                                        OCR Text
                                      </div>
                                      <div className="flex flex-wrap gap-1.5">
                                        {a.ocr_evidence.map((tok, i) => (
                                          <Badge
                                            key={i}
                                            variant="secondary"
                                            className="hud-text"
                                          >
                                            {tok}
                                          </Badge>
                                        ))}
                                      </div>
                                    </div>
                                  )}

                                <Separator />

                                <div className="flex flex-wrap items-center justify-between gap-3">
                                  <div className="flex flex-wrap items-center gap-2 text-[11px] text-[var(--muted)]">
                                    <span>
                                      {formatDateTime(
                                        a.timestamp || a.created_at
                                      )}
                                    </span>
                                    {a.sec !== null && a.sec !== undefined && (
                                      <span className="hud-text">
                                        t={formatSec(a.sec)}
                                      </span>
                                    )}
                                    {a.rule_name && (
                                      <Badge variant="outline">
                                        {a.rule_name}
                                      </Badge>
                                    )}
                                  </div>

                                  <div className="flex items-center gap-2">
                                    {a.status !== "ACKNOWLEDGED" &&
                                      a.status !== "RESOLVED" && (
                                        <Button
                                          variant="outline"
                                          size="sm"
                                          disabled={updatingId === a.id}
                                          onClick={() =>
                                            handleStatusChange(
                                              a.id,
                                              "ACKNOWLEDGED"
                                            )
                                          }
                                        >
                                          <Eye className="h-3.5 w-3.5" />
                                          Acknowledge
                                        </Button>
                                      )}
                                    {a.session_id && (
                                      <Button
                                        asChild
                                        variant="secondary"
                                        size="sm"
                                      >
                                        <Link
                                          href={`/replay?session=${a.session_id}&sec=${Math.floor(a.sec || 0)}`}
                                        >
                                          Replay
                                          <ExternalLink className="h-3.5 w-3.5" />
                                        </Link>
                                      </Button>
                                    )}
                                  </div>
                                </div>
                              </div>
                            </div>
                          </TableCell>
                        </TableRow>
                      )}
                    </React.Fragment>
                  );
                })}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
