"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import Link from "next/link";
import { Menu, X } from "lucide-react";
import { api } from "@/lib/api";
import { subscribePipelineEvents } from "@/lib/sse";
import type {
  HealthStatus,
  PipelineStreamEvent,
  SessionItem,
  VideoItem,
} from "@/lib/types";
import { cn, formatDuration } from "@/lib/utils";
import { Sidebar } from "./Sidebar";
import { AnalystChat } from "./AnalystChat";
import { ErrorBanner } from "./UiPrimitives";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { BrandLogo } from "@/components/ui/brand-logo";

interface LiveToast {
  id: string;
  kind: "alert" | "session" | "info";
  title: string;
  body: string;
  href?: string;
}

interface SocContextValue {
  health: HealthStatus | null;
  backendOnline: boolean;
  sseStatus: "connected" | "connecting" | "offline";
  openAlertCount: number;
  lastEvent: PipelineStreamEvent | null;
  videos: VideoItem[];
  sessions: SessionItem[];
  selectedVideoId: string;
  selectedSessionId: string;
  setActiveVideo: (videoId: string) => void;
  setActiveSession: (sessionId: string) => void;
  reloadCatalog: (preferVideoId?: string, preferSessionId?: string) => Promise<void>;
  refreshHealth: () => Promise<void>;
  openAnalystChat: (opts?: {
    sessionId?: string | null;
    videoId?: string | null;
    prompt?: string | null;
  }) => void;
  pushToast: (toast: Omit<LiveToast, "id">) => void;
}

const SocContext = createContext<SocContextValue>({
  health: null,
  backendOnline: true,
  sseStatus: "connecting",
  openAlertCount: 0,
  lastEvent: null,
  videos: [],
  sessions: [],
  selectedVideoId: "",
  selectedSessionId: "",
  setActiveVideo: () => {},
  setActiveSession: () => {},
  reloadCatalog: async () => {},
  refreshHealth: async () => {},
  openAnalystChat: () => {},
  pushToast: () => {},
});

