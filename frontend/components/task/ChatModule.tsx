'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { ChatWindow } from '@/components/chat/ChatWindow';
import { PromptInput } from '@/components/chat/PromptInput';
import { Button } from '@/components/ui/button';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog';
import { useChat } from '@/hooks/useChat';
import { useSettingsStore } from '@/store/settings';
import { useStore } from '@/store';
import { api } from '@/lib/api';
import { toast } from '@/components/ui/use-toast';
import { Download, Trash2, FileText, X, Sparkles, Square, Cloud } from 'lucide-react';
import { errMsg } from '@/lib/utils';
import { motion, AnimatePresence } from 'framer-motion';
import { AgentSelector } from '@/components/chat/AgentSelector';
import { ConversationMenu } from '@/components/chat/ConversationMenu';
import type { Agent, DocumentAttachment, ImageAttachment } from '@/types';

interface RAGDoc {
  id: string;
  filename: string;
  chunks: number;
  created_at: string;
}

interface ChatModuleProps {
  taskType: string;
  model: string;
  /** Deep-link from Documents: auto-sends an ask-about query once on mount. */
  initialAsk?: string;
}

export function ChatModule({ model, initialAsk }: ChatModuleProps) {
  const autoAskSent = useRef(false);
  const { systemStatus } = useStore();
  // Cloud models are "<provider_id>/<model_id>" — show "Online · model" and
  // hide the internal provider id from the chat UI.
  const isCloud = systemStatus?.current_mode === 'cloud';
  const providerId = model.includes('/') ? model.split('/')[0] : '';
  const cloudLabel = isCloud
    ? `Online · ${model.includes('/') ? model.split('/').slice(1).join('/') : model}`
    : model;
  const displayModel = cloudLabel;
  const {
    messages,
    isLoading,
    tokenSpeed,
    conversations,
    activeConversationId,
    activeAgentId,
    sendMessage,
    editAndResend,
    regenerate,
    stop,
    clearMessages,
    newConversation,
    openConversation,
    renameThread,
    deleteThread,
    selectAgent,
    reconcileAgents,
    exportChat,
  } = useChat();
  const general = useSettingsStore((s) => s.settings?.general) as Record<string, unknown> | undefined;
  const showTokenSpeed = general?.show_token_speed !== false;
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [docs, setDocs] = useState<RAGDoc[]>([]);
  const [suggestion, setSuggestion] = useState<string | null>(null);
  const [prefillText, setPrefillText] = useState<string | undefined>(undefined);
  const [providerName, setProviderName] = useState<string | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);

  // Agents drive the selector; a deleted agent must not stay bound to a
  // restored conversation, so reconcile the saved threads against this list.
  const refreshAgents = useCallback(async () => {
    try {
      const list = (await api.listAgents()) || [];
      setAgents(list);
      reconcileAgents(list);
    } catch {
      // backend unreachable — the selector simply stays empty, chat still works
    }
  }, [reconcileAgents]);

  useEffect(() => {
    refreshAgents();
  }, [refreshAgents]);

  // Agents are edited in Settings; refetch when that dialog closes.
  const settingsOpen = useStore((s) => s.settingsOpen);
  const settingsWasOpen = useRef(false);
  useEffect(() => {
    if (settingsWasOpen.current && !settingsOpen) refreshAgents();
    settingsWasOpen.current = Boolean(settingsOpen);
  }, [settingsOpen, refreshAgents]);

  const activeAgent = agents.find((a) => a.id === activeAgentId) || null;

  // Listen for send events from empty-state suggestion cards (one-click send)
  useEffect(() => {
    const handler = (e: Event) => {
      // Guarded: this path bypasses PromptInput's disabled state, so a
      // suggestion click mid-generation must not queue a second request.
      if (isLoading) return;
      const text = (e as CustomEvent<string>).detail;
      if (text) sendMessage(text);
    };
    window.addEventListener('chat:send', handler);
    return () => window.removeEventListener('chat:send', handler);
  }, [sendMessage, isLoading]);

  // The RAG index is global and chat queries it (use_rag: true), so the chips
  // mirror the full index. Load on mount, silently refresh after uploads.
  const refreshDocs = useCallback(async () => {
    try {
      const res = await api.listDocuments();
      setDocs(res.documents || []);
    } catch {
      // backend unreachable — chips stay empty, chat still works
    }
  }, []);

  useEffect(() => {
    refreshDocs();
  }, [refreshDocs]);

  // Deep-link from Documents (/console?ask=<file>): send the question once
  // when the chat mounts. Ref-guarded so React StrictMode's double-mount can't
  // fire it twice.
  useEffect(() => {
    if (initialAsk && !autoAskSent.current) {
      autoAskSent.current = true;
      toast({
        title: `Asking about '${initialAsk}'...`,
        description: 'Your question was sent automatically.',
      });
      sendMessage(`Ask about '${initialAsk}'`);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleUploadSuggestion = (filename: string) => {
    setSuggestion(filename);
  };

  const handleAskAboutDoc = () => {
    if (!suggestion) return;
    handleSend(`Ask about '${suggestion}'`);
    setSuggestion(null);
  };

  const handleDeleteDoc = async (docId: string, filename: string) => {
    if (!window.confirm(`Remove "${filename}" from the chat index? This deletes it from the RAG store.`)) return;
    try {
      await api.deleteDocument(docId);
      setDocs((prev) => prev.filter((d) => d.id !== docId));
      toast({ title: 'Document removed', description: filename });
    } catch (error) {
      toast({ title: 'Remove failed', description: errMsg(error), variant: 'destructive' });
    }
  };

  const handleSend = (text: string, images?: ImageAttachment[], documents?: DocumentAttachment[]) => {
    setPrefillText(undefined);
    if (editingIndex !== null) {
      editAndResend(editingIndex, text);
      setEditingIndex(null);
    } else {
      sendMessage(text, images, documents);
    }
  };

  useEffect(() => {
    if (!model.includes('/')) return;
    let cancelled = false;
    api
      .listCloudProviders()
      .then((res) => {
        if (cancelled) return;
        const p = (res.providers || []).find((x) => x.id === providerId);
        if (p) setProviderName(p.name);
      })
      .catch(() => {
        if (!cancelled) setProviderName(null);
      });
    return () => {
      cancelled = true;
    };
  }, [model, providerId]);

  const handleClear = () => {
    clearMessages();
    setEditingIndex(null);
    setSuggestion(null);
  };

  // An agent selected into a thread that already has messages starts a new
  // conversation, so the two personas never share instructions or history.
  const handleSelectAgent = (id: string | null) => {
    const startedFresh = selectAgent(id);
    setEditingIndex(null);
    setSuggestion(null);
    if (startedFresh) {
      const agent = agents.find((a) => a.id === id);
      toast({
        title: `New conversation with ${agent?.name ?? 'the default assistant'}`,
        description: 'Your previous messages stay in their own conversation.',
      });
    }
  };

  const handleNewConversation = () => {
    newConversation(activeAgentId);
    setEditingIndex(null);
    setSuggestion(null);
  };

  const handleEditMessage = useCallback((index: number) => {
    setEditingIndex(index);
  }, []);

  const handleRegenerate = useCallback(() => {
    setEditingIndex(null);
    regenerate();
  }, [regenerate]);

  const handleExport = () => {
    const fmt = String(
      (useSettingsStore.getState().settings?.data_controls as Record<string, unknown> | undefined)?.export_format || 'markdown'
    );
    toast({
      title: 'Exporting conversation',
      description: `Saving chat as ${fmt.toUpperCase()}.`,
    });
    exportChat();
  };

  return (
    <div className="flex flex-col flex-1 min-h-0 bg-background rounded-b-2xl">
      {/* Identity + conversation bar: who answers, and which thread is open */}
      <div className="flex flex-wrap items-center gap-1.5 px-4 py-2 border-b border-border/40">
        <AgentSelector
          agents={agents}
          agentId={activeAgentId}
          onSelect={handleSelectAgent}
          activeModel={model}
          disabled={isLoading}
        />
        <ConversationMenu
          conversations={conversations}
          activeId={activeConversationId}
          onNew={handleNewConversation}
          onOpen={openConversation}
          onRename={renameThread}
          onDelete={deleteThread}
          disabled={isLoading}
        />
        {messages.length > 0 && (
          <div className="ml-auto flex items-center gap-1">
          <span className="text-[11px] text-muted-foreground mr-1">{messages.length} message{messages.length !== 1 ? 's' : ''}</span>
          <Button
            variant="ghost"
            size="sm"
            onClick={handleExport}
            disabled={isLoading}
            className="h-7 px-2.5 text-xs text-muted-foreground hover:text-foreground hover:bg-muted/60"
            title="Export conversation as markdown"
          >
            <Download className="h-3.5 w-3.5 mr-1" />
            Export
          </Button>
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button
                variant="ghost"
                size="sm"
                disabled={isLoading}
                className="h-7 px-2.5 text-xs text-muted-foreground hover:text-destructive hover:bg-destructive/10"
                title="Start a new chat"
              >
                <Trash2 className="h-3.5 w-3.5 mr-1" />
                New chat
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent size="sm">
              <AlertDialogHeader>
                <AlertDialogTitle>Start a new chat?</AlertDialogTitle>
                <AlertDialogDescription>
                  This permanently deletes the current conversation and its saved
                  history from this browser.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction
                  variant="destructive"
                  onClick={handleClear}
                >
                  New chat
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
          </div>
        )}
      </div>

      <div className="flex-1 flex flex-col overflow-hidden min-h-0">
        <ChatWindow
          messages={messages}
          isLoading={isLoading}
          editingIndex={editingIndex}
          onEditMessage={handleEditMessage}
          onRegenerate={handleRegenerate}
          modelName={displayModel}
          tokenSpeed={tokenSpeed}
          showTokenSpeed={showTokenSpeed}
          agentName={activeAgent?.name}
          agentRole={activeAgent ? activeAgent.job_title || activeAgent.role.replace(/_/g, ' ') : undefined}
          agentWelcome={activeAgent?.welcome_message || undefined}
        />
      </div>

      <div className="p-4 mx-auto w-full max-w-5xl bg-gradient-to-t from-background via-background to-transparent pt-6 shrink-0">
        {/* RAG documents attached to this chat — removable chips */}
        {docs.length > 0 && (
          <div className="mb-1.5 flex flex-wrap items-center gap-1">
            {docs.map((doc) => (
              <span
                key={doc.id}
                className="inline-flex items-center gap-1 rounded-full bg-primary/8 border border-primary/15 pl-2 pr-1 py-0.5 text-[11px] text-primary/80 hover:bg-primary/12 transition-colors"
                title={`${doc.filename} — ${doc.chunks} chunk${doc.chunks !== 1 ? 's' : ''}`}
              >
                <FileText className="h-3 w-3" />
                <span className="max-w-[160px] truncate font-medium">{doc.filename}</span>
                <button
                  onClick={() => handleDeleteDoc(doc.id, doc.filename)}
                  disabled={isLoading}
                  className="rounded-full p-0.5 text-primary/50 hover:text-destructive hover:bg-destructive/10 transition-colors disabled:opacity-40"
                  title={`Remove ${doc.filename}`}
                  aria-label={`Remove ${doc.filename}`}
                >
                  <X className="h-2.5 w-2.5" />
                </button>
              </span>
            ))}
          </div>
        )}
        {/* One-shot suggestion after an upload — click to ask, X to dismiss */}
        <AnimatePresence>
          {suggestion && (
            <motion.div
              initial={{ opacity: 0, y: 6, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 6, scale: 0.97 }}
              transition={{ duration: 0.2, ease: 'easeOut' }}
              className="mb-2 flex items-center gap-1.5"
            >
              <button
                onClick={handleAskAboutDoc}
                disabled={isLoading}
                className="inline-flex items-center gap-1.5 rounded-full bg-brand-accent/10 border border-brand-accent/30 pl-2.5 pr-2 py-1 text-xs text-brand-accent hover:bg-brand-accent/20 transition-colors disabled:opacity-40"
                title={`Ask the model about '${suggestion}'`}
              >
                <Sparkles className="h-3 w-3" />
                <span className="max-w-[220px] truncate font-medium">Ask about &apos;{suggestion}&apos;</span>
              </button>
              <button
                onClick={() => setSuggestion(null)}
                className="rounded-full p-0.5 text-muted-foreground hover:text-foreground hover:bg-muted/60 transition-colors"
                title="Dismiss suggestion"
                aria-label="Dismiss suggestion"
              >
                <X className="h-3 w-3" />
              </button>
            </motion.div>
          )}
        </AnimatePresence>
        <div className="flex items-center justify-between gap-2 mb-1.5 px-1">
          {isLoading && (
            <Button
              variant="ghost"
              size="sm"
              onClick={stop}
              className="h-7 px-2.5 text-xs text-destructive hover:bg-destructive/10 hover:text-destructive"
              title="Stop generating"
            >
              <Square className="h-3 w-3 mr-1 fill-current" />
              Stop
            </Button>
          )}
        </div>
        <PromptInput
          onSend={handleSend}
          disabled={isLoading}
          externalValue={editingIndex !== null ? messages[editingIndex]?.content : prefillText}
          editing={editingIndex !== null}
          onCancelEdit={() => { setEditingIndex(null); setPrefillText(undefined); }}
          onDocumentAdded={refreshDocs}
          onUploadSuggestion={handleUploadSuggestion}
        />
        <div className="text-center mt-2 text-[11px] text-muted-foreground/60">
          {isCloud && providerName ? (
            <span className="inline-flex items-center gap-1">
              <Cloud className="h-3 w-3" />
              Answering via {providerName}
            </span>
          ) : (
            'AI can make mistakes. Verify important information.'
          )}
        </div>
      </div>
    </div>
  );
}
