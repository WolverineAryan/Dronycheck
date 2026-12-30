export type Severity = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "INFO";
export type AlertStatus = "OPEN" | "ACKNOWLEDGED" | "RESOLVED";
export type SpotStatus = "EMPTY" | "OCCUPIED" | "DWELLING" | "EXTRA_OBJECT" | "CLEARED";
export type AnalysisMode = "hybrid" | "cv_only" | "ocr_only";

export interface HealthStatus {
  status: string;
  tesseract_available: boolean;
  llm_configured: boolean;
  llm_provider_base_url: string | null;
  llm_model?: string | null;
  vlm_model?: string | null;
  video_count: number;
  frame_count: number;
  session_count?: number;
  open_alerts?: number;
}

export interface VideoItem {
  id: string;
  video_id?: string;
  title: string;
  filename?: string | null;
  source?: string | null;
  license?: string | null;
  duration_sec: number;
  fps?: number;
  width?: number;
  height?: number;
  frame_count: number;
  status?: string;
  is_synthetic?: boolean;
  thumbnail_url?: string | null;
  created_at?: string;
  monitoring_intent?: string | null;
  watch_spot_count?: number;
  notes?: string | null;
}

export type Point2D = [number, number];

export interface WatchSpot {
  id: string;
  video_id: string;
  name: string;
  monitoring_intent: string;
  polygon: Point2D[];
  baseline_frame_sec: number;
  baseline_crop_url?: string | null;
  zone_id?: string | null;
  enabled?: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface WatchSpotCreate {
  name: string;
  monitoring_intent: string;
  polygon: Point2D[];
  baseline_frame_sec: number;
  zone_id?: string;
  enabled?: boolean;
}

export interface WatchSpotUpdate {
  name?: string;
  monitoring_intent?: string;
  polygon?: Point2D[];
  baseline_frame_sec?: number;
  zone_id?: string;
  enabled?: boolean;
}

export interface OcrHit {
  text: string;
  confidence: number;
  bbox?: [number, number, number, number] | number[] | null;
  source?: string;
  tag?: string;
}

export interface Detection {
  track_id?: string | number | null;
  label: string;
  confidence: number;
  bbox: [number, number, number, number] | number[];
  attributes?: Record<string, string | number | boolean | null>;
}

export interface SpotState {
  spot_id: string;
  spot_name: string;
  status: SpotStatus;
  ssim_diff: number;
  dwell_sec: number;
  entry_count: number;
  object_labels: string[];
  note?: string | null;
  baseline_crop_url?: string | null;
  current_crop_url?: string | null;
  diff_crop_url?: string | null;
}

export interface Telemetry {
  sec?: number;
  timestamp?: string | null;
  lat?: number | null;
  lon?: number | null;
  altitude_m?: number | null;
  heading_deg?: number | null;
  battery_pct?: number | null;
  zone_id?: string | null;
  malformed?: boolean;
  warning?: string | null;
}

export interface FrameItem {
  id: string;
  session_id?: string | null;
  video_id: string;
  frame_index: number;
  sec: number;
  timestamp?: string | null;
  image_url?: string | null;
  thumbnail_url?: string | null;
  caption?: string | null;
  zone_id?: string | null;
  telemetry?: Telemetry | null;
  ocr_text?: string | null;
  ocr_hits: OcrHit[];
  detections: Detection[];
  spot_states: SpotState[];
  vlm_invoked?: boolean;
  vlm_reason?: string | null;
  tags?: string[];
  similarity_score?: number | null;
}

export interface EventItem {
  id: string;
  session_id?: string | null;
  video_id: string;
  frame_id?: string | null;
  frame_index?: number | null;
  sec: number;
  timestamp?: string | null;
  event_type: string;
  severity?: Severity;
  spot_id?: string | null;
  spot_name?: string | null;
  track_id?: string | number | null;
  object_label?: string | null;
  summary: string;
  details?: Record<string, unknown>;
}

export interface TrackItem {
  id: string;
  session_id?: string | null;
  video_id: string;
  track_id: string | number;
  label: string;
  attributes?: Record<string, unknown>;
  first_sec: number;
  last_sec: number;
  dwell_sec: number;
  entry_count: number;
  spot_id?: string | null;
  spot_name?: string | null;
}

export interface AlertItem {
  id: string;
  session_id?: string | null;
  video_id: string;
  rule_id?: string | null;
  rule_name?: string | null;
  severity: Severity;
  status: AlertStatus;
  title: string;
  summary: string;
  recommended_action?: string | null;
  vlm_reasoning?: string | null;
  spot_id?: string | null;
  spot_name?: string | null;
  zone_id?: string | null;
  frame_id?: string | null;
  frame_index?: number | null;
  sec?: number | null;
  timestamp?: string | null;
  ocr_evidence?: string[];
  object_labels?: string[];
  baseline_crop_url?: string | null;
  current_crop_url?: string | null;
  frame_image_url?: string | null;
  notification_payload?: Record<string, unknown> | null;
  created_at?: string;
  updated_at?: string;
}

export interface AlertRule {
  id: string;
  name: string;
  description?: string | null;
  enabled: boolean;
  severity: Severity;
  zone_id?: string | null;
  spot_id?: string | null;
  spot_name?: string | null;
  object_classes: string[];
  time_window_start?: string | null;
  time_window_end?: string | null;
  min_dwell_sec?: number | null;
  min_repeats?: number | null;
  extra_object_flag?: boolean;
  ocr_keywords?: string[];
  notify_channels?: string[];
  created_at?: string;
  updated_at?: string;
}

export interface AlertRuleCreate {
  name: string;
  description?: string;
  enabled: boolean;
  severity: Severity;
  zone_id?: string | null;
  spot_id?: string | null;
  object_classes: string[];
  time_window_start?: string | null;
  time_window_end?: string | null;
  min_dwell_sec?: number | null;
  min_repeats?: number | null;
  extra_object_flag?: boolean;
  ocr_keywords?: string[];
  notify_channels?: string[];
}

export type AlertRuleUpdate = Partial<AlertRuleCreate>;

export interface SessionItem {
  id: string;
  video_id: string;
  video_title?: string;
  mode: AnalysisMode | string;
  status: string;
  started_at?: string;
  completed_at?: string | null;
  frame_count?: number;
  event_count?: number;
  alert_count?: number;
  summary?: string | null;
  one_sentence_summary?: string | null;
  llm_used?: boolean;
}

export interface SessionSummary {
  session_id: string;
  video_id?: string;
  one_sentence_summary: string;
  monitoring_purpose?: string | null;
  llm_used?: boolean;
  model?: string | null;
  highlights?: string[];
  open_alert_count?: number;
}

export interface PipelineMetrics {
  session_id?: string;
  video_id?: string;
  total_frames: number;
  vlm_calls: number;
  vlm_skipped: number;
  vlm_saved_pct: number;
  ocr_hits: number;
  ocr_hit_rate?: number;
  events_logged: number;
  alerts_raised: number;
  avg_latency_ms: number;
  est_cost_usd: number;
  mode?: string;
}

export interface BenchmarkRow {
  id?: string;
  strategy: string;
  video_id: string;
  video_title?: string;
  event_recall: number;
  alert_recall: number;
  false_positive_rate?: number;
  ocr_hit_rate: number;
  vlm_calls: number;
  vlm_saved_pct: number;
  est_cost_usd: number;
  avg_latency_ms: number;
}

export interface ChatCitation {
  label?: string;
  frame_id?: string | null;
  frame_index?: number | null;
  sec?: number | null;
  timestamp?: string | null;
  spot_name?: string | null;
  spot_id?: string | null;
  session_id?: string | null;
  video_id?: string | null;
  excerpt?: string | null;
}

export interface ChatToolStep {
  id: string;
  tool: string;
  status: "running" | "done" | "error";
  detail?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  steps?: ChatToolStep[];
  citations?: ChatCitation[];
  llmUsed?: boolean;
  refused?: boolean;
  streaming?: boolean;
  timestamp?: string;
}

export interface ChatStreamEvent {
  type: "step" | "citation" | "token" | "done" | "error";
  tool?: string;
  status?: string;
  detail?: string;
  content?: string | null;
  message?: string;
  citation?: ChatCitation;
  citations?: ChatCitation[];
  answer?: string | null;
  text?: string;
  token?: string;
  delta?: string;
  llm_used?: boolean;
  grounded?: boolean;
  refused?: boolean;
  mode?: string | null;
  frame_id?: string;
  frame_index?: number;
  frame_idx?: number;
  sec?: number;
  timestamp?: string;
  clock_time?: string;
  spot_name?: string;
  session_id?: string;
  label?: string;
}

export interface PipelineStreamEvent {
  event: "frame_processed" | "event_logged" | "alert_raised" | "session_complete" | string;
  data: Record<string, unknown>;
  receivedAt: string;
}

export interface FrameQueryParams {
  session_id?: string;
  video_id?: string;
  spot_id?: string;
  object_class?: string;
  ocr_q?: string;
  start_sec?: number;
  end_sec?: number;
  q?: string;
  limit?: number;
  offset?: number;
}
