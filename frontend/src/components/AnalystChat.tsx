"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  Send,
  X,
  Loader2,
  CheckCircle2,
  AlertCircle,
  Sparkles,
  ExternalLink,
  Trash2,
} from "lucide-react";
import { streamAnalystChat } from "@/lib/sse";
import { cn, formatSec } from "@/lib/utils";
import type { ChatCitation, ChatMessage, ChatToolStep } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";

interface AnalystChatProps {
  sessionId?: string | null;
  videoId?: string | null;
  open?: boolean;
  onClose?: () => void;
  variant?: "drawer" | "panel";
  initialPrompt?: string | null;
}

const SUGGESTED_PROMPTS = [
  "Summarize key events",
  "Show alerts",
  "What happened at 04:29?",
];

function citationHref(c: ChatCitation, fallbackSessionId?: string | null): string {
  const sid = c.session_id || fallbackSessionId;
  if (c.sec !== undefined && c.sec !== null) {
    const params = new URLSearchParams();
    if (sid) params.set("session", sid);
    params.set("sec", String(Math.floor(c.sec)));
    if (c.frame_id) params.set("frame", c.frame_id);
    return `/replay?${params.toString()}`;
  }
  const params = new URLSearchParams();
  if (sid) params.set("session", sid);
  if (c.spot_name) params.set("spot", c.spot_name);
  return `/explorer?${params.toString()}`;
}

function citationLabel(c: ChatCitation): string {
  const parts: string[] = [];
  if (c.sec !== undefined && c.sec !== null) parts.push(formatSec(c.sec));
  else if (c.timestamp) parts.push(c.timestamp);
  if (c.spot_name) parts.push(c.spot_name);
  return parts.join(" · ") || "Frame";
}

function renderInline(text: string): React.ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-[var(--ink)]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={idx}
          className="rounded bg-[var(--surface-inset)] px-1.5 py-0.5 font-mono text-[12px] text-[var(--ink)]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function FormattedMessage({ content }: { content: string }) {
  const lines = content
    .split("\n")
    .map((l) => l.trimEnd())
    .filter((l, i, arr) => l !== "" || (i > 0 && arr[i - 1] !== ""));

  const blocks: React.ReactNode[] = [];
  let bullets: string[] = [];

  const flushBullets = (keyBase: number) => {
    if (bullets.length === 0) return;
    blocks.push(
      <ul key={`ul-${keyBase}`} className="space-y-1.5 pl-4 list-disc marker:text-[var(--muted)]">
        {bullets.map((item, j) => (
          <li key={j} className="text-sm leading-relaxed">
            {renderInline(item)}
          </li>
        ))}
      </ul>
    );
    bullets = [];
  };

  lines.forEach((line, i) => {
    const trimmed = line.trim();
    if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      bullets.push(trimmed.slice(2));
    } else if (trimmed === "") {
      flushBullets(i);
    } else {
      flushBullets(i);
      blocks.push(
        <p key={`p-${i}`} className="text-sm leading-relaxed">
          {renderInline(trimmed)}
        </p>
      );
    }
  });
  flushBullets(lines.length);

  return <div className="space-y-2">{blocks}</div>;
}

