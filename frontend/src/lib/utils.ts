import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import type { AlertStatus, Severity, SpotStatus } from "./types";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
).replace(/\/$/, "");

export function mediaUrl(path?: string | null): string | null {
  if (!path) return null;
  if (
    path.startsWith("http://") ||
    path.startsWith("https://") ||
    path.startsWith("data:")
  ) {
    return path;
  }
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalized}`;
}

export function formatSec(sec?: number | null): string {
  if (sec === null || sec === undefined || Number.isNaN(sec)) return "00:00";
  const total = Math.max(0, Math.floor(sec));
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hrs > 0) {
    return `${String(hrs).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function formatDuration(sec?: number | null): string {
  if (!sec || sec <= 0) return "0s";
  const s = Math.round(sec);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  const rem = s % 60;
  if (m < 60) return rem > 0 ? `${m}m ${rem}s` : `${m}m`;
  const h = Math.floor(m / 60);
  return `${h}h ${m % 60}m`;
}

export function formatClock(ts?: string | null): string {
  if (!ts) return "—";
  if (/^\d{2}:\d{2}(:\d{2})?$/.test(ts)) return ts;
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return ts;
  return d.toISOString().slice(11, 19);
}

export function formatDateTime(ts?: string | null): string {
  if (!ts) return "—";
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return ts;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatPct(val?: number | null, digits = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "0%";
  const normalized = val <= 1 && val > 0 ? val * 100 : val;
  return `${normalized.toFixed(digits)}%`;
}

export function toPctNumber(val?: number | null): number {
  if (val === null || val === undefined || Number.isNaN(val)) return 0;
  return Number((val <= 1 && val >= 0 ? val * 100 : val).toFixed(1));
}

export function formatUsd(val?: number | null): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "$0.000";
  if (val === 0) return "$0.00";
  if (val < 0.01) return `$${val.toFixed(4)}`;
  return `$${val.toFixed(3)}`;
}

export function severityClasses(severity?: Severity | string): {
  bg: string;
  text: string;
  border: string;
  dot: string;
  hex: string;
} {
  switch ((severity || "INFO").toUpperCase()) {
    case "CRITICAL":
      return {
        bg: "bg-rose-500/10",
        text: "text-rose-700",
        border: "border-rose-500/20",
        dot: "bg-rose-600",
        hex: "#E11D48",
      };
    case "HIGH":
      return {
        bg: "bg-amber-500/12",
        text: "text-amber-700",
        border: "border-amber-500/25",
        dot: "bg-amber-600",
        hex: "#D97706",
      };
    case "MEDIUM":
      return {
        bg: "bg-amber-400/15",
        text: "text-amber-800",
        border: "border-amber-500/20",
        dot: "bg-amber-500",
        hex: "#D97706",
      };
    case "LOW":
      return {
        bg: "bg-blue-500/10",
        text: "text-blue-700",
        border: "border-blue-500/20",
        dot: "bg-blue-600",
        hex: "#2563EB",
      };
    default:
      return {
        bg: "bg-slate-500/10",
        text: "text-slate-600",
        border: "border-slate-400/20",
        dot: "bg-slate-500",
        hex: "#64748B",
      };
  }
}

export function alertStatusClasses(status?: AlertStatus | string): {
  bg: string;
  text: string;
  border: string;
} {
  switch ((status || "OPEN").toUpperCase()) {
    case "OPEN":
      return {
        bg: "bg-rose-500/10",
        text: "text-rose-700",
        border: "border-rose-500/20",
      };
    case "ACKNOWLEDGED":
      return {
        bg: "bg-amber-500/12",
        text: "text-amber-700",
        border: "border-amber-500/25",
      };
    case "RESOLVED":
      return {
        bg: "bg-emerald-500/10",
        text: "text-emerald-700",
        border: "border-emerald-500/20",
      };
    default:
      return {
        bg: "bg-slate-500/10",
        text: "text-slate-600",
        border: "border-slate-400/20",
      };
  }
}

export function spotStatusClasses(status?: SpotStatus | string): {
  bg: string;
  text: string;
  border: string;
  stroke: string;
} {
  switch ((status || "EMPTY").toUpperCase()) {
    case "EXTRA_OBJECT":
      return {
        bg: "bg-rose-500/10",
        text: "text-rose-700",
        border: "border-rose-500/25",
        stroke: "#E11D48",
      };
    case "DWELLING":
      return {
        bg: "bg-amber-500/12",
        text: "text-amber-700",
        border: "border-amber-500/25",
        stroke: "#D97706",
      };
    case "OCCUPIED":
      return {
        bg: "bg-blue-500/10",
        text: "text-blue-700",
        border: "border-blue-500/25",
        stroke: "#2563EB",
      };
    case "CLEARED":
      return {
        bg: "bg-emerald-500/10",
        text: "text-emerald-700",
        border: "border-emerald-500/25",
        stroke: "#059669",
      };
    default:
      return {
        bg: "bg-slate-500/10",
        text: "text-slate-600",
        border: "border-slate-400/20",
        stroke: "#64748B",
      };
  }
}

export const SPOT_PALETTE = [
  "#2563EB",
  "#059669",
  "#D97706",
  "#475569",
  "#E11D48",
  "#1D4ED8",
];

export function spotColor(index: number): string {
  return SPOT_PALETTE[Math.abs(index) % SPOT_PALETTE.length];
}

export function extractOcrTags(ocrText?: string | null): {
  timestamps: string[];
  plates: string[];
  hudTokens: string[];
} {
  if (!ocrText) return { timestamps: [], plates: [], hudTokens: [] };
  const timestamps = Array.from(
    new Set(ocrText.match(/\b(?:\d{4}-\d{2}-\d{2}[ T])?\d{2}:\d{2}:\d{2}\b/g) || [])
  );
  const plates = Array.from(
    new Set(
      (ocrText.match(/\b[A-Z]{2,3}[-\s]?[A-Z0-9]{2,4}[-\s]?[0-9]{2,4}\b/g) || []).filter(
        (p) => /\d/.test(p) && p.length >= 5 && p.length <= 12
      )
    )
  );
  const hudTokens = Array.from(
    new Set(
      ocrText.match(/\b(?:ALT|HDG|BAT|LAT|LON|GPS|ZONE|CAM|FPS)[:\s-]*[A-Z0-9._°-]+/gi) || []
    )
  );
  return { timestamps, plates, hudTokens };
}

export function safeArray<T>(val: unknown): T[] {
  if (Array.isArray(val)) return val as T[];
  if (val && typeof val === "object") {
    const obj = val as Record<string, unknown>;
    if (Array.isArray(obj.items)) return obj.items as T[];
    if (Array.isArray(obj.data)) return obj.data as T[];
    if (Array.isArray(obj.results)) return obj.results as T[];
    if (Array.isArray(obj.rows)) return obj.rows as T[];
  }
  return [];
}
