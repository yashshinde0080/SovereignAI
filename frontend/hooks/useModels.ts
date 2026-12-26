'use client';

import { useState, useCallback } from 'react';
import { api } from '@/lib/api';
import { useStore } from '@/store';
import { useToast } from '@/components/ui/use-toast';
import { errMsg } from '@/lib/utils';
import { celebrate } from '@/lib/celebrate';
import type { CurrentModel, DownloadStatus, Model, ModelLifecycleStatus, SystemStatus } from '@/types';

interface ElectronAPI {
  showNotification?: (opts: { title: string; body: string }) => void;
}

declare global {
  interface Window {
    electronAPI?: ElectronAPI;
  }
}

export function useModels() {
  const [models, setModels] = useState<Model[]>([]);
  const [loading, setLoading] = useState(false);
  const [loadingId, setLoadingId] = useState<string | null>(null);
  const [downloadStatus, setDownloadStatus] = useState<DownloadStatus | null>(null);
  const [modelStatus, setModelStatus] = useState<ModelLifecycleStatus | null>(null);
  const { setSystemStatus, setCurrentModel, setTaskType, setIsGenerative, setExecutionMode } = useStore();
  const { toast } = useToast();

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [res, status] = await Promise.all([
        api.listModels(),
        api.getModelStatus().catch(() => null),
      ]);
      setModels(res.models || []);
      if (status) setModelStatus(status);
    } catch (error) {
      toast({
        title: 'Failed to load models',
        description: errMsg(error),
        variant: 'destructive',
      });
    } finally {
      setLoading(false);
    }
  }, [toast]);

  function notify(title: string, body: string) {
    if (typeof window !== 'undefined' && window.electronAPI?.showNotification) {
      window.electronAPI.showNotification({ title, body });
    }
  }

  const loadModel = useCallback(async (model: string, mode?: string) => {
    setLoading(true);
    setLoadingId(model);
    try {
      // Explicit load: backend picks /mode/switch target_mode when no mode given.
      await api.loadModelById(model, mode);
      const [status, lifecycle]: [SystemStatus, ModelLifecycleStatus] = await Promise.all([
        api.getSystemStatus(),
        api.getModelStatus(),
      ]);
      setSystemStatus(status);
      setModelStatus(lifecycle);

      const current: CurrentModel = await api.getCurrentModel();
      if (current.loaded) {
        setCurrentModel(current.model);
        setTaskType(current.task_type);
        setExecutionMode(current.mode as "fullram" | "layerstream" | "auto" | "cloud");
        setIsGenerative(current.is_generative);
      }

      toast({
        title: 'Model loaded',
        description: `${model} is ready for ${current.task_type?.replace(/_/g, ' ')}`,
      });
      celebrate(window.innerWidth / 2, 80);
      notify('Model loaded', `${model} is ready for inference.`);
    } catch (error) {
      toast({
        title: 'Failed to load model',
        description: errMsg(error),
        variant: 'destructive',
      });
      notify('Model load failed', errMsg(error));
    } finally {
      setLoading(false);
      setLoadingId(null);
    }
  }, [setSystemStatus, setCurrentModel, setTaskType, setIsGenerative, setExecutionMode, toast]);

  const unloadModel = useCallback(async () => {
    const activeId = useStore.getState().currentModel;
    setLoading(true);
    if (activeId) setLoadingId(activeId);
    try {
      const result = (activeId
        ? await api.unloadModelById(activeId)
        : await api.unloadModel()) as { ram_dropped_mb?: number } | undefined;
      const [status, lifecycle]: [SystemStatus, ModelLifecycleStatus] = await Promise.all([
        api.getSystemStatus(),
        api.getModelStatus(),
      ]);
      setSystemStatus(status);
      setModelStatus(lifecycle);
      setCurrentModel('');
      setTaskType('');
      setIsGenerative(false);

      const dropped = typeof result?.ram_dropped_mb === 'number'
        ? ` (RAM freed: ${result.ram_dropped_mb.toFixed(0)} MB)`
        : '';
      toast({
        title: 'Model unloaded',
        description: `System is ready${dropped}`,
      });
      if (activeId) notify('Model unloaded', `${activeId} has been unloaded.`);
    } catch (error) {
      toast({
        title: 'Failed to unload model',
        description: errMsg(error),
        variant: 'destructive',
      });
    } finally {
      setLoading(false);
      setLoadingId(null);
    }
  }, [setSystemStatus, toast, setCurrentModel, setTaskType, setIsGenerative]);

  const deleteModel = useCallback(async (model: string) => {
    try {
      await api.deleteModel(model);
      await refresh();
      toast({
        title: 'Model deleted',
        description: `${model} has been removed`,
      });
    } catch (error) {
      toast({
        title: 'Failed to delete model',
        description: errMsg(error),
        variant: 'destructive',
      });
    }
  }, [refresh, toast]);

  const downloadModel = useCallback(async (model: string, quant: string) => {
    try {
      await api.pullModel(model, quant);

      // Poll for status
      const pollStatus = async () => {
        try {
          const status = await api.getPullStatus(model);
          setDownloadStatus(status);

          if (status.status === 'downloading' || status.status === 'verifying' || status.status === 'encrypting') {
            setTimeout(pollStatus, 1000);
          } else if (status.status === 'complete') {
            await refresh();
            toast({
              title: 'Download complete',
              description: `${model} is ready to use`,
            });
            celebrate(window.innerWidth / 2, 80);
            setDownloadStatus(null);
          } else if (status.status === 'error') {
            toast({
              title: 'Download failed',
              description: status.error || 'Unknown error',
              variant: 'destructive',
            });
            setDownloadStatus(null);
          }
        } catch (error) {
          console.error('Poll error:', error);
        }
      };

      pollStatus();
    } catch (error) {
      toast({
        title: 'Failed to start download',
        description: errMsg(error),
        variant: 'destructive',
      });
    }
  }, [refresh, toast]);

  const switchMode = useCallback(async (mode: string) => {
    try {
      // Only sets target mode for the next explicit Load — never reloads.
      await api.switchMode(mode);
      setModelStatus((prev) => (prev ? { ...prev, target_mode: mode } : prev));
      toast({
        title: 'Target mode set',
        description: `${mode} will be used the next time you Load a model.`,
      });
    } catch (error) {
      toast({
        title: 'Failed to set mode',
        description: errMsg(error),
        variant: 'destructive',
      });
    }
  }, [toast]);

  return {
    models,
    loading,
    loadingId,
    modelStatus,
    refresh,
    loadModel,
    unloadModel,
    deleteModel,
    downloadModel,
    downloadStatus,
    switchMode,
  };
}
