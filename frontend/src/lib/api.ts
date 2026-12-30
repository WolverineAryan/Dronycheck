import type {
  AlertItem,
  AlertRule,
  AlertRuleCreate,
  AlertRuleUpdate,
  AlertStatus,
  AnalysisMode,
  BenchmarkRow,
  EventItem,
  FrameItem,
  FrameQueryParams,
  HealthStatus,
  PipelineMetrics,
  SessionItem,
  SessionSummary,
  TrackItem,
  VideoItem,
  WatchSpot,
  WatchSpotCreate,
  WatchSpotUpdate,
} from "./types";
import { API_BASE_URL, safeArray } from "./utils";

export class ApiError extends Error {
  status: number;
  detail: string;
  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}/api/v1${path}`;
  const isFormData = init?.body instanceof FormData;
  const headers: HeadersInit = isFormData
    ? { ...(init?.headers || {}) }
    : { "Content-Type": "application/json", ...(init?.headers || {}) };

  const res = await fetch(url, {
    ...init,
    headers,
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body?.detail || body?.message || JSON.stringify(body);
    } catch {
      const text = await res.text().catch(() => "");
      if (text) detail = text.slice(0, 200);
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  });
  const str = sp.toString();
  return str ? `?${str}` : "";
}

// Normalizers for minor schema variance between backend versions
function normVideo(raw: Record<string, unknown>): VideoItem {
  const id = String(raw.id ?? raw.video_id ?? "");
  return {
    id,
    video_id: id,
    title: String(raw.title ?? raw.name ?? id),
    filename: (raw.filename as string) ?? (raw.file_path as string) ?? null,
    source: (raw.source as string) ?? null,
    license: (raw.license as string) ?? null,
    duration_sec: Number(raw.duration_sec ?? raw.duration ?? 0),
    fps: raw.fps !== undefined ? Number(raw.fps) : 1,
    width: raw.width !== undefined ? Number(raw.width) : undefined,
    height: raw.height !== undefined ? Number(raw.height) : undefined,
    frame_count: Number(raw.frame_count ?? raw.total_frames ?? 0),
    status: (raw.status as string) ?? "ready",
    is_synthetic: Boolean(raw.is_synthetic ?? false),
    thumbnail_url: (raw.thumbnail_url as string) ?? null,
    created_at: (raw.created_at as string) ?? undefined,
    monitoring_intent: (raw.monitoring_intent as string) ?? null,
    watch_spot_count: raw.watch_spot_count !== undefined ? Number(raw.watch_spot_count) : undefined,
    notes: (raw.notes as string) ?? null,
  };
}

function normFrame(raw: Record<string, unknown>): FrameItem {
  const meta = (raw.metadata_json as Record<string, unknown>) || {};
  const ocrHits = Array.isArray(raw.ocr_hits)
    ? raw.ocr_hits
    : Array.isArray(raw.ocr_hits_json)
      ? raw.ocr_hits_json
      : [];
  const detections = Array.isArray(raw.detections)
    ? raw.detections
    : Array.isArray(raw.detections_json)
      ? raw.detections_json
      : [];
  const spotStates = Array.isArray(raw.spot_states)
    ? raw.spot_states
    : Array.isArray(raw.spot_states_json)
      ? raw.spot_states_json
      : [];
  const telemetry =
    (raw.telemetry as FrameItem["telemetry"]) ||
    (raw.telemetry_json as FrameItem["telemetry"]) || {
      sec: Number(raw.sec ?? 0),
      timestamp: (raw.timestamp as string) ?? null,
      lat: raw.lat !== undefined ? Number(raw.lat) : null,
      lon: raw.lon !== undefined ? Number(raw.lon) : null,
      altitude_m: raw.altitude_m !== undefined ? Number(raw.altitude_m) : null,
      heading_deg: raw.heading_deg !== undefined ? Number(raw.heading_deg) : null,
      battery_pct: raw.battery_pct !== undefined ? Number(raw.battery_pct) : null,
      zone_id: (raw.zone_id as string) ?? null,
    };

  return {
    id: String(raw.id ?? raw.frame_id ?? `${raw.video_id ?? "v"}-${raw.frame_idx ?? raw.frame_index ?? raw.sec ?? 0}`),
    session_id: (raw.session_id as string) ?? null,
    video_id: String(raw.video_id ?? ""),
    frame_index: Number(raw.frame_idx ?? raw.frame_index ?? raw.idx ?? raw.sec ?? 0),
    sec: Number(raw.sec ?? raw.timestamp_sec ?? raw.frame_idx ?? raw.frame_index ?? 0),
    timestamp:
      (raw.clock_time as string) ??
      (raw.timestamp_iso as string) ??
      (raw.timestamp as string) ??
      (raw.wall_time as string) ??
      telemetry?.timestamp ??
      null,
    image_url: (raw.image_url as string) ?? (raw.frame_url as string) ?? (raw.path as string) ?? null,
    thumbnail_url: (raw.thumbnail_url as string) ?? (raw.thumb_url as string) ?? null,
    caption: (raw.caption as string) ?? (raw.summary as string) ?? (meta.caption as string) ?? null,
    zone_id: (raw.zone_id as string) ?? telemetry?.zone_id ?? null,
    telemetry,
    ocr_text: (raw.ocr_text as string) ?? null,
    ocr_hits: ocrHits as FrameItem["ocr_hits"],
    detections: detections as FrameItem["detections"],
    spot_states: (spotStates as Array<Record<string, unknown>>).map((s) => ({
      ...(s as unknown as FrameItem["spot_states"][number]),
      diff_crop_url: (s.diff_image_url as string) ?? (s.diff_crop_url as string) ?? null,
    })),
    vlm_invoked: Boolean(raw.vlm_called ?? raw.vlm_invoked ?? raw.vlm_used ?? false),
    vlm_reason: (raw.trigger_reason as string) ?? (raw.vlm_reason as string) ?? null,
    tags: Array.isArray(raw.tags) ? (raw.tags as string[]) : [],
    similarity_score:
      raw.similarity_score !== undefined && raw.similarity_score !== null
        ? Number(raw.similarity_score)
        : raw.score !== undefined && raw.score !== null
          ? Number(raw.score)
          : null,
  };
}

function normAlert(raw: Record<string, unknown>): AlertItem {
  const ev =
    raw.evidence_json && typeof raw.evidence_json === "object"
      ? (raw.evidence_json as Record<string, unknown>)
      : {};
  const ocrEv = raw.ocr_evidence ?? ev.ocr_evidence ?? ev.ocr_hits;
  return {
    id: String(raw.id ?? raw.alert_id ?? ""),
    session_id: (raw.session_id as string) ?? null,
    video_id: String(raw.video_id ?? ""),
    rule_id: (raw.rule_id as string) ?? null,
    rule_name: (raw.rule_name as string) ?? null,
    severity: (String(raw.severity ?? "INFO").toUpperCase() as AlertItem["severity"]),
    status: (String(raw.status ?? "OPEN").toUpperCase() as AlertStatus),
    title: String(raw.title ?? raw.rule_name ?? "Security Alert"),
    summary: String(raw.summary ?? raw.message ?? ""),
    recommended_action: (raw.recommended_action as string) ?? null,
    vlm_reasoning:
      (raw.vlm_reasoning as string) ??
      (ev.vlm_reasoning as string) ??
      (raw.reasoning as string) ??
      null,
    spot_id: (raw.spot_id as string) ?? null,
    spot_name: (raw.spot_name as string) ?? null,
    zone_id: (raw.zone_id as string) ?? null,
    frame_id: (raw.frame_id as string) ?? null,
    frame_index:
      raw.frame_idx !== undefined && raw.frame_idx !== null
        ? Number(raw.frame_idx)
        : raw.frame_index !== undefined && raw.frame_index !== null
          ? Number(raw.frame_index)
          : null,
    sec: raw.sec !== undefined && raw.sec !== null ? Number(raw.sec) : null,
    timestamp: (raw.timestamp_iso as string) ?? (raw.timestamp as string) ?? null,
    ocr_evidence: Array.isArray(ocrEv)
      ? ocrEv.map((x) => (typeof x === "string" ? x : String((x as Record<string, unknown>)?.text ?? x)))
      : typeof ocrEv === "string" && ocrEv
        ? [ocrEv]
        : [],
    object_labels: Array.isArray(raw.object_labels)
      ? (raw.object_labels as string[])
      : Array.isArray(ev.object_labels)
        ? (ev.object_labels as string[])
        : [],
    baseline_crop_url: (raw.baseline_crop_url as string) ?? (ev.baseline_crop_url as string) ?? null,
    current_crop_url:
      (raw.current_crop_url as string) ??
      (ev.current_crop_url as string) ??
      (raw.evidence_crop_url as string) ??
      null,
    frame_image_url:
      (raw.frame_image_url as string) ??
      (ev.frame_image_url as string) ??
      (raw.image_url as string) ??
      null,
    notification_payload:
      raw.notification_payload && typeof raw.notification_payload === "object"
        ? (raw.notification_payload as Record<string, unknown>)
        : null,
    created_at: (raw.created_at as string) ?? undefined,
    updated_at: (raw.updated_at as string) ?? undefined,
  };
}

function normRule(raw: Record<string, unknown>): AlertRule {
  const zones = Array.isArray(raw.zone_ids) ? (raw.zone_ids as string[]) : [];
  const spots = Array.isArray(raw.spot_names) ? (raw.spot_names as string[]) : [];
  const channels = Array.isArray(raw.notification_channels)
    ? (raw.notification_channels as string[])
    : Array.isArray(raw.notify_channels)
      ? (raw.notify_channels as string[])
      : [];
  return {
    id: String(raw.id ?? ""),
    name: String(raw.name ?? ""),
    description: (raw.description as string) ?? "",
    enabled: Boolean(raw.enabled ?? true),
    severity: (String(raw.severity ?? "HIGH").toUpperCase() as AlertRule["severity"]),
    zone_id: (raw.zone_id as string) ?? zones[0] ?? null,
    spot_id: (raw.spot_id as string) ?? spots[0] ?? null,
    spot_name: (raw.spot_name as string) ?? spots[0] ?? null,
    object_classes: Array.isArray(raw.object_classes) ? (raw.object_classes as string[]) : [],
    time_window_start: (raw.time_window_start as string) ?? null,
    time_window_end: (raw.time_window_end as string) ?? null,
    min_dwell_sec: raw.min_dwell_sec !== undefined && raw.min_dwell_sec !== null ? Number(raw.min_dwell_sec) : null,
    min_repeats: raw.min_repeats !== undefined && raw.min_repeats !== null ? Number(raw.min_repeats) : null,
    extra_object_flag: Boolean(raw.extra_object_flag ?? false),
    ocr_keywords: Array.isArray(raw.ocr_keywords) ? (raw.ocr_keywords as string[]) : [],
    notify_channels: channels,
    created_at: (raw.created_at as string) ?? undefined,
    updated_at: (raw.updated_at as string) ?? undefined,
  };
}

function serializeRulePayload(payload: AlertRuleCreate | AlertRuleUpdate): Record<string, unknown> {
  const out: Record<string, unknown> = { ...payload };
  if (payload.zone_id !== undefined) {
    out.zone_ids = payload.zone_id ? payload.zone_id.split(",").map((s) => s.trim()).filter(Boolean) : [];
    delete out.zone_id;
  }
  if (payload.spot_id !== undefined) {
    out.spot_names = payload.spot_id ? payload.spot_id.split(",").map((s) => s.trim()).filter(Boolean) : [];
    delete out.spot_id;
  }
  if (payload.notify_channels !== undefined) {
    out.notification_channels = payload.notify_channels;
    delete out.notify_channels;
  }
  if (out.min_dwell_sec === 0) out.min_dwell_sec = null;
  return out;
}

function normBenchmark(raw: Record<string, unknown>): BenchmarkRow {
  return {
    id: raw.id !== undefined ? String(raw.id) : undefined,
    strategy: String(raw.strategy ?? "Unknown"),
    video_id: String(raw.video_id ?? "all"),
    video_title: (raw.video_title as string) ?? undefined,
    event_recall: Number(raw.event_recall ?? 0),
    alert_recall: Number(raw.alert_recall ?? 0),
    false_positive_rate:
      raw.false_positive_rate !== undefined ? Number(raw.false_positive_rate) : undefined,
    ocr_hit_rate: Number(raw.ocr_hit_rate ?? 0),
    vlm_calls: Number(raw.vlm_calls ?? 0),
    vlm_saved_pct: Number(raw.vlm_saved_pct ?? 0),
    est_cost_usd: Number(raw.est_cost_usd ?? 0),
    avg_latency_ms: Number(raw.avg_latency_ms ?? 0),
  };
}

export const api = {
  getHealth: () => request<HealthStatus>("/health"),

  // Videos
  getVideos: async (): Promise<VideoItem[]> => {
    const res = await request<unknown>("/videos");
    return safeArray<Record<string, unknown>>(res).map(normVideo);
  },
  getVideo: async (videoId: string): Promise<VideoItem> => {
    const res = await request<Record<string, unknown>>(`/videos/${encodeURIComponent(videoId)}`);
    return normVideo(res);
  },
  uploadVideo: async (file: File, title?: string): Promise<VideoItem> => {
    const form = new FormData();
    form.append("file", file);
    if (title) form.append("title", title);
    const res = await request<Record<string, unknown>>("/videos/upload", {
      method: "POST",
      body: form,
    });
    return normVideo(res);
  },
  analyzeVideo: (videoId: string, body?: { mode?: AnalysisMode; session_name?: string }) =>
    request<{ session_id?: string; id?: string; status?: string; message?: string }>(
      `/videos/${encodeURIComponent(videoId)}/analyze`,
      {
        method: "POST",
        body: JSON.stringify(body || { mode: "hybrid" }),
      }
    ),

  // Watch Spots
  getWatchSpots: async (videoId: string): Promise<WatchSpot[]> => {
    const res = await request<unknown>(`/videos/${encodeURIComponent(videoId)}/watch-spots`);
    return safeArray<WatchSpot>(res);
  },
  createWatchSpot: (videoId: string, payload: WatchSpotCreate) =>
    request<WatchSpot>(`/videos/${encodeURIComponent(videoId)}/watch-spots`, {
      method: "POST",
      body: JSON.stringify({
        ...payload,
        baseline_frame_sec: Math.max(0, Math.floor(payload.baseline_frame_sec || 0)),
      }),
    }),
  updateWatchSpot: (spotId: string, payload: WatchSpotUpdate) =>
    request<WatchSpot>(`/watch-spots/${encodeURIComponent(spotId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteWatchSpot: (spotId: string) =>
    request<void>(`/watch-spots/${encodeURIComponent(spotId)}`, {
      method: "DELETE",
    }),

  // Sessions
  getSessions: async (): Promise<SessionItem[]> => {
    const res = await request<unknown>("/sessions");
    return safeArray<SessionItem>(res);
  },
  getSessionSummary: async (sessionId: string): Promise<SessionSummary> => {
    const res = await request<Record<string, unknown>>(
      `/sessions/${encodeURIComponent(sessionId)}/summary`
    );
    return {
      session_id: String(res.session_id ?? sessionId),
      video_id: (res.video_id as string) ?? undefined,
      one_sentence_summary: String(
        res.one_sentence_summary ?? res.summary ?? "No summary generated for this session yet."
      ),
      monitoring_purpose: (res.monitoring_purpose as string) ?? (res.monitoring_intent as string) ?? null,
      llm_used: Boolean(res.llm_used ?? (typeof res.mode === "string" && res.mode.includes("llm"))),
      model: (res.model as string) ?? null,
      highlights: Array.isArray(res.highlights) ? (res.highlights as string[]) : [],
      open_alert_count: res.open_alert_count !== undefined ? Number(res.open_alert_count) : undefined,
    };
  },
  getSessionMetrics: async (sessionId: string): Promise<PipelineMetrics> => {
    const res = await request<Record<string, unknown>>(
      `/sessions/${encodeURIComponent(sessionId)}/metrics`
    );
    return {
      session_id: String(res.session_id ?? sessionId),
      video_id: (res.video_id as string) ?? undefined,
      total_frames: Number(res.total_frames ?? res.frame_count ?? 0),
      vlm_calls: Number(res.vlm_calls_made ?? res.vlm_calls ?? 0),
      vlm_skipped: Number(res.vlm_calls_skipped ?? res.vlm_skipped ?? 0),
      vlm_saved_pct: Number(res.vlm_saved_pct ?? 0),
      ocr_hits: Number(res.ocr_hit_count ?? res.ocr_hits ?? 0),
      ocr_hit_rate: res.ocr_hit_rate !== undefined ? Number(res.ocr_hit_rate) : undefined,
      events_logged: Number(res.event_count ?? res.events_logged ?? 0),
      alerts_raised: Number(res.alert_count ?? res.alerts_raised ?? 0),
      avg_latency_ms: Number(res.avg_frame_latency_ms ?? res.avg_latency_ms ?? 0),
      est_cost_usd: Number(res.est_cost_usd ?? 0),
      mode: (res.strategy as string) ?? (res.mode as string) ?? "hybrid",
    };
  },

  // Benchmarks
  getBenchmarks: async (): Promise<BenchmarkRow[]> => {
    const res = await request<unknown>("/benchmarks");
    return safeArray<Record<string, unknown>>(res).map(normBenchmark);
  },

  // Frames
  getFrames: async (params: FrameQueryParams = {}): Promise<{ items: FrameItem[]; total: number }> => {
    const res = await request<unknown>(`/frames${qs(params as Record<string, string | number>)}`);
    if (Array.isArray(res)) {
      const items = res.map((r) => normFrame(r as Record<string, unknown>));
      return { items, total: items.length };
    }
    const obj = (res || {}) as Record<string, unknown>;
    const arr = safeArray<Record<string, unknown>>(res).map(normFrame);
    const total = Number(obj.total ?? obj.count ?? arr.length);
    return { items: arr, total };
  },
  getFrame: async (frameId: string): Promise<FrameItem> => {
    const res = await request<Record<string, unknown>>(`/frames/${encodeURIComponent(frameId)}`);
    return normFrame(res);
  },

  // Events & Tracks
  getEvents: async (params?: {
    session_id?: string;
    video_id?: string;
    spot_id?: string;
    limit?: number;
  }): Promise<EventItem[]> => {
    const res = await request<unknown>(`/events${qs(params || {})}`);
    return safeArray<EventItem>(res);
  },
  getTracks: async (params?: { session_id?: string; video_id?: string }): Promise<TrackItem[]> => {
    const res = await request<unknown>(`/tracks${qs(params || {})}`);
    return safeArray<TrackItem>(res);
  },

  // Alerts
  getAlerts: async (params?: {
    session_id?: string;
    video_id?: string;
    severity?: string;
    status?: string;
    spot_id?: string;
    limit?: number;
  }): Promise<AlertItem[]> => {
    const res = await request<unknown>(`/alerts${qs(params || {})}`);
    return safeArray<Record<string, unknown>>(res).map(normAlert);
  },
  updateAlert: async (alertId: string, status: AlertStatus): Promise<AlertItem> => {
    const res = await request<Record<string, unknown>>(`/alerts/${encodeURIComponent(alertId)}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    return normAlert(res);
  },

  // Rules
  getRules: async (): Promise<AlertRule[]> => {
    const res = await request<unknown>("/rules");
    return safeArray<Record<string, unknown>>(res).map(normRule);
  },
  createRule: async (payload: AlertRuleCreate): Promise<AlertRule> => {
    const res = await request<Record<string, unknown>>("/rules", {
      method: "POST",
      body: JSON.stringify(serializeRulePayload(payload)),
    });
    return normRule(res);
  },
  updateRule: async (ruleId: string, payload: AlertRuleUpdate): Promise<AlertRule> => {
    const res = await request<Record<string, unknown>>(`/rules/${encodeURIComponent(ruleId)}`, {
      method: "PATCH",
      body: JSON.stringify(serializeRulePayload(payload)),
    });
    return normRule(res);
  },
  deleteRule: (ruleId: string) =>
    request<void>(`/rules/${encodeURIComponent(ruleId)}`, {
      method: "DELETE",
    }),
};
