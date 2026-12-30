"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutGrid,
  Video,
  Play,
  Bell,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { BrandLogo } from "@/components/ui/brand-logo";

interface SidebarProps {
  openAlertCount: number;
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
}

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutGrid, isAlerts: false },
  { href: "/studio", label: "Studio", icon: Video, isAlerts: false },
  { href: "/replay", label: "Replay", icon: Play, isAlerts: false },
  { href: "/alerts", label: "Alerts", icon: Bell, isAlerts: true },
  { href: "/explorer", label: "Index", icon: Search, isAlerts: false },
  { href: "/rules", label: "Rules", icon: SlidersHorizontal, isAlerts: false },
];

export function Sidebar({
  openAlertCount,
  mobileOpen = false,
  onCloseMobile,
}: SidebarProps) {
  const pathname = usePathname();

  const navContent = (
    <aside className="flex h-full w-56 flex-col bg-[var(--bg-canvas)] px-4 py-5">
      <div className="mb-8 flex items-center justify-between px-2">
        <Link
          href="/"
          className="group flex min-w-0 items-center"
          onClick={onCloseMobile}
        >
          <BrandLogo className="transition-transform duration-150 group-hover:scale-[1.02]" />
        </Link>
        {onCloseMobile && (
          <Button
            variant="ghost"
            size="icon"
            onClick={onCloseMobile}
            className="lg:hidden"
          >
            <X className="h-4 w-4" />
          </Button>
        )}
      </div>

      <nav className="flex-1 space-y-1.5 overflow-y-auto">
        {NAV_ITEMS.map((item) => {
          const active =
            item.href === "/"
              ? pathname === "/"
              : pathname.startsWith(item.href);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onCloseMobile}
              className={cn(
                "flex items-center justify-between rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all duration-150",
                active
                  ? "neu-pressed text-[var(--accent)]"
                  : "text-[var(--ink-secondary)] hover:bg-[var(--surface)]/80 hover:text-[var(--ink)]"
              )}
            >
              <span className="flex items-center gap-3">
                <Icon
                  className={cn(
                    "h-4 w-4",
                    active ? "text-[var(--accent)]" : "text-[var(--muted)]"
                  )}
                />
                {item.label}
              </span>
              {item.isAlerts && openAlertCount > 0 && (
                <span className="hud-text rounded-full bg-[var(--danger-soft)] px-2 py-0.5 text-[10px] font-semibold text-[var(--danger)]">
                  {openAlertCount}
                </span>
              )}
            </Link>
          );
        })}
      </nav>
    </aside>
  );

  return (
    <>
      <div className="hidden border-r border-slate-300/45 lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:block">
        {navContent}
      </div>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="absolute inset-0 bg-slate-900/25 backdrop-blur-[2px]"
            onClick={onCloseMobile}
          />
          <div className="relative z-10 h-full shadow-2xl">{navContent}</div>
        </div>
      )}
    </>
  );
}
