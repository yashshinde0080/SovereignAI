"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Loader2, Play, Square, Cloud, RefreshCw, Settings, MessageSquare } from "lucide-react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useStore } from "@/store";
import { useModels } from "@/hooks/useModels";
import { errMsg } from "@/lib/utils";
import { useToast } from "@/components/ui/use-toast";
import { Skeleton } from "@/components/ui/skeleton";
import type { CloudModel } from "@/types";

interface CloudModelListProps {
  /** Bump to silently re-fetch models (e.g. after a provider is added/removed). */
  refreshKey?: number;
}

export function CloudModelList({ refreshKey = 0 }: CloudModelListProps) {
  const [models, setModels] = useState<CloudModel[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const { systemStatus, setSettingsOpen } = useStore();
  const { loading: switching, loadingId, loadModel, unloadModel } = useModels();
  const { toast } = useToast();

  // First load shows the spinner; provider-change refreshes (refreshKey) stay
  // silent — live provider fetches can take seconds and shouldn't blank the tab.
  const loadedOnce = useRef(false);
  const refresh = async (silent = false) => {
    if (!silent) setLoading(true);
    setRefreshing(true);
    try {
      const res = await api.listCloudModels();
      setModels(res.models || []);
      loadedOnce.current = true;
    } catch (error) {
      toast({
        title: "Failed to load cloud models",
        description: errMsg(error),
        variant: "destructive",
      });
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    refresh(loadedOnce.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshKey]);

  if (loading) {
    return (
      <div className="space-y-2" aria-busy="true" aria-label="Loading online models">
        <Skeleton className="h-6 w-40" />
        <Skeleton className="h-16 w-full rounded-lg" />
        <Skeleton className="h-16 w-full rounded-lg" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Cloud className="h-4 w-4 text-accent" />
          <h3 className="text-sm font-semibold">Online Models</h3>
          <Badge variant="secondary" className="text-xs">
            {models.length}
          </Badge>
        </div>
        <Button variant="ghost" size="sm" onClick={() => refresh(true)} disabled={refreshing}>
          <RefreshCw className={`h-3.5 w-3.5 mr-1 ${refreshing ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>

      {models.length === 0 ? (
        <div className="text-center py-6 text-muted-foreground border border-dashed border-border/60 rounded-lg animate-in fade-in-0 motion-reduce:animate-none">
          <p>No online models available.</p>
          <p className="text-sm mt-1 mb-3">
            Add a provider API key to use frontier models without local downloads.
          </p>
          <Button size="sm" variant="outline" onClick={() => setSettingsOpen('cloud')}>
            <Settings className="h-3.5 w-3.5 mr-1" />
            Open Settings → Cloud / Online
          </Button>
        </div>
      ) : (
        <div className="space-y-2">
          {models.map((m) => {
            // Backend expects "<provider_id>/<model_id>", not the raw provider-side id.
            const cloudId = `${m.provider_id}/${m.id}`;
            return (
            <div
              key={cloudId}
              className="flex items-center gap-3 p-3 rounded-lg border border-border/60 bg-card hover:bg-accent/40 active:scale-[0.995] transition-all duration-150 motion-reduce:transform-none"
            >
              <Cloud className="h-4 w-4 text-accent shrink-0" />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium truncate">{m.name}</span>
                  <Badge variant="outline" className="text-[10px] shrink-0">
                    {m.provider_type}
                  </Badge>
                  {systemStatus?.current_model === cloudId && (
                    <Badge className="text-[10px] bg-emerald-500/15 text-emerald-500 border-emerald-500/30 shrink-0">
                      In use
                    </Badge>
                  )}
                </div>
                <div className="text-xs text-muted-foreground mt-0.5">
                  {m.context_window ? `${m.context_window.toLocaleString()} ctx` : "context n/a"}
                  {!m.supports_streaming && " · no streaming"}
                </div>
              </div>
              {systemStatus?.current_model === cloudId ? (
                <div className="flex items-center gap-2 shrink-0">
                  <Link href="/">
                    <Button size="sm" variant="outline" className="gap-1">
                      <MessageSquare className="h-4 w-4" />
                      <span className="hidden sm:inline">Chat</span>
                    </Button>
                  </Link>
                  <Button
                    size="sm"
                    variant="destructive"
                    onClick={() => unloadModel()}
                    disabled={switching && loadingId === cloudId}
                    title="Unload this online model"
                  >
                    {switching && loadingId === cloudId ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Square className="h-4 w-4" fill="currentColor" />
                    )}
                  </Button>
                </div>
              ) : (
                <Button
                  size="sm"
                  onClick={() => loadModel(cloudId, "cloud")}
                  disabled={switching && loadingId !== null}
                  title={systemStatus?.current_model ? "Switch to this model" : "Load model"}
                >
                  {loadingId === cloudId ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Play className="h-4 w-4" />
                  )}
                  <span className="ml-1 hidden sm:inline">Load</span>
                </Button>
              )}
            </div>
            );
          })}
        </div>
      )}
    </div>
  );
}