import type { MaskPrediction } from '@/lib/maskedLm';

export interface RagSource {
  /** Display name of the cited document. */
  filename: string;
  /** Vector-store document id, used to fetch chunk previews. Absent on legacy messages. */
  document_id?: string;
  /** Characters of document text actually injected into this prompt. */
  chars?: number;
  /** Pages used, e.g. ["1", "2"]. */
  pages?: string[];
  /** True when the injected document text was capped by the context budget. */
  truncated?: boolean;
}

export interface ImageAttachment {
  /** Small JPEG thumbnail; original bytes live in IndexedDB. */
  id: string;
  url: string;
  /** Original filename */
  filename: string;
  /** MIME type */
  mimeType: string;
  /** File size in bytes */
  size: number;
}

export interface DocumentAttachment {
  /** Backend /v1/files id. Legacy RAG attachments may only have documentId. */
  fileId?: string;
  documentId?: string;
  filename: string;
  size: number;
  /** Backend file kind: text | pdf | docx | image */
  type?: string;
  /** Text preview returned by POST /v1/files */
  preview?: string;
  /** Small image thumbnail data URL (for image chips/history) */
  thumbnail?: string;
  /** text | docx | pdf | pdf+ocr | vision | ocr */
  method?: string;
  /** e.g. "Text only: ..." when OCR was used instead of vision */
  warning?: string;
}

export interface UploadedFile {
  file_id: string;
  filename: string;
  type: string;
  chars: number;
  preview: string;
  size: number;
  mode: string;
  method: string;
  warning?: string | null;
}

export interface Message {
  role: 'user' | 'assistant' | 'system';
  content: string;
  /** RAG sources cited by an assistant reply (from stream rag_metadata). */
  sources?: RagSource[];
  /** Which model answered this message (from stream model_name delta). */
  model?: string;
  /** Epoch ms stamp used for data_retention expiry. Absent on legacy messages (kept). */
  ts?: number;
  /** Image attachments for multimodal messages */
  images?: ImageAttachment[];
  /** Documents indexed for RAG and attached to this message */
  documents?: DocumentAttachment[];
}

export interface Model {
  id: string;
  name: string;
  size_gb: number;
  quant: string;
  family: string;
  parameters: string;
  path: string;
  downloaded: boolean;
  modes_supported: string[];
  created_at?: string;
}

export type ModelLifecycleState = 'unloaded' | 'loading' | 'ready' | 'unloading';

export interface LoadedModelInfo {
  id: string;
  mode: string | null;
  state: ModelLifecycleState;
  size?: Record<string, unknown>;
  loaded_at?: number | null;
}

export interface ModelLifecycleStatus {
  state: ModelLifecycleState;
  loaded: boolean;
  model: string | null;
  mode: string | null;
  target_mode: string | null;
  loaded_at: number | null;
  ram_usage?: Record<string, unknown>;
  ram?: { rss_mb: number | null; available_gb: number | null };
  idle_unload_minutes: number;
  loaded_models: LoadedModelInfo[];
}

export interface SystemStatus {
  model_loaded: boolean;
  current_model: string | null;
  current_mode: string | null;
  task_type: string | null;
  is_generative: boolean;
  ram_total_gb: number;
  ram_used_gb: number;
  ram_available_gb: number;
  disk_total_gb: number;
  disk_used_gb: number;
  disk_free_gb: number;
  engine_stats: Record<string, unknown>;
}

export interface Hardware {
  cpu_name: string;
  cpu_cores: number;
  cpu_threads: number;
  has_avx2: boolean;
  has_avx512: boolean;
  ram_total_gb: number;
  gpu_name: string | null;
  gpu_vram_gb: number | null;
  disk_type: string;
  disk_speed_mb_s: number;
}

export interface Metrics {
  cpu_percent: number;
  gpu_percent: number;
  gpu_vram_used: number;
  ram_percent: number;
  ram_used_gb: number;
  disk_read_mb: number;
  disk_write_mb: number;
  model_loaded: string | null;
  mode: string | null;
  task_type: string | null;
  is_generative: boolean;
  engine_stats: Record<string, unknown>;
}

export interface HistoryPoint {
  time: string;
  cpu: number;
  gpu?: number;
  ram: number;
  diskRead?: number;
  diskWrite?: number;
}

export interface BenchmarkResult {
  model: string;
  mode: string;
  iterations: number;
  runs: BenchmarkRun[];
  summary: BenchmarkSummary;
}

export interface BenchmarkRun {
  iteration: number;
  tokens: number;
  time_seconds: number;
  tokens_per_second: number;
}

export interface BenchmarkSummary {
  total_tokens: number;
  total_time_seconds: number;
  average_tokens_per_second: number;
  peak_ram_gb: number;
}

export interface Document {
  id: string;
  filename: string;
  chunks: number;
  created_at: string;
}

export interface QueryResult {
  query: string;
  results: SearchResult[];
  generated_response: string | null;
}

export interface SearchResult {
  text: string;
  score: number;
  metadata: Record<string, unknown>;
  document_id: string;
}

export interface Recommendation {
  model: string;
  mode: string;
  confidence: string;
}

export interface CurrentModel {
  loaded: boolean;
  model: string;
  task_type: string;
  mode: string;
  /** True when the active engine is experimental (LayerStream). */
  experimental?: boolean;
  is_generative: boolean;
}

export interface Agent {
  id: string;
  name: string;
  role: string;
  /** Display job title, e.g. "Chief Executive Officer". Empty falls back to role. */
  job_title: string;
  description: string;
  system_instruction: string;
  /** Responsibilities and objectives, appended to the role prompt. */
  responsibilities: string;
  /** "" = use whatever model is loaded. "provider_id/model" for cloud models. */
  preferred_model: string;
  welcome_message: string;
  /** Names from the backend tool allowlist; none execute yet. */
  tool_permissions: string[];
  is_active: boolean;
  icon: string;
  temperature: number;
  max_tokens: number;
  enabled: boolean;
}

export interface WorkspaceSnapshot {
  id: string;
  model: string | null;
  mode: string | null;
  timestamp: number;
  created: string;
}

export interface TaskResult {
  output?: string;
  confidence?: string;
  shape?: unknown;
  metadata?: Record<string, unknown>;
  predictions?: MaskPrediction[];
  message?: string;
}

export interface DownloadStatus {
  status?: string;
  progress?: number;
  downloaded_gb?: number;
  total_gb?: number;
  error?: string;
}

export type CloudProviderType = "openai" | "anthropic" | "google" | "mistral" | "custom";

export interface CloudProvider {
  id: string;
  name: string;
  provider_type: CloudProviderType;
  /** Masked key ("sk-…xxxx") — the backend never returns the raw key. */
  api_key_masked: string;
  base_url?: string | null;
  is_enabled: boolean;
  rate_limit_rpm: number;
}

export interface CloudModel {
  /** Provider-side model id (e.g. "gpt-4o"). Qualify as `${provider_id}/${id}`
   *  before calling /v1/models/load or setting an agent's preferred model. */
  id: string;
  name: string;
  provider_id: string;
  provider_type: string;
  context_window?: number | null;
  supports_streaming: boolean;
}

export interface SettingsMap {
  agents?: Agent[];
  general?: Record<string, unknown>;
  project?: Record<string, unknown>;
  personalization?: Record<string, unknown>;
  data_controls?: Record<string, unknown>;
  security?: Record<string, unknown>;
  parental_controls?: Record<string, unknown>;
  [key: string]: unknown;
}
