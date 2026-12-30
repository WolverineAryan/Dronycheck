"use client";

import React from "react";
import { ScanText } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn, extractOcrTags } from "@/lib/utils";
import type { OcrHit } from "@/lib/types";

interface OcrInspectorProps {
  ocrText?: string | null;
  ocrHits?: OcrHit[];
  onHoverHit?: (index: number | null) => void;
  className?: string;
}

export function OcrInspector({
  ocrText,
  ocrHits = [],
  onHoverHit,
  className,
}: OcrInspectorProps) {
  const combinedText = ocrText || ocrHits.map((h) => h.text).join(" ");
  const tags = extractOcrTags(combinedText);
  const avgConf =
    ocrHits.length > 0
      ? ocrHits.reduce(
          (acc, h) => acc + (h.confidence > 1 ? h.confidence : h.confidence * 100),
          0
        ) / ocrHits.length
      : 0;

  return (
    <Card className={cn("overflow-hidden", className)}>
      <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
        <CardTitle className="flex items-center gap-2">
          <ScanText className="h-4 w-4 text-[var(--accent)]" />
          OCR Text
        </CardTitle>
        <Badge variant={ocrHits.length > 0 ? "success" : "secondary"}>
          {ocrHits.length > 0
            ? `${ocrHits.length} · ${avgConf.toFixed(0)}%`
            : "0 tokens"}
        </Badge>
      </CardHeader>

      <CardContent className="space-y-3.5">
        {(tags.timestamps.length > 0 ||
          tags.plates.length > 0 ||
          tags.hudTokens.length > 0) && (
          <div className="flex flex-wrap gap-1.5">
            {tags.timestamps.map((t) => (
              <Badge key={`ts-${t}`} variant="secondary" className="hud-text">
                {t}
              </Badge>
            ))}
            {tags.plates.map((p) => (
              <Badge key={`plate-${p}`} variant="warning" className="hud-text">
                {p}
              </Badge>
            ))}
            {tags.hudTokens.map((tok) => (
              <Badge key={`hud-${tok}`} variant="default" className="hud-text">
                {tok}
              </Badge>
            ))}
          </div>
        )}

        <div className="neu-inset rounded-xl p-3">
          <p className="hud-text whitespace-pre-wrap break-words text-xs leading-relaxed text-[var(--ink)]">
            {combinedText || "No text detected."}
          </p>
        </div>

        {ocrHits.length > 0 && (
          <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
            {ocrHits.map((hit, idx) => {
              const confPct =
                hit.confidence > 1 ? hit.confidence : hit.confidence * 100;
              return (
                <div
                  key={`${hit.text}-${idx}`}
                  onMouseEnter={() => onHoverHit?.(idx)}
                  onMouseLeave={() => onHoverHit?.(null)}
                  className="neu-raised-sm flex cursor-pointer items-center justify-between gap-2 rounded-xl px-3 py-2 transition hover:ring-1 hover:ring-[var(--accent)]/35"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className="truncate hud-text text-xs font-medium text-[var(--ink)]">
                        {hit.text}
                      </span>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <div className="neu-inset h-1.5 w-12 overflow-hidden rounded-full">
                      <div
                        className={cn(
                          "h-full rounded-full",
                          confPct >= 80
                            ? "bg-[var(--success)]"
                            : confPct >= 55
                              ? "bg-[var(--warning)]"
                              : "bg-[var(--danger)]"
                        )}
                        style={{ width: `${Math.max(5, Math.min(100, confPct))}%` }}
                      />
                    </div>
                    <span className="hud-text w-8 text-right text-[10px] text-[var(--ink-secondary)]">
                      {Math.round(confPct)}%
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