export function useSoc() {
  return useContext(SocContext);
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [backendOnline, setBackendOnline] = useState(true);
  const [sseStatus, setSseStatus] = useState<"connected" | "connecting" | "offline">("connecting");
  const [openAlertCount, setOpenAlertCount] = useState(0);
  const [lastEvent, setLastEvent] = useState<PipelineStreamEvent | null>(null);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [toasts, setToasts] = useState<LiveToast[]>([]);

  const [videos, setVideos] = useState<VideoItem[]>([]);
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [selectedVideoId, setSelectedVideoId] = useState("");
  const [selectedSessionId, setSelectedSessionId] = useState("");

  const [chatOpen, setChatOpen] = useState(false);
  const [chatSessionId, setChatSessionId] = useState<string | null>(null);
  const [chatVideoId, setChatVideoId] = useState<string | null>(null);
  const [chatPrompt, setChatPrompt] = useState<string | null>(null);

  const pushToast = useCallback((toast: Omit<LiveToast, "id">) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [{ ...toast, id }, ...prev].slice(0, 3));
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 5000);
  }, []);

  const refreshHealth = useCallback(async () => {
    try {
      const h = await api.getHealth();
      setHealth(h);
      setBackendOnline(true);
      try {
        const alerts = await api.getAlerts({ status: "OPEN", limit: 100 });
        setOpenAlertCount(alerts.length);
      } catch {
        if (h.open_alerts !== undefined) setOpenAlertCount(h.open_alerts);
      }
    } catch {
      setBackendOnline(false);
    }
  }, []);

  const reloadCatalog = useCallback(
    async (preferVideoId?: string, preferSessionId?: string) => {
      try {
        const [vList, sList] = await Promise.all([
          api.getVideos().catch(() => []),
          api.getSessions().catch(() => []),
        ]);
        setVideos(vList);
        setSessions(sList);

        if (preferSessionId) {
          const matchS = sList.find((s) => s.id === preferSessionId);
          if (matchS) {
            setSelectedSessionId(matchS.id);
            if (matchS.video_id) setSelectedVideoId(matchS.video_id);
            return;
          }
        }

        if (preferVideoId) {
          setSelectedVideoId(preferVideoId);
          const matchS = sList.find((s) => s.video_id === preferVideoId);
          setSelectedSessionId(matchS ? matchS.id : "");
          return;
        }

        setSelectedVideoId((prevVid) => {
          if (prevVid && vList.some((v) => v.id === prevVid)) return prevVid;
          const defaultVid =
            vList.find((v) => v.id === "wiki_parking_cctv")?.id ||
            [...vList].sort((a, b) => (b.frame_count ?? 0) - (a.frame_count ?? 0))[0]?.id ||
            "";
          const matchS = sList.find((s) => s.video_id === defaultVid) || sList[0];
          if (matchS) setSelectedSessionId(matchS.id);
          return defaultVid;
        });

        setSelectedSessionId((prevSid) => {
          if (prevSid && sList.some((s) => s.id === prevSid)) return prevSid;
          const fallback =
            sList.find((s) => s.video_id === "wiki_parking_cctv") ||
            sList[0];
          return fallback?.id || "";
        });
      } catch {
        return;
      }
    },
    []
  );

  const setActiveVideo = useCallback(
    (videoId: string) => {
      setSelectedVideoId(videoId);
      const match = sessions.find((s) => s.video_id === videoId);
      setSelectedSessionId(match ? match.id : "");
    },
    [sessions]
  );

  const setActiveSession = useCallback(
    (sessionId: string) => {
      setSelectedSessionId(sessionId);
      const match = sessions.find((s) => s.id === sessionId);
      if (match?.video_id) setSelectedVideoId(match.video_id);
    },
    [sessions]
  );

  useEffect(() => {
    refreshHealth();
    reloadCatalog();
    const interval = setInterval(refreshHealth, 25000);
    return () => clearInterval(interval);
  }, [refreshHealth, reloadCatalog]);

  useEffect(() => {
    const unsub = subscribePipelineEvents({
      onStatusChange: setSseStatus,
      onEvent: (evt) => {
        setLastEvent(evt);
        if (evt.event === "alert_raised") {
          setOpenAlertCount((c) => c + 1);
          pushToast({
            kind: "alert",
            title: String(evt.data.title || "Alert"),
            body: String(evt.data.summary || "New alert"),
            href: "/alerts",
          });
        } else if (evt.event === "session_complete") {
          refreshHealth();
          reloadCatalog(undefined, evt.data.session_id ? String(evt.data.session_id) : undefined);
          pushToast({
            kind: "session",
            title: "Analysis complete",
            body: String(evt.data.summary || "Session ready."),
            href: evt.data.session_id ? `/replay?session=${evt.data.session_id}` : "/",
          });
        }
      },
    });
    return unsub;
  }, [pushToast, refreshHealth, reloadCatalog]);

  const openAnalystChat = useCallback(
    (opts?: {
      sessionId?: string | null;
      videoId?: string | null;
      prompt?: string | null;
    }) => {
      setChatSessionId(opts?.sessionId !== undefined ? opts.sessionId : selectedSessionId || null);
      setChatVideoId(opts?.videoId !== undefined ? opts.videoId : selectedVideoId || null);
      setChatPrompt(opts?.prompt ?? null);
      setChatOpen(true);
    },
    [selectedSessionId, selectedVideoId]
  );

  return (
    <SocContext.Provider
      value={{
        health,
        backendOnline,
        sseStatus,
        openAlertCount,
        lastEvent,
        videos,
        sessions,
        selectedVideoId,
        selectedSessionId,
        setActiveVideo,
        setActiveSession,
        reloadCatalog,
        refreshHealth,
        openAnalystChat,
        pushToast,
      }}
    >
      <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--ink)]">
        <Sidebar
          openAlertCount={openAlertCount}
          mobileOpen={mobileNavOpen}
          onCloseMobile={() => setMobileNavOpen(false)}
        />

        <div className="lg:pl-56">
          <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-slate-300/45 bg-[var(--bg-canvas)]/90 px-5 backdrop-blur-md sm:px-8 lg:px-10">
            <div className="flex items-center gap-3">
              <Button
                variant="secondary"
                size="icon"
                onClick={() => setMobileNavOpen(true)}
                className="lg:hidden"
              >
                <Menu className="h-4 w-4" />
              </Button>
              <div className="lg:hidden">
                <BrandLogo size={28} />
              </div>
              <div className="hidden text-xs font-medium uppercase tracking-wider text-[var(--muted)] sm:block">
                Video
              </div>
              <div className="w-56 sm:w-80">
                <Select
                  value={selectedVideoId}
                  onChange={(e) => setActiveVideo(e.target.value)}
                  disabled={videos.length === 0}
                  className="h-9 text-xs"
                >
                  {videos.length === 0 ? (
                    <option value="">No videos</option>
                  ) : (
                    videos.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.title} ({formatDuration(v.duration_sec)})
                      </option>
                    ))
                  )}
                </Select>
              </div>
            </div>

          </header>

          <main>
            <div className="mx-auto max-w-[1380px] px-5 py-6 sm:px-8 lg:px-10 lg:py-8">
              {!backendOnline && (
                <div className="mb-6">
                  <ErrorBanner
                    message="Service unavailable. Unable to reach the API."
                    onRetry={refreshHealth}
                  />
                </div>
              )}
              {children}
            </div>
          </main>
        </div>

        <AnalystChat
          open={chatOpen}
          onClose={() => setChatOpen(false)}
          sessionId={chatSessionId}
          videoId={chatVideoId}
          initialPrompt={chatPrompt}
          variant="drawer"
        />

        {toasts.length > 0 && (
          <div className="fixed bottom-5 right-5 z-50 flex w-80 max-w-[calc(100vw-2.5rem)] flex-col gap-2.5">
            {toasts.map((t) => (
              <div
                key={t.id}
                className={cn(
                  "neu-raised flex items-start justify-between gap-3 rounded-2xl p-3.5",
                  t.kind === "alert"
                    ? "border-rose-500/25"
                    : t.kind === "session"
                      ? "border-emerald-500/25"
                      : "border-blue-500/20"
                )}
              >
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-semibold text-[var(--ink)]">{t.title}</p>
                  <p className="mt-0.5 line-clamp-2 text-[11px] text-[var(--muted)]">
                    {t.body}
                  </p>
                  {t.href && (
                    <Link
                      href={t.href}
                      className="mt-1.5 inline-block text-[11px] font-medium text-[var(--accent)] hover:underline"
                    >
                      Open
                    </Link>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
                  className="rounded-lg p-1 text-[var(--muted)] hover:bg-[var(--surface-inset)] hover:text-[var(--ink)]"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </SocContext.Provider>
  );
}
