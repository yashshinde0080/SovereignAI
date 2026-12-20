import type {
  Agent,
  BenchmarkResult,
  CloudModel,
  CloudProvider,
  CloudProviderType,
  CurrentModel,
  Document,
  DownloadStatus,
  Hardware,
  Message,
  Model,
  ModelLifecycleStatus,
  QueryResult,
  Recommendation,
  SettingsMap,
  SystemStatus,
  TaskResult,
  UploadedFile,
  WorkspaceSnapshot,
} from '@/types';
import { API_BASE } from '@/lib/apiBase';

// API token set in Security settings — enforced by the backend whenever the
// API is bound beyond localhost. Held in localStorage so every request (incl.
// the settings PUT that stores it) carries the header.
const API_TOKEN_KEY = 'sovereign_api_token';

function authHeaders(): Record<string, string> {
  if (typeof window === 'undefined') return {};
  const token = window.localStorage.getItem(API_TOKEN_KEY);
  return token ? { Authorization: `Bearer ${token}` } : {};
}

class ApiClient {
  private baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  private async request<T>(
    endpoint: string,
    options: RequestInit = {}
  ): Promise<T> {
    const url = `${this.baseUrl}${endpoint}`;

    const response = await fetch(url, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...authHeaders(),
        ...options.headers,
      },
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: 'Request failed' }));
      const detail = error?.detail;
      const message = typeof detail === 'string'
        ? detail
        : detail?.error?.message || detail?.message || error?.error?.message || 'Request failed';
      throw new Error(message);
    }

    return response.json();
  }

  // System
  async getSystemStatus(): Promise<SystemStatus> {
    return this.request('/v1/system/status');
  }

  async getHardware(): Promise<Hardware> {
    return this.request('/v1/system/hardware');
  }

  async getRecommendations(): Promise<{ recommendations: Recommendation[] }> {
    return this.request('/v1/system/recommendation');
  }

  async getResources() {
    return this.request('/v1/system/resources');
  }

  // Models
  async listModels(): Promise<{ models: Model[] }> {
    return this.request('/v1/models/');
  }

  async loadModel(model: string, mode: string = 'auto') {
    return this.request('/v1/models/load', {
      method: 'POST',
      body: JSON.stringify({ model, mode }),
    });
  }

  async unloadModel() {
    return this.request('/v1/models/unload', { method: 'POST' });
  }

  /** Model ids may contain "/" (e.g. "Qwen/Qwen2.5-0.5B-Instruct"); encode per segment. */
  private modelPath(model: string): string {
    return model.split('/').map(encodeURIComponent).join('/');
  }

  async getModelStatus(): Promise<ModelLifecycleStatus> {
    return this.request('/v1/models/status');
  }

  /** Explicit load: POST /v1/models/{id}/load. No mode = use target/default mode. */
  async loadModelById(model: string, mode?: string) {
    const query = mode && mode !== 'auto' ? `?mode=${encodeURIComponent(mode)}` : '';
    return this.request(`/v1/models/${this.modelPath(model)}/load${query}`, { method: 'POST' });
  }

  async unloadModelById(model: string) {
    return this.request(`/v1/models/${this.modelPath(model)}/unload`, { method: 'POST' });
  }

  async pullModel(model: string, quant: string) {
    return this.request('/v1/models/pull', {
      method: 'POST',
      body: JSON.stringify({ model, quant }),
    });
  }

  async getPullStatus(model: string): Promise<DownloadStatus> {
    return this.request(`/v1/models/pull/status/${model}`);
  }

  async deleteModel(model: string) {
    return this.request(`/v1/models/${model}`, { method: 'DELETE' });
  }

  async getCurrentModel(): Promise<CurrentModel> {
    return this.request('/v1/models/current');
  }

  // Chat / Execute
  async chat(messages: Message[], stream: boolean = false) {
    return this.request('/v1/chat/completions', {
      method: 'POST',
      body: JSON.stringify({ messages, stream }),
    });
  }

  async executeTask(data: Record<string, unknown>): Promise<TaskResult> {
    return this.request<TaskResult>('/v1/chat/execute', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async switchMode(mode: string): Promise<{
    status: string;
    target_mode: string;
    model: string | null;
    mode: string | null;
    reloaded: boolean;
  }> {
    return this.request(`/v1/chat/mode/switch?mode=${mode}`, {
      method: 'POST',
    });
  }

  // Benchmark
  async runBenchmark(iterations: number, maxTokens: number): Promise<BenchmarkResult> {
    return this.request('/v1/benchmark/run', {
      method: 'POST',
      body: JSON.stringify({ iterations, max_tokens: maxTokens }),
    });
  }

  // Documents
  async listDocuments(): Promise<{ documents: Document[] }> {
    return this.request('/v1/rag/documents');
  }

  /** Upload a chat attachment to /v1/files (FormData; browser sets the boundary). */
  async uploadFile(
    file: File,
    onProgress?: (progress: number) => void,
  ): Promise<UploadedFile> {
    return new Promise((resolve, reject) => {
      const request = new XMLHttpRequest();
      request.open('POST', `${this.baseUrl}/v1/files`);
      for (const [name, value] of Object.entries(authHeaders())) request.setRequestHeader(name, value);
      request.upload.onprogress = (event) => {
        if (event.lengthComputable) onProgress?.(Math.round(event.loaded / event.total * 100));
      };
      request.onerror = () => reject(new Error('Upload network error'));
      request.onabort = () => reject(new Error('Upload cancelled'));
      request.onload = () => {
        let body: Record<string, unknown> = {};
        try { body = JSON.parse(request.responseText); } catch { /* report status below */ }
        if (request.status < 200 || request.status >= 300) {
          const error = body?.error as Record<string, unknown> | undefined;
          const detail = error?.message ?? body?.detail;
          reject(new Error(typeof detail === 'string' ? detail : `Upload failed (${request.status})`));
          return;
        }
        resolve(body as unknown as UploadedFile);
      };
      const formData = new FormData();
      formData.append('file', file);
      request.send(formData);
    });
  }

  async uploadDocument(
    file: File,
    onProgress?: (progress: number) => void,
  ): Promise<{ document_id: string; filename: string; chunks: number }> {
    return new Promise((resolve, reject) => {
      const request = new XMLHttpRequest();
      request.open('POST', `${this.baseUrl}/v1/rag/upload`);
      for (const [name, value] of Object.entries(authHeaders())) request.setRequestHeader(name, value);
      request.upload.onprogress = (event) => {
        if (event.lengthComputable) onProgress?.(Math.round(event.loaded / event.total * 100));
      };
      request.onerror = () => reject(new Error('Upload network error'));
      request.onabort = () => reject(new Error('Upload cancelled'));
      request.onload = () => {
        let body: Record<string, unknown> = {};
        try { body = JSON.parse(request.responseText); } catch { /* report status below */ }
        if (request.status < 200 || request.status >= 300) {
          const error = body?.error as Record<string, unknown> | undefined;
          const detail = error?.message ?? body?.detail;
          reject(new Error(typeof detail === 'string' ? detail : `Upload failed (${request.status})`));
          return;
        }
        resolve(body as { document_id: string; filename: string; chunks: number });
      };
      const formData = new FormData();
      formData.append('file', file);
      request.send(formData);
    });
  }

  async queryDocuments(query: string, topK: number = 5): Promise<QueryResult> {
    return this.request('/v1/rag/query', {
      method: 'POST',
      body: JSON.stringify({ query, top_k: topK, generate_response: true }),
    });
  }

  async getDocumentChunks(docId: string): Promise<{
    document_id: string;
    chunks: { chunk_index: number; content: string; metadata: Record<string, unknown> }[];
  }> {
    return this.request(`/v1/rag/documents/${encodeURIComponent(docId)}/chunks`);
  }

  async deleteDocument(docId: string) {
    return this.request(`/v1/rag/documents/${docId}`, { method: 'DELETE' });
  }

  async getRagStats(): Promise<{ total_vectors: number; total_chunks: number; in_sync: boolean }> {
    return this.request('/v1/rag/stats');
  }

  async rebuildRagIndex(): Promise<{ total_vectors: number; total_chunks: number; in_sync: boolean }> {
    return this.request('/v1/rag/rebuild', { method: 'POST' });
  }

  // Workspace Snapshots
  async saveWorkspace() {
    return this.request('/v1/workspace/save', { method: 'POST' });
  }

  async listWorkspaces(): Promise<{ snapshots: WorkspaceSnapshot[] }> {
    return this.request('/v1/workspace/');
  }

  async loadWorkspace(snapId: string): Promise<WorkspaceSnapshot> {
    return this.request(`/v1/workspace/${snapId}`);
  }

  async deleteWorkspace(snapId: string) {
    return this.request(`/v1/workspace/${snapId}`, { method: 'DELETE' });
  }

  // Benchmark Compare
  async compareModes() {
    return this.request('/v1/benchmark/compare');
  }

  // Settings
  async getAllSettings(): Promise<SettingsMap> {
    return this.request('/v1/settings');
  }

  async updateSettingsSection(section: string, data: Record<string, unknown>): Promise<{ message?: string }> {
    return this.request(`/v1/settings/${section.replace(/_/g, '-')}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  }

  async resetSettings() {
    return this.request('/v1/settings/reset', { method: 'POST' });
  }

  async setSecurityPassword(password: string) {
    return this.request(`/v1/settings/security/set-password?password=${encodeURIComponent(password)}`, {
      method: 'POST',
    });
  }

  async setParentalPin(pin: string) {
    return this.request(`/v1/settings/parental-controls/set-pin?pin=${encodeURIComponent(pin)}`, {
      method: 'POST',
    });
  }

  // Agents
  async listAgents(): Promise<Agent[]> {
    return this.request('/v1/settings/agents');
  }

  async createAgent(agent: Agent) {
    return this.request('/v1/settings/agents', {
      method: 'POST',
      body: JSON.stringify(agent),
    });
  }

  async updateAgent(agentId: string, agent: Agent) {
    return this.request(`/v1/settings/agents/${agentId}`, {
      method: 'PUT',
      body: JSON.stringify(agent),
    });
  }

  async deleteAgent(agentId: string) {
    return this.request(`/v1/settings/agents/${agentId}`, { method: 'DELETE' });
  }

  /** Copy an agent's saved configuration under a generated new id/name. */
  async duplicateAgent(agentId: string) {
    return this.request(`/v1/settings/agents/${agentId}/duplicate`, { method: 'POST' });
  }

  async activateAgent(agentId: string) {
    return this.request(`/v1/settings/agents/${agentId}/activate`, {
      method: 'POST',
    });
  }

  async deactivateAllAgents() {
    return this.request('/v1/settings/agents/deactivate', { method: 'POST' });
  }

  // Cloud providers
  async listCloudProviders(): Promise<{ providers: CloudProvider[] }> {
    return this.request('/v1/cloud/providers');
  }

  async addCloudProvider(cfg: {
    name: string;
    provider_type: CloudProviderType;
    api_key: string;
    base_url?: string | null;
  }): Promise<CloudProvider> {
    return this.request('/v1/cloud/providers', {
      method: 'POST',
      body: JSON.stringify(cfg),
    });
  }

  async updateCloudProvider(
    id: string,
    patch: {
      name?: string;
      api_key?: string;
      base_url?: string | null;
      is_enabled?: boolean;
      rate_limit_rpm?: number;
    }
  ): Promise<CloudProvider> {
    return this.request(`/v1/cloud/providers/${id}`, {
      method: 'PUT',
      body: JSON.stringify(patch),
    });
  }

  async deleteCloudProvider(id: string) {
    return this.request(`/v1/cloud/providers/${id}`, { method: 'DELETE' });
  }

  async testCloudProvider(id: string): Promise<{ ok: boolean; message: string }> {
    return this.request(`/v1/cloud/test/${id}`, { method: 'POST' });
  }

  async listCloudModels(): Promise<{ models: CloudModel[] }> {
    return this.request('/v1/cloud/models');
  }

  async refreshCloudModels(): Promise<{ status: string; count: number }> {
    return this.request('/v1/cloud/models/refresh', { method: 'POST' });
  }
}

export const api = new ApiClient(API_BASE);
