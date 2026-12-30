"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Check,
  Loader2,
  Pencil,
  Plus,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";
import { api } from "@/lib/api";
import { useSoc } from "@/components/AppShell";
import type { AlertRule, AlertRuleCreate, Severity } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  EmptyState,
  SectionHeader,
  SeverityBadge,
} from "@/components/UiPrimitives";

const EMPTY_FORM: AlertRuleCreate = {
  name: "",
  description: "",
  enabled: true,
  severity: "HIGH",
  zone_id: "",
  spot_id: "",
  object_classes: [],
  time_window_start: "",
  time_window_end: "",
  min_dwell_sec: 0,
  min_repeats: 1,
  extra_object_flag: false,
  ocr_keywords: [],
  notify_channels: ["dashboard"],
};

export default function RulesPage() {
  const { pushToast } = useSoc();
  const [rules, setRules] = useState<AlertRule[]>([]);
  const [loading, setLoading] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingRule, setEditingRule] = useState<AlertRule | null>(null);
  const [form, setForm] = useState<AlertRuleCreate>(EMPTY_FORM);
  const [classesInput, setClassesInput] = useState("");
  const [keywordsInput, setKeywordsInput] = useState("");
  const [saving, setSaving] = useState(false);

  const loadRules = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.getRules();
      setRules(list);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRules();
  }, [loadRules]);

  const openCreate = () => {
    setEditingRule(null);
    setForm(EMPTY_FORM);
    setClassesInput("person");
    setKeywordsInput("");
    setDialogOpen(true);
  };

  const openEdit = (r: AlertRule) => {
    setEditingRule(r);
    setForm({
      name: r.name,
      description: r.description || "",
      enabled: r.enabled,
      severity: r.severity,
      zone_id: r.zone_id || "",
      spot_id: r.spot_id || "",
      object_classes: r.object_classes || [],
      time_window_start: r.time_window_start || "",
      time_window_end: r.time_window_end || "",
      min_dwell_sec: r.min_dwell_sec ?? 0,
      min_repeats: r.min_repeats ?? 1,
      extra_object_flag: Boolean(r.extra_object_flag),
      ocr_keywords: r.ocr_keywords || [],
      notify_channels: r.notify_channels || ["dashboard"],
    });
    setClassesInput((r.object_classes || []).join(", "));
    setKeywordsInput((r.ocr_keywords || []).join(", "));
    setDialogOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) return;
    setSaving(true);
    const payload: AlertRuleCreate = {
      ...form,
      name: form.name.trim(),
      description: form.description?.trim() || undefined,
      zone_id: form.zone_id?.trim() || null,
      spot_id: form.spot_id?.trim() || null,
      time_window_start: form.time_window_start?.trim() || null,
      time_window_end: form.time_window_end?.trim() || null,
      min_dwell_sec: Number(form.min_dwell_sec || 0),
      min_repeats: Number(form.min_repeats || 1),
      object_classes: classesInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      ocr_keywords: keywordsInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    };

    try {
      if (editingRule) {
        const updated = await api.updateRule(editingRule.id, payload);
        setRules((prev) =>
          prev.map((r) => (r.id === editingRule.id ? updated : r))
        );
        pushToast({
          kind: "session",
          title: "Rule updated",
          body: updated.name,
        });
      } else {
        const created = await api.createRule(payload);
        setRules((prev) => [created, ...prev]);
        pushToast({
          kind: "session",
          title: "Rule created",
          body: created.name,
        });
      }
      setDialogOpen(false);
    } catch (err) {
      pushToast({
        kind: "alert",
        title: "Save failed",
        body: (err as Error).message,
      });
    } finally {
      setSaving(false);
    }
  };

  const handleToggle = async (r: AlertRule, checked: boolean) => {
    try {
      const updated = await api.updateRule(r.id, { enabled: checked });
      setRules((prev) => prev.map((x) => (x.id === r.id ? updated : x)));
      pushToast({
        kind: "info",
        title: updated.enabled ? "Rule enabled" : "Rule disabled",
        body: updated.name,
      });
    } catch (err) {
      pushToast({
        kind: "alert",
        title: "Update failed",
        body: (err as Error).message,
      });
    }
  };

  const handleDelete = async (r: AlertRule) => {
    try {
      await api.deleteRule(r.id);
      setRules((prev) => prev.filter((x) => x.id !== r.id));
      pushToast({ kind: "info", title: "Rule deleted", body: r.name });
    } catch (err) {
      pushToast({
        kind: "alert",
        title: "Delete failed",
        body: (err as Error).message,
      });
    }
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Rules"
        actions={
          <Button onClick={openCreate}>
            <Plus className="h-4 w-4" />
            New Rule
          </Button>
        }
      />

      {loading ? (
        <Card className="space-y-3 p-5">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </Card>
      ) : rules.length === 0 ? (
        <EmptyState
          icon={SlidersHorizontal}
          title="No rules"
          action={
            <Button onClick={openCreate} size="sm">
              <Plus className="h-4 w-4" />
              New Rule
            </Button>
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <CardContent className="overflow-x-auto p-0">
            <Table className="min-w-[880px]">
              <TableHeader>
                <TableRow>
                  <TableHead className="whitespace-nowrap">Rule</TableHead>
                  <TableHead className="whitespace-nowrap">Severity</TableHead>
                  <TableHead className="whitespace-nowrap">Scope</TableHead>
                  <TableHead className="whitespace-nowrap">Window</TableHead>
                  <TableHead className="whitespace-nowrap">Thresholds</TableHead>
                  <TableHead className="whitespace-nowrap">Targets</TableHead>
                  <TableHead className="whitespace-nowrap">Enabled</TableHead>
                  <TableHead className="whitespace-nowrap text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rules.map((r) => (
                  <TableRow
                    key={r.id}
                    className={!r.enabled ? "opacity-60" : undefined}
                  >
                    <TableCell>
                      <div className="font-medium text-[var(--ink)]">
                        {r.name}
                      </div>
                      {r.extra_object_flag && (
                        <Badge variant="destructive" className="mt-1">
                          Extra Object
                        </Badge>
                      )}
                    </TableCell>
                    <TableCell>
                      <SeverityBadge severity={r.severity} />
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-[var(--ink-secondary)]">
                      {r.spot_name || r.spot_id || r.zone_id || "Any"}
                    </TableCell>
                    <TableCell className="hud-text whitespace-nowrap text-[var(--muted)]">
                      {r.time_window_start && r.time_window_end
                        ? `${r.time_window_start}–${r.time_window_end}`
                        : "24/7"}
                    </TableCell>
                    <TableCell className="hud-text whitespace-nowrap text-[var(--ink-secondary)]">
                      {r.min_dwell_sec ?? 0}s · {r.min_repeats ?? 1}×
                    </TableCell>
                    <TableCell>
                      <div className="flex max-w-xs flex-wrap gap-1">
                        {(r.object_classes || []).map((cls) => (
                          <Badge key={cls} variant="default">
                            {cls}
                          </Badge>
                        ))}
                        {(r.ocr_keywords || []).map((kw) => (
                          <Badge key={kw} variant="warning">
                            {kw}
                          </Badge>
                        ))}
                      </div>
                    </TableCell>
                    <TableCell>
                      <Switch
                        checked={r.enabled}
                        onCheckedChange={(checked) => handleToggle(r, checked)}
                        aria-label={`Toggle ${r.name}`}
                      />
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-right">
                      <div className="flex items-center justify-end gap-1 whitespace-nowrap">
                        <Button
                          variant="ghost"
                          size="icon"
                          className="shrink-0 whitespace-nowrap"
                          onClick={() => openEdit(r)}
                          aria-label="Edit rule"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          onClick={() => handleDelete(r)}
                          aria-label="Delete rule"
                          className="shrink-0 whitespace-nowrap text-[var(--danger)] hover:text-[var(--danger)]"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editingRule ? "Edit Rule" : "New Rule"}</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleSave} className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="rule-name">Name</Label>
                <Input
                  id="rule-name"
                  required
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="After-hours gate loitering"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="rule-severity">Severity</Label>
                <Select
                  id="rule-severity"
                  value={form.severity}
                  onChange={(e) =>
                    setForm({ ...form, severity: e.target.value as Severity })
                  }
                >
                  <option value="CRITICAL">Critical</option>
                  <option value="HIGH">High</option>
                  <option value="MEDIUM">Medium</option>
                  <option value="LOW">Low</option>
                  <option value="INFO">Info</option>
                </Select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="rule-zone">Zone</Label>
                <Input
                  id="rule-zone"
                  value={form.zone_id || ""}
                  onChange={(e) =>
                    setForm({ ...form, zone_id: e.target.value })
                  }
                  placeholder="main_gate"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="rule-spot">Spot</Label>
                <Input
                  id="rule-spot"
                  value={form.spot_id || ""}
                  onChange={(e) =>
                    setForm({ ...form, spot_id: e.target.value })
                  }
                  placeholder="Optional spot ID"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="rule-classes">Object Class</Label>
                <Input
                  id="rule-classes"
                  value={classesInput}
                  onChange={(e) => setClassesInput(e.target.value)}
                  placeholder="person, vehicle"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="rule-start">Start Time</Label>
                <Input
                  id="rule-start"
                  value={form.time_window_start || ""}
                  onChange={(e) =>
                    setForm({ ...form, time_window_start: e.target.value })
                  }
                  placeholder="22:00"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="rule-end">End Time</Label>
                <Input
                  id="rule-end"
                  value={form.time_window_end || ""}
                  onChange={(e) =>
                    setForm({ ...form, time_window_end: e.target.value })
                  }
                  placeholder="05:00"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="rule-dwell">Min Dwell (s)</Label>
                <Input
                  id="rule-dwell"
                  type="number"
                  min={0}
                  value={form.min_dwell_sec ?? 0}
                  onChange={(e) =>
                    setForm({ ...form, min_dwell_sec: Number(e.target.value) })
                  }
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="rule-repeats">Min Repeats</Label>
                <Input
                  id="rule-repeats"
                  type="number"
                  min={1}
                  value={form.min_repeats ?? 1}
                  onChange={(e) =>
                    setForm({ ...form, min_repeats: Number(e.target.value) })
                  }
                />
              </div>

              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="rule-keywords">OCR Keywords</Label>
                <Input
                  id="rule-keywords"
                  value={keywordsInput}
                  onChange={(e) => setKeywordsInput(e.target.value)}
                  placeholder="RESTRICTED, F150"
                />
              </div>

              <div className="neu-inset flex items-center justify-between rounded-xl px-4 py-3 sm:col-span-2">
                <Label htmlFor="rule-extra" className="cursor-pointer">
                  Extra Object
                </Label>
                <Switch
                  id="rule-extra"
                  checked={Boolean(form.extra_object_flag)}
                  onCheckedChange={(checked) =>
                    setForm({ ...form, extra_object_flag: checked })
                  }
                />
              </div>
            </div>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setDialogOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={saving}>
                {saving ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Check className="h-4 w-4" />
                )}
                {editingRule ? "Save" : "Create"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