export function AnalystChat({
  sessionId,
  videoId,
  open = true,
  onClose,
  variant = "drawer",
  initialPrompt,
}: AnalystChatProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      content: "Hello. Ask about your videos, alerts, events, or timestamps.",
      timestamp: new Date().toISOString(),
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    if (initialPrompt && open) {
      setInput(initialPrompt);
    }
  }, [initialPrompt, open]);

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || busy) return;

    const history = messages
      .filter((m) => m.id !== "welcome")
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content }));

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: trimmed,
      timestamp: new Date().toISOString(),
    };
    const assistantId = `a-${Date.now() + 1}`;
    const assistantMsg: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      steps: [],
      citations: [],
      streaming: true,
      timestamp: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setInput("");
    setBusy(true);

    const controller = new AbortController();
    abortRef.current = controller;

    const patchAssistant = (fn: (m: ChatMessage) => ChatMessage) => {
      setMessages((prev) => prev.map((m) => (m.id === assistantId ? fn(m) : m)));
    };

    try {
      await streamAnalystChat(
        {
          session_id: sessionId || undefined,
          video_id: videoId || undefined,
          message: trimmed,
          history,
        },
        (evt) => {
          if (evt.type === "step") {
            const toolName = evt.tool || "query";
            const status: ChatToolStep["status"] =
              evt.status === "error"
                ? "error"
                : evt.status === "running" || evt.status === "start"
                  ? "running"
                  : "done";
            patchAssistant((m) => {
              const existing = [...(m.steps || [])];
              const idx = existing.findIndex((s) => s.tool === toolName);
              const detailText = evt.detail || evt.content || evt.message || undefined;
              if (idx >= 0) {
                existing[idx] = {
                  ...existing[idx],
                  status,
                  detail: detailText || existing[idx].detail,
                };
              } else {
                existing.push({
                  id: `${toolName}-${existing.length}`,
                  tool: toolName,
                  status,
                  detail: detailText,
                });
              }
              return { ...m, steps: existing };
            });
          } else if (evt.type === "citation") {
            const rawCit = evt.citation as unknown as Record<string, unknown> | undefined;
            const c: ChatCitation = rawCit
              ? {
                  label: rawCit.label as string | undefined,
                  frame_id: (rawCit.frame_id as string) ?? null,
                  frame_index:
                    rawCit.frame_idx !== undefined
                      ? Number(rawCit.frame_idx)
                      : rawCit.frame_index !== undefined
                        ? Number(rawCit.frame_index)
                        : null,
                  sec: rawCit.sec !== undefined ? Number(rawCit.sec) : null,
                  timestamp: (rawCit.clock_time as string) ?? (rawCit.timestamp as string) ?? null,
                  spot_name: (rawCit.spot_name as string) ?? null,
                  session_id: (rawCit.session_id as string) ?? null,
                  video_id: (rawCit.video_id as string) ?? null,
                  excerpt: (rawCit.excerpt as string) ?? null,
                }
              : {
                  label: evt.label,
                  frame_id: evt.frame_id,
                  frame_index: evt.frame_idx ?? evt.frame_index,
                  sec: evt.sec,
                  timestamp: evt.clock_time ?? evt.timestamp,
                  spot_name: evt.spot_name,
                  session_id: evt.session_id,
                };
            patchAssistant((m) => {
              const current = m.citations || [];
              if (current.length >= 4) return m;
              const key = `${c.frame_id ?? ""}-${c.sec ?? ""}-${c.spot_name ?? ""}`;
              const dup = current.some(
                (x) => `${x.frame_id ?? ""}-${x.sec ?? ""}-${x.spot_name ?? ""}` === key
              );
              return dup ? m : { ...m, citations: [...current, c] };
            });
          } else if (evt.type === "token") {
            const chunk = evt.content ?? evt.text ?? evt.token ?? evt.delta ?? "";
            patchAssistant((m) => ({ ...m, content: m.content + chunk }));
          } else if (evt.type === "done") {
            const extraCits: ChatCitation[] = Array.isArray(evt.citations)
              ? (evt.citations as unknown as Array<Record<string, unknown>>).slice(0, 4).map((rc) => ({
                  label: rc.label as string | undefined,
                  frame_id: (rc.frame_id as string) ?? null,
                  frame_index:
                    rc.frame_idx !== undefined
                      ? Number(rc.frame_idx)
                      : rc.frame_index !== undefined
                        ? Number(rc.frame_index)
                        : null,
                  sec: rc.sec !== undefined ? Number(rc.sec) : null,
                  timestamp: (rc.clock_time as string) ?? (rc.timestamp as string) ?? null,
                  spot_name: (rc.spot_name as string) ?? null,
                  session_id: (rc.session_id as string) ?? null,
                }))
              : [];
            patchAssistant((m) => ({
              ...m,
              streaming: false,
              refused: evt.refused ?? m.refused,
              citations: m.citations && m.citations.length > 0 ? m.citations : extraCits,
              content:
                m.content ||
                evt.answer ||
                evt.content ||
                evt.message ||
                "Done.",
              steps: (m.steps || []).map((s) =>
                s.status === "running" ? { ...s, status: "done" } : s
              ),
            }));
          } else if (evt.type === "error") {
            patchAssistant((m) => ({
              ...m,
              streaming: false,
              content: m.content || evt.content || evt.message || "Request failed.",
            }));
          }
        },
        controller.signal
      );
      patchAssistant((m) => ({
        ...m,
        streaming: false,
        steps: (m.steps || []).map((s) =>
          s.status === "running" ? { ...s, status: "done" } : s
        ),
      }));
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        patchAssistant((m) => ({
          ...m,
          streaming: false,
          content: m.content || "Unable to reach analyst service.",
        }));
      }
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  };

  if (variant === "drawer" && !open) return null;

  const content = (
    <div
      className={cn(
        "flex h-full flex-col bg-[var(--bg-canvas)] text-[var(--ink)]",
        variant === "drawer"
          ? "w-full max-w-md border-l border-slate-300/60 shadow-2xl"
          : "neu-raised overflow-hidden rounded-2xl"
      )}
    >
      <div className="flex items-center justify-between border-b border-slate-300/50 px-5 py-4">
        <div className="flex items-center gap-3">
          <div className="neu-raised-sm flex h-9 w-9 items-center justify-center rounded-xl text-[var(--accent)]">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-[var(--ink)]">Analyst</h2>
            <p className="text-[11px] text-[var(--muted)]">
              {sessionId ? `Active feed` : "All feeds"}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="icon"
            onClick={() => setMessages((prev) => prev.slice(0, 1))}
            title="Clear"
          >
            <Trash2 className="h-4 w-4" />
          </Button>
          {onClose && (
            <Button variant="ghost" size="icon" onClick={onClose} title="Close">
              <X className="h-4 w-4" />
            </Button>
          )}
        </div>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto px-5 py-5">
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={cn(
              "flex flex-col gap-2",
              msg.role === "user" ? "items-end" : "items-start"
            )}
          >
            {msg.role === "assistant" && msg.streaming && msg.steps && msg.steps.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {msg.steps.map((step) => (
                  <Badge key={step.id} variant="secondary" className="text-[10px]">
                    {step.status === "running" ? (
                      <Loader2 className="h-3 w-3 animate-spin text-[var(--accent)]" />
                    ) : step.status === "error" ? (
                      <AlertCircle className="h-3 w-3 text-[var(--danger)]" />
                    ) : (
                      <CheckCircle2 className="h-3 w-3 text-[var(--success)]" />
                    )}
                    {step.detail || step.tool}
                  </Badge>
                ))}
              </div>
            )}

            <div
              className={cn(
                "max-w-[90%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed",
                msg.role === "user"
                  ? "neu-accent"
                  : "neu-raised-sm text-[var(--ink)]"
              )}
            >
              {msg.role === "user" ? (
                <p className="whitespace-pre-wrap break-words">{msg.content}</p>
              ) : (
                <>
                  {msg.content ? (
                    <FormattedMessage content={msg.content} />
                  ) : null}
                  {msg.streaming && (
                    <span className="ml-1 inline-block h-3.5 w-1.5 animate-pulse rounded-sm bg-[var(--accent)] align-middle" />
                  )}
                </>
              )}
            </div>

            {msg.role === "assistant" &&
              msg.citations &&
              msg.citations.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {msg.citations.map((c, idx) => (
                    <Link
                      key={`cit-${idx}`}
                      href={citationHref(c, sessionId)}
                      onClick={() => variant === "drawer" && onClose?.()}
                      className="inline-flex items-center gap-1 rounded-full border border-blue-500/20 bg-[var(--accent-soft)] px-2.5 py-1 font-mono text-[10px] font-medium text-[var(--accent)] transition hover:bg-blue-500/15"
                    >
                      {citationLabel(c)}
                      <ExternalLink className="h-2.5 w-2.5" />
                    </Link>
                  ))}
                </div>
              )}
          </div>
        ))}
        <div ref={endRef} />
      </div>

      {messages.length <= 2 && (
        <div className="flex flex-wrap gap-1.5 border-t border-slate-300/45 px-5 py-3">
          {SUGGESTED_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => sendMessage(prompt)}
              disabled={busy}
              className="neu-raised-sm rounded-full px-3 py-1 text-xs text-[var(--ink-secondary)] transition hover:text-[var(--accent)] disabled:opacity-50"
            >
              {prompt}
            </button>
          ))}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage(input);
        }}
        className="border-t border-slate-300/50 p-4"
      >
        <div className="flex items-center gap-2">
          <Input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask a question..."
          />
          <Button
            type="submit"
            size="icon"
            disabled={busy || !input.trim()}
            title="Send"
          >
            {busy ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
          </Button>
        </div>
      </form>
    </div>
  );

  if (variant === "panel") return content;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        className="absolute inset-0 bg-slate-900/20 backdrop-blur-[2px]"
        onClick={onClose}
      />
      <div className="relative z-10 h-full">{content}</div>
    </div>
  );
}
