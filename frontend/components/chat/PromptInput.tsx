'use client';

import { useState, useRef, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { Button } from '@/components/ui/button';
import NextImage from 'next/image';
import { Textarea } from '@/components/ui/textarea';
import { api } from '@/lib/api';
import { useStore } from '@/store';
import { toast } from '@/components/ui/use-toast';
import { Send, X, PencilLine, Plus, Loader2, UploadCloud, X as XIcon, FileText, RefreshCw } from 'lucide-react';
import { cn } from '@/lib/utils';
import { useSettingsStore } from '@/store/settings';
import type { DocumentAttachment } from '@/types';

const MAX_UPLOAD_SIZE = 20 * 1024 * 1024; // 20MB — matches POST /v1/files
const FILE_TYPES = ['.pdf', '.docx', '.txt', '.png', '.jpg', '.jpeg'];
const IMAGE_TYPES = ['.png', '.jpg', '.jpeg'];

interface AttachmentDraft {
  localId: string;
  file: File;
  filename: string;
  size: number;
  thumbnail?: string;
  status: 'uploading' | 'parsing' | 'ready' | 'error';
  progress: number;
  fileId?: string;
  type?: string;
  preview?: string;
  warning?: string;
  error?: string;
}

interface PromptInputProps {
  onSend: (message: string, images?: never, documents?: DocumentAttachment[]) => void;
  disabled?: boolean;
  externalValue?: string;
  editing?: boolean;
  onCancelEdit?: () => void;
  onDocumentAdded?: () => void;
  onUploadSuggestion?: (filename: string) => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

async function makeThumbnail(file: File): Promise<string | undefined> {
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, 96 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext('2d');
    if (!context) {
      bitmap.close();
      return undefined;
    }
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    return canvas.toDataURL('image/jpeg', 0.8);
  } catch {
    return undefined;
  }
}

export function PromptInput({ onSend, disabled, externalValue, editing, onCancelEdit, onDocumentAdded, onUploadSuggestion }: PromptInputProps) {
  const [input, setInput] = useState('');
  const currentModel = useStore((s) => s.currentModel);
  const isSmallModel = currentModel.toLowerCase().includes('0.5b');
  const [dragging, setDragging] = useState(false);
  const [attachments, setAttachments] = useState<AttachmentDraft[]>([]);
  const containerRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Load an externally-provided value (edit mode) into the textarea; clear
  // when edit mode ends. Keyed on `editing` too so re-editing the same message
  // (identical externalValue) still re-populates after a cancel.
  const externalKey = `${editing ? '1' : '0'}:${externalValue ?? ''}`;
  const [prevExternalKey, setPrevExternalKey] = useState(externalKey);
  if (externalKey !== prevExternalKey) {
    setPrevExternalKey(externalKey);
    setInput(externalValue ?? '');
  }
  useEffect(() => {
    if (externalValue !== undefined) textareaRef.current?.focus();
  }, [externalValue, editing]);

  const updateAttachment = useCallback((localId: string, patch: Partial<AttachmentDraft>) => {
    setAttachments((previous) => previous.map((a) => (a.localId === localId ? { ...a, ...patch } : a)));
  }, []);

  const uploadAttachment = useCallback(async (draft: AttachmentDraft) => {
    updateAttachment(draft.localId, { status: 'uploading', progress: 0, error: undefined });
    try {
      const result = await api.uploadFile(draft.file, (progress) => {
        setAttachments((previous) => previous.map((a) => (a.localId === draft.localId
          ? { ...a, progress, status: progress >= 100 ? 'parsing' : 'uploading' }
          : a)));
      });
      updateAttachment(draft.localId, {
        status: 'ready',
        progress: 100,
        fileId: result.file_id,
        type: result.type,
        preview: result.preview,
        warning: result.warning ?? undefined,
      });
      if (result.mode === 'rag') onDocumentAdded?.();
      onUploadSuggestion?.(result.filename);
    } catch (error) {
      updateAttachment(draft.localId, {
        status: 'error',
        error: error instanceof Error ? error.message : String(error),
      });
    }
  }, [onDocumentAdded, onUploadSuggestion, updateAttachment]);

  const uploadFiles = async (files: File[]) => {
    if (!files.length || disabled) return;
    for (const file of files) {
      const ext = '.' + file.name.split('.').pop()?.toLowerCase();
      if (!FILE_TYPES.includes(ext)) {
        toast({ title: 'Unsupported file type', description: `Unsupported file: ${file.name}. Use PDF, DOCX, TXT, PNG, JPG or JPEG.`, variant: 'destructive' });
        continue;
      }
      if (file.size === 0) {
        toast({ title: 'Empty file', description: `${file.name} is empty.`, variant: 'destructive' });
        continue;
      }
      if (file.size > MAX_UPLOAD_SIZE) {
        toast({ title: 'File too large', description: `${file.name} exceeds the 20MB limit.`, variant: 'destructive' });
        continue;
      }
      const thumbnail = IMAGE_TYPES.includes(ext) ? await makeThumbnail(file) : undefined;
      const draft: AttachmentDraft = {
        localId: crypto.randomUUID(),
        file,
        filename: file.name,
        size: file.size,
        thumbnail,
        status: 'uploading',
        progress: 0,
      };
      setAttachments((previous) => [...previous, draft]);
      void uploadAttachment(draft);
    }
  };

  const handleSubmit = () => {
    const ready = attachments.filter((a) => a.status === 'ready' && a.fileId);
    const hasPending = attachments.some((a) => a.status !== 'ready');
    if (disabled || hasPending || (!input.trim() && ready.length === 0)) return;
    onSend(
      input.trim(),
      undefined,
      ready.length > 0
        ? ready.map((a) => ({
            fileId: a.fileId,
            filename: a.filename,
            size: a.size,
            type: a.type,
            preview: a.preview,
            thumbnail: a.thumbnail,
            warning: a.warning,
          }))
        : undefined,
    );
    setInput('');
    setAttachments([]);
  };

  const handleFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    e.target.value = ''; // allow re-selecting the same file
    await uploadFiles(files);
  };

  const removeAttachment = (localId: string) =>
    setAttachments((previous) => previous.filter((a) => a.localId !== localId));

  // ponytail: native HTML5 drag-drop via React props (no library, no stale
  // closures — synthetic events always use the latest render's handlers).
  const handleDragEnter = (e: React.DragEvent) => { e.preventDefault(); e.stopPropagation(); if (!disabled) setDragging(true); };
  const handleDragOver = (e: React.DragEvent) => { e.preventDefault(); e.stopPropagation(); if (!disabled) setDragging(true); };
  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault(); e.stopPropagation();
    if (!containerRef.current?.contains(e.relatedTarget as Node)) setDragging(false);
  };
  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault(); e.stopPropagation();
    setDragging(false);
    const files = Array.from(e.dataTransfer.files ?? []);
    if (files.length) void uploadFiles(files);
  };

  const handlePaste = (e: React.ClipboardEvent) => {
    const images = Array.from(e.clipboardData?.files ?? [])
      .filter((file) => file.type === 'image/png' || file.type === 'image/jpeg');
    if (!images.length) return;
    e.preventDefault();
    const named = images.map((file, index) => {
      if (file.name) return file;
      const ext = file.type === 'image/png' ? 'png' : 'jpg';
      return new File([file], `pasted-image-${Date.now()}-${index}.${ext}`, { type: file.type });
    });
    void uploadFiles(named);
  };

  // send_on_enter is a real setting: off = Enter inserts a newline,
  // Ctrl/Cmd+Enter sends. On = Enter sends, Shift+Enter newline (default).
  const sendOnEnter = useSettingsStore((s) => (s.settings?.general as Record<string, unknown> | undefined)?.send_on_enter !== false);
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (sendOnEnter) {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleSubmit();
      }
    } else if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      handleSubmit();
    }
  };

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 200)}px`;
    }
  }, [input]);

  const hasPending = attachments.some((a) => a.status !== 'ready');
  const hasImages = attachments.some((a) => a.status === 'ready' && a.thumbnail);
  const canSend = !disabled && !hasPending && (Boolean(input.trim()) || attachments.some((a) => a.status === 'ready'));
  const isUploading = attachments.some((a) => a.status === 'uploading' || a.status === 'parsing');

  return (
    <div
      ref={containerRef}
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      onPaste={handlePaste}
      className={cn(
        'relative flex flex-col gap-2 bg-background border shadow-sm rounded-2xl p-2 transition-all',
        dragging
          ? 'border-primary ring-2 ring-primary/30 bg-primary/5 scale-[1.01]'
          : 'border-border focus-within:ring-2 focus-within:ring-primary/20 focus-within:border-primary'
      )}
    >
      {dragging && (
        <div className="pointer-events-none absolute inset-0 z-10 rounded-2xl flex items-center justify-center bg-primary/10 backdrop-blur-[1px]">
          <span className="text-sm font-medium text-primary flex items-center gap-2">
            <UploadCloud className="h-4 w-4" />
            Drop files to attach
          </span>
        </div>
      )}
      {editing && (
        <div className="flex items-center justify-between px-1 pt-0.5">
          <span className="text-[11px] font-medium text-primary/80 flex items-center gap-1.5">
            <PencilLine className="h-3 w-3" />
            Editing message — send to re-run
          </span>
          <button
            onClick={onCancelEdit}
            className="text-[11px] text-muted-foreground hover:text-foreground flex items-center gap-1 transition-colors"
            title="Cancel edit"
            aria-label="Cancel edit"
          >
            <X className="h-3 w-3" />
            Cancel
          </button>
        </div>
      )}
      {/* 0.5B is quick mode: hint a stronger model when files are attached */}
      {isSmallModel && attachments.some((a) => a.status === 'ready') && (
        <div className="mx-2 mt-1 flex items-center justify-between gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-700 dark:text-amber-400">
          <span>
            0.5B is quick mode — weak at documents. For PDFs, DOCX and images, load
            Qwen2.5 1.5B-Instruct or 3B-Instruct.
          </span>
          <Link href="/models" className="shrink-0 font-medium underline underline-offset-2">
            Models
          </Link>
        </div>
      )}
      {/* Attachment chips: progress, parsing, ready, error + retry */}
      {attachments.length > 0 && (
        <div className="flex flex-wrap gap-2 px-2 py-1">
          {attachments.map((attachment) => (
            <div
              key={attachment.localId}
              className={cn(
                'flex max-w-full items-center gap-2 rounded-lg border bg-muted/40 px-2 py-1 text-xs',
                attachment.status === 'error' ? 'border-destructive/50' : 'border-border',
              )}
            >
              {attachment.thumbnail ? (
                <NextImage
                  src={attachment.thumbnail}
                  alt={attachment.filename}
                  width={32}
                  height={32}
                  unoptimized
                  className="h-8 w-8 rounded object-cover border border-border/50"
                />
              ) : (
                <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
              )}
              <div className="min-w-0">
                <div className="max-w-48 truncate font-medium">{attachment.filename}</div>
                <div className="text-[10px] text-muted-foreground">
                  {formatBytes(attachment.size)}
                  {' · '}
                  {attachment.status === 'uploading' && `Uploading ${attachment.progress}%`}
                  {attachment.status === 'parsing' && 'Reading file…'}
                  {attachment.status === 'ready' && (attachment.warning ? `Ready · ${attachment.warning}` : 'Ready')}
                  {attachment.status === 'error' && 'Error'}
                </div>
                {attachment.status === 'error' && (
                  <div className="mt-0.5 max-w-56 text-[10px] text-destructive">
                    {attachment.error}
                    <button
                      onClick={() => void uploadAttachment(attachment)}
                      className="ml-1 inline-flex items-center gap-0.5 font-medium underline hover:no-underline"
                      title="Retry upload"
                    >
                      <RefreshCw className="h-2.5 w-2.5" />
                      Retry
                    </button>
                  </div>
                )}
              </div>
              <button
                onClick={() => removeAttachment(attachment.localId)}
                className="rounded p-0.5 text-muted-foreground hover:text-destructive"
                aria-label={`Remove ${attachment.filename}`}
              >
                <XIcon className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}
      <div className="flex items-end gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,.txt,.png,.jpg,.jpeg"
            multiple
            className="hidden"
            onChange={handleFile}
          />
          <Button
            onClick={() => fileInputRef.current?.click()}
            disabled={disabled}
            size="icon"
            variant="ghost"
            className="h-9 w-9 shrink-0 rounded-xl text-muted-foreground hover:text-primary hover:bg-primary/10 transition-colors"
            title={isUploading ? 'Uploading...' : 'Add a document or image to chat'}
            aria-label={isUploading ? 'Uploading document' : 'Add a document or image to chat'}
          >
            {isUploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
          </Button>
          <Textarea
            ref={textareaRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Message the model... (Shift+Enter for newline)"
            disabled={disabled}
            className="min-h-[44px] max-h-[200px] resize-none border-0 focus-visible:ring-0 shadow-none px-3 py-3 bg-transparent w-full text-[15px]"
            rows={1}
          />
          <div className="flex-shrink-0 h-11 flex items-center mb-[2px]">
            <Button
              onClick={handleSubmit}
              disabled={!canSend}
              size="icon"
              title={hasPending ? 'Wait until attachments are ready' : 'Send'}
              className={cn(
                "h-9 w-9 rounded-xl transition-all duration-300",
                canSend || hasImages
                  ? "bg-primary text-primary-foreground hover:bg-primary/90 shadow-md scale-100"
                  : "bg-muted text-muted-foreground scale-95 opacity-50"
              )}
            >
              <Send className={cn("h-4 w-4", canSend && "ml-0.5")} />
            </Button>
          </div>
        </div>
    </div>
  );
}
