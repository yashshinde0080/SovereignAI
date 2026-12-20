"use client";

import React, { useState } from "react";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Save } from "lucide-react";
import {
  persistTheme,
  applyTheme,
  applyFontSize,
  applyLanguage,
} from "@/lib/themeBoot";

interface GeneralSettingsProps {
  data: Record<string, unknown>;
  onSave: (data: Record<string, unknown>) => void;
}

export function GeneralSettings({ data, onSave }: GeneralSettingsProps) {
  const [form, setForm] = useState({
    theme: "dark",
    language: "en",
    auto_start_backend: true,
    minimize_to_tray: true,
    show_status_bar: true,
    enable_notifications: true,
    startup_model: "",
    default_mode: "auto",
    idle_unload_minutes: 0,
    max_context_length: 4096,
    temperature: 0.7,
    top_p: 0.9,
    max_tokens: 512,
    stream_responses: true,
    show_token_speed: true,
    font_size: 14,
    send_on_enter: true,
    enable_sounds: false,
    auto_save_sessions: true,
    ...data,
  });

  // ponytail: React-blessed "adjust state during render" — replaces the old
  // useEffect(() => setForm(...), [data]) sync without the set-state-in-effect rule hit
  const [prevData, setPrevData] = useState(data);
  if (prevData !== data) {
    setPrevData(data);
    setForm((prev) => ({ ...prev, ...data }));
  }

  const update = (key: string, value: unknown) => {
    setForm((prev) => ({ ...prev, [key]: value }) as typeof form);
    // Visual settings apply instantly + persist; everything else waits for Save.
    if (key === "theme") {
      const v = String(value);
      window.localStorage.setItem("sovereign.theme", v);
      document.documentElement.dataset.themeSetting = v;
      applyTheme(v);
      void persistTheme(v);
    } else if (key === "font_size") {
      applyFontSize(value);
    } else if (key === "language") {
      applyLanguage(value);
    }
  };

  // Global sampling defaults shown in the Generation group (temperature/top_p/max_tokens)
  const temperature = Number(form.temperature ?? 0.7);
  const topP = Number(form.top_p ?? 0.9);
  const maxTokens = Number(form.max_tokens ?? 512);

  return (
    <div className="space-y-7 [&>div+div]:border-t [&>div+div]:border-border/60 [&>div+div]:pt-7">
      {/* Generation — saved defaults for every chat request (request overrides win) */}
      <div className="space-y-4">
        <h3 className="text-sm font-semibold text-foreground uppercase tracking-wider">
          Generation
        </h3>

        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <div>
            <Label className="text-sm text-foreground">Temperature</Label>
            <p className="text-xs text-muted-foreground">{temperature.toFixed(1)} — lower is focused, higher is creative</p>
          </div>
          <Slider
            className="w-[160px] shrink-0"
            min={0}
            max={2}
            step={0.1}
            value={[temperature]}
            onValueChange={(v) => update("temperature", v[0])}
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <div>
            <Label className="text-sm text-foreground">Top P</Label>
            <p className="text-xs text-muted-foreground">{topP.toFixed(2)}</p>
          </div>
          <Slider
            className="w-[160px] shrink-0"
            min={0}
            max={1}
            step={0.05}
            value={[topP]}
            onValueChange={(v) => update("top_p", v[0])}
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <div>
            <Label className="text-sm text-foreground">Max Tokens</Label>
            <p className="text-xs text-muted-foreground">Default reply length cap</p>
          </div>
          <Input
            type="number"
            className="w-[160px] shrink-0 bg-card border-input"
            min={1}
            max={32768}
            value={maxTokens}
            onChange={(e) =>
              update("max_tokens", parseInt(e.target.value) || 512)
            }
          />
        </div>
      </div>

      {/* Appearance */}
      <div className="space-y-4">
        <h3 className="text-sm font-semibold text-foreground uppercase tracking-wider">
          Appearance
        </h3>

        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <Label className="text-sm text-foreground">Theme</Label>
          <Select value={form.theme} onValueChange={(v) => update("theme", v)}>
            <SelectTrigger className="w-[160px] shrink-0 bg-card border-input">
              <SelectValue />
            </SelectTrigger>
            <SelectContent className="bg-card border-input">
              <SelectItem value="dark">Dark</SelectItem>
              <SelectItem value="light">Light</SelectItem>
              <SelectItem value="system">System</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <Label className="text-sm text-foreground">Language</Label>
          <Select
            value={form.language}
            onValueChange={(v) => update("language", v)}
          >
            <SelectTrigger className="w-[160px] shrink-0 bg-card border-input">
              <SelectValue />
            </SelectTrigger>
            <SelectContent className="bg-card border-input">
              <SelectItem value="en">English</SelectItem>
              <SelectItem value="es">Spanish</SelectItem>
              <SelectItem value="fr">French</SelectItem>
              <SelectItem value="de">German</SelectItem>
              <SelectItem value="ja">Japanese</SelectItem>
              <SelectItem value="zh">Chinese</SelectItem>
              <SelectItem value="hi">Hindi</SelectItem>
              <SelectItem value="ar">Arabic</SelectItem>
              <SelectItem value="pt">Portuguese</SelectItem>
              <SelectItem value="ru">Russian</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <div>
            <Label className="text-sm text-foreground">Font Size</Label>
            <p className="text-xs text-muted-foreground">{form.font_size}px</p>
          </div>
          <Slider
            className="w-[160px] shrink-0"
            min={10}
            max={24}
            step={1}
            value={[form.font_size]}
            onValueChange={(v) => update("font_size", v[0])}
          />
        </div>
      </div>

      {/* Runtime */}
      <div className="space-y-4">
        <h3 className="text-sm font-semibold text-foreground uppercase tracking-wider">
          Runtime
        </h3>

        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <Label className="text-sm text-foreground">Default Mode</Label>
          <Select
            value={form.default_mode}
            onValueChange={(v) => update("default_mode", v)}
          >
            <SelectTrigger className="w-[160px] shrink-0 bg-card border-input">
              <SelectValue />
            </SelectTrigger>
            <SelectContent className="bg-card border-input">
              <SelectItem value="auto">Auto</SelectItem>
              <SelectItem value="fullram">Full RAM</SelectItem>
              <SelectItem value="layerstream">Layer Stream (Experimental)</SelectItem>
              <SelectItem value="cloud">Cloud API (Online)</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <div>
            <Label className="text-sm text-foreground">Max Context Length</Label>
            <p className="text-xs text-muted-foreground">
              {form.max_context_length.toLocaleString()} tokens
            </p>
          </div>
          <Input
            type="number"
            className="w-[160px] shrink-0 bg-card border-input"
            min={512}
            max={131072}
            step={512}
            value={form.max_context_length}
            onChange={(e) =>
              update("max_context_length", parseInt(e.target.value) || 4096)
            }
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <div>
            <Label className="text-sm text-foreground">Idle Auto-Unload (minutes)</Label>
            <p className="text-xs text-muted-foreground">0 = off. Unloads the model after idle time.</p>
          </div>
          <Input
            type="number"
            className="w-[160px] shrink-0 bg-card border-input"
            min={0}
            max={1440}
            step={1}
            value={Number(form.idle_unload_minutes ?? 0)}
            onChange={(e) => update("idle_unload_minutes", Math.max(0, parseInt(e.target.value) || 0))}
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <div>
            <Label className="text-sm text-foreground">Startup Model</Label>
            <p className="text-xs text-muted-foreground">Not auto-loaded on startup — use Load in Models.</p>
          </div>
          <Input
            className="w-[220px] shrink-0 bg-card border-input"
            placeholder="e.g. llama3:8b"
            value={form.startup_model || ""}
            onChange={(e) => update("startup_model", e.target.value)}
          />
        </div>
      </div>

      {/* Behavior */}
      <div className="space-y-4">
        <h3 className="text-sm font-semibold text-foreground uppercase tracking-wider">
          Behavior
        </h3>

        {[
          {
            key: "auto_start_backend",
            label: "Auto-start backend",
            desc: "Start inference server automatically",
          },
          {
            key: "minimize_to_tray",
            label: "Minimize to tray",
            desc: "Keep running in system tray",
          },
          {
            key: "show_status_bar",
            label: "Show status bar",
            desc: "Display model and system info",
          },
          {
            key: "enable_notifications",
            label: "Enable notifications",
            desc: "Desktop notifications for events",
          },
          {
            key: "stream_responses",
            label: "Stream responses",
            desc: "Show tokens as they generate",
          },
          {
            key: "show_token_speed",
            label: "Show token speed",
            desc: "Display tokens per second",
          },
          {
            key: "send_on_enter",
            label: "Send on Enter",
            desc: "Press Enter to send messages",
          },
          {
            key: "enable_sounds",
            label: "Enable sounds",
            desc: "Play audio feedback",
          },
          {
            key: "auto_save_sessions",
            label: "Auto-save sessions",
            desc: "Automatically save chat history",
          },
        ].map(({ key, label, desc }) => (
          <div key={key} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
            <div>
              <Label className="text-sm text-foreground">{label}</Label>
              <p className="text-xs text-muted-foreground">{desc}</p>
            </div>
            <Switch
              checked={form[key as keyof typeof form] as boolean}
              onCheckedChange={(v) => update(key, v)}
            />
          </div>
        ))}
      </div>

      <Button
        onClick={() => onSave(form)}
        className="w-full bg-primary hover:bg-primary/90"
      >
        <Save className="h-4 w-4 mr-2" />
        Save General Settings
      </Button>
    </div>
  );
}