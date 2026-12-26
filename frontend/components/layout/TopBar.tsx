'use client';

import { useEffect, useState } from 'react';
import { AnimatedNumber } from '@/components/ui/animated-number';
import Link from 'next/link';
import { Badge } from '@/components/ui/badge';
import { Separator } from '@/components/ui/separator';
import { useStore } from '@/store';
import { useMetrics } from '@/hooks/useMetrics';
import { useSettingsStore } from '@/store/settings';
import { api } from '@/lib/api';
import type { ModelLifecycleStatus } from '@/types';
import { Circle, Cpu, MemoryStick, PanelLeft } from 'lucide-react';

const STATE_STYLES: Record<string, string> = {
  ready: 'default',
  loading: 'secondary',
  unloading: 'secondary',
  unloaded: 'outline',
};

export function TopBar() {
  const { systemStatus, toggleSidebar } = useStore();
  const { metrics, connected } = useMetrics();
  // show_status_bar=false hides the live metrics strip (model row stays).
  const showStatusBar =
    (useSettingsStore((s) => s.settings?.general) as Record<string, unknown> | undefined)?.show_status_bar !== false;
  const [lifecycle, setLifecycle] = useState<ModelLifecycleStatus | null>(null);

  useEffect(() => {
    let alive = true;
    const fetchStatus = async () => {
      try {
        const status = await api.getModelStatus();
        if (alive) setLifecycle(status);
      } catch {
        // backend unreachable — keep last known state
      }
    };
    fetchStatus();
    const timer = setInterval(fetchStatus, 3000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);

  const modelState = lifecycle?.state
    ?? (systemStatus?.model_loaded ? 'ready' : 'unloaded');
  const isReady = modelState === 'ready' && (lifecycle?.loaded ?? systemStatus?.model_loaded);
  const displayModel = lifecycle?.model ?? systemStatus?.current_model;
  const displayMode = lifecycle?.mode ?? systemStatus?.current_mode;

  return (
    <header className="h-16 border-b bg-card px-6 flex items-center justify-between shrink-0">
      {/* Status */}
      <div className="flex items-center gap-4">
        <button
          onClick={toggleSidebar}
          title="Toggle sidebar (Ctrl+B)"
          aria-label="Toggle sidebar"
          className="p-1.5 -ml-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
        >
          <PanelLeft className="h-5 w-5" />
        </button>
        <div className="flex items-center gap-2">
          <Circle
            className={`h-2 w-2 ${
              isReady ? 'fill-green-500 text-green-500' : 'fill-muted text-muted'
            }`}
          />
          <span className="text-sm">
            {isReady ? (
              <>
                <span className="font-medium">{displayModel}</span>
                <span className="text-muted-foreground"> | {displayMode}</span>
              </>
            ) : modelState === 'loading' || modelState === 'unloading' ? (
              <span className="text-muted-foreground capitalize">
                {displayModel ? `${displayModel} · ` : ''}{modelState}…
              </span>
            ) : (
              <Link href="/models" className="text-muted-foreground hover:text-foreground underline-offset-2 hover:underline">
                No model loaded · Load a model
              </Link>
            )}
          </span>
          <Badge
            variant={(STATE_STYLES[modelState] ?? 'outline') as 'default' | 'secondary' | 'outline'}
            className="text-[10px] uppercase tracking-wide"
          >
            {modelState}
          </Badge>
          {lifecycle?.target_mode && lifecycle.target_mode !== lifecycle.mode && isReady && (
            <span className="text-[11px] text-muted-foreground">next load: {lifecycle.target_mode}</span>
          )}
        </div>
      </div>

      {/* Metrics */}
      <div className="flex items-center gap-4" hidden={!showStatusBar}>
        <div className="flex items-center gap-2 text-sm">
          <Cpu className="h-4 w-4 text-muted-foreground" />
          <span className={(metrics?.cpu_percent ?? 0) > 80 ? 'text-red-500' : ''}>
            <AnimatedNumber value={metrics?.cpu_percent ?? 0} format={(n) => `${n.toFixed(0)}%`} />
          </span>
        </div>

        <Separator orientation="vertical" className="h-4" />

        <div className="flex items-center gap-2 text-sm">
          <MemoryStick className="h-4 w-4 text-muted-foreground" />
          <span className={(metrics?.ram_percent ?? 0) > 80 ? 'text-red-500' : ''}>
            <AnimatedNumber value={metrics?.ram_used_gb ?? 0} format={(n) => `${n.toFixed(1)} GB`} />
          </span>
        </div>

        <Separator orientation="vertical" className="h-4" />

        <Badge variant={connected ? 'default' : 'secondary'} className="text-xs">
          {connected ? 'Connected' : 'Offline'}
        </Badge>
      </div>
    </header>
  );
}