import * as React from "react";
import { cn } from "@/lib/utils";

interface BrandLogoProps {
  className?: string;
  size?: number;
  showWordmark?: boolean;
}

export function BrandLogoMark({
  className,
  size = 24,
}: {
  className?: string;
  size?: number;
}) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 100 100"
      width={size}
      height={size}
      fill="none"
      aria-hidden="true"
      className={cn("shrink-0", className)}
    >
      <polygon points="21.0,24.5 31.2,24.5 23.34,61.9 11.0,72.1" fill="#000000" />
      <polygon
        points="35.02,24.5 44.8,24.5 50.84,32.15 46.91,50.85 34.57,61.05 40.11,34.7 32.88,34.7"
        fill="#000000"
      />
      <polygon points="12.41,75.5 24.75,65.3 42.18,65.3 29.84,75.5" fill="#000000" />
      <polygon
        points="60.1,24.5 89.0,24.5 76.66,34.7 68.16,34.7 65.12,49.15 52.78,59.35"
        fill="#000000"
      />
      <polygon
        points="51.53,65.3 63.87,55.1 61.73,65.3 76.18,65.3 63.84,75.5 49.39,75.5"
        fill="#000000"
      />
    </svg>
  );
}

export function BrandLogo({
  className,
  size = 34,
  showWordmark = true,
}: BrandLogoProps) {
  return (
    <span className={cn("inline-flex min-w-0 items-center gap-2.5", className)}>
      <span
        style={{ width: size, height: size }}
        className="flex shrink-0 items-center justify-center rounded-xl border border-slate-200/80 bg-white shadow-[3px_3px_8px_rgba(148,163,184,0.22),-2px_-2px_6px_rgba(255,255,255,0.95)]"
      >
        <BrandLogoMark size={Math.round(size * 0.72)} />
      </span>
      {showWordmark && (
        <span className="truncate text-[16px] font-extrabold leading-none tracking-[-0.03em] text-black">
          Drony<span className="text-[var(--accent)]">check</span>
        </span>
      )}
    </span>
  );
}
