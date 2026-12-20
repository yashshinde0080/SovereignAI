'use client';

import { useStore } from '@/store';
import { Card } from '@/components/ui/card';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { AlertCircle, Terminal } from 'lucide-react';
import Link from 'next/link';

// Import task modules
import { ChatModule } from '@/components/task/ChatModule';
import { ModeSwitcher } from '@/components/chat/ModeSwitcher';

// NOTE: the non-chat task modules (Classification/QA/MaskedLM/Vision/Audio/
// Embedding) are intentionally not rendered — no engine executes those tasks
// end-to-end, so shipping their UIs would promise features that don't work.
// The components still exist in components/task/ if an engine ever lands.

import { useEffect, Suspense } from 'react';
import { useSearchParams } from 'next/navigation';
import { api } from '@/lib/api';

// useSearchParams needs a Suspense boundary or `next build` fails prerendering
// (CSR bailout) — same pattern as the Documents page.
export default function ConsolePage() {
  return (
    <Suspense fallback={<div className="py-12 text-center text-muted-foreground">Loading console...</div>}>
      <ConsoleContent />
    </Suspense>
  );
}

function ConsoleContent() {
  const { 
    systemStatus, setSystemStatus,
    taskType, setTaskType,
    isGenerative, setIsGenerative,
    executionMode, setExecutionMode,
    currentModel, setCurrentModel 
  } = useStore();

  // Deep-link from Documents: /console?ask=<file> prefills the chat prompt.
  const searchParams = useSearchParams();
  const initialAsk = searchParams.get('ask');

  useEffect(() => {
    const syncStatus = async () => {
      try {
        const [status, current] = await Promise.all([
          api.getSystemStatus(),
          api.getCurrentModel()
        ]);
        
        setSystemStatus(status);
        if (current.loaded) {
          setCurrentModel(current.model);
          setTaskType(current.task_type);
          setExecutionMode(current.mode as "fullram" | "layerstream" | "auto" | "cloud");
          setIsGenerative(current.is_generative || current.task_type === 'causal_lm');
        }
      } catch (e) {
        console.error('Failed to sync console status:', e);
      }
    };
    
    syncStatus();
  }, [setSystemStatus, setCurrentModel, setTaskType, setExecutionMode, setIsGenerative]);

  if (!systemStatus?.model_loaded) {
    return (
      <div className="flex items-center justify-center h-full">
        <Card className="p-6 max-w-md">
          <Alert className="bg-destructive/10 border-destructive/20">
            <AlertCircle className="h-4 w-4 text-destructive" />
            <AlertDescription className="text-destructive">
              No model loaded. Sending is blocked until you load a model.
            </AlertDescription>
          </Alert>
          <Link href="/models" className="mt-4 block">
            <Button className="w-full">Load a model</Button>
          </Link>
        </Card>
      </div>
    );
  }

  // Derive active states from systemStatus if store is out of sync
  const activeTask = taskType || systemStatus?.task_type || "unknown";
  const activeModel = currentModel || systemStatus?.current_model || "Unknown Model";
  const activeMode = executionMode || systemStatus?.current_mode || "auto";
  
  // Robust generative detection (Heuristics for offline models)
  const isCausalTask = activeTask === 'causal_lm' || activeTask === 'seq2seq_lm';
  const hasChatPattern = activeModel.toLowerCase().includes('instruct') || 
                        activeModel.toLowerCase().includes('chat') || 
                        activeModel.toLowerCase().includes('llama') || 
                        activeModel.toLowerCase().includes('qwen') || 
                        activeModel.toLowerCase().includes('mistral') || 
                        activeModel.toLowerCase().includes('phi') ||
                        activeModel.toLowerCase().includes('bitnet');
                        
  const activeIsGen = isGenerative || systemStatus?.is_generative || isCausalTask || (activeTask === 'unknown' && hasChatPattern) || (activeTask === 'unknown' && activeModel !== "Unknown Model");

  return (
    <div className="flex flex-col flex-1 min-h-0 gap-4 w-full max-w-5xl mx-auto">
      {/* Top Status Bar Change */}
      <div className="flex items-center justify-between shrink-0">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <Terminal className="h-6 w-6" />
            Universal Execution Console
          </h1>
          <div className="text-sm text-muted-foreground flex items-center gap-2 mt-1">
             <span className="font-semibold px-2 py-0.5 bg-primary/10 rounded-full text-primary">Model: {activeModel}</span>
             <span className="font-semibold px-2 py-0.5 bg-secondary rounded-full text-secondary-foreground">Task: {activeIsGen && activeTask === 'unknown' ? 'Generative Chat' : activeTask.replace(/_/g, ' ')}</span>

             {activeMode === 'cloud' ? (
               <span className="font-semibold px-2 py-0.5 bg-accent/15 text-accent rounded-full">Online · Cloud API</span>
             ) : (
               <span className="font-semibold px-2 py-0.5 bg-muted rounded-full">Mode: {activeMode}</span>
             )}
          </div>
        </div>
        
        {/* Mode Switch UI — hidden for cloud models (no local engine to switch) */}
        <div className="flex items-center gap-4">
          {activeMode !== 'cloud' && <ModeSwitcher />}
        </div>
      </div>

      {/* Dynamic Task Rendering */}
      <div className="flex-1 flex flex-col min-h-0 bg-card rounded-2xl border shadow-sm overflow-hidden">
         {activeIsGen && 
            <ChatModule 
                taskType={activeTask} 
                model={activeModel} 
                initialAsk={initialAsk ?? undefined}
            />
         }
         
         {!activeIsGen && activeTask !== 'unknown' &&
            <div className="flex-1 flex flex-col justify-center items-center">
                <h2>This model&apos;s task ({activeTask}) is not executable yet. Load a chat/instruct model instead.</h2>
            </div>
         }

         {activeTask === 'unknown' && !activeIsGen && !systemStatus?.model_loaded &&
            <div className="flex-1 flex flex-col justify-center items-center opacity-50">
                <Terminal className="h-12 w-12 mb-4" />
                <h2 className="text-xl font-medium">Initializing Task Control...</h2>
                <p>Detecting model capabilities</p>
            </div>
         }

      </div>
    </div>
  );
}
