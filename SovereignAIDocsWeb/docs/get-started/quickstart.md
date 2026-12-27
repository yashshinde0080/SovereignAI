---
title: Quickstart & Working Flow
description: Boot sequence, model loading, interactive chat, RAG indexing, and CloudAPI switching.
---

# Quickstart & Working Flow

Once SovereignAI Edge is running, you can interact with it through the **Web UI** (`localhost:3000` in dev / Electron `app://`), the **Typer CLI** (`./sovereign` or `sovereign.bat`), or the **OpenAI-compatible REST API** (`http://127.0.0.1:8000/v1/*`).

---

## 1. Boot Sequence (`lifespan()`)

When `backend/app/main.py` starts, `lifespan()` initializes core services in order and attaches them to `app.state`:

1. **Databases (`DatabaseManager` + `SettingsDatabase`):** Opens `workspace/database/sovereign.db` and `workspace/database/sovereign_settings.db` in SQLite WAL mode.
2. **Vector Store:** Initializes the FAISS index at `workspace/data/vector_index/`.
3. **Hardware Profiler (`HardwareDetector`):** Probes CPU, system RAM, CUDA VRAM, and disk read/write throughput.
4. **Model Manager & Engine Factory:** Prepares `ModelManager` with an `asyncio.Lock` (`_load_lock`) to serialize model loads.
5. **Settings, Plugins & Cloud Registry:** Loads `SettingsService`, scans `workspace/plugins/` via `PluginManager`, and initializes `CloudProviderRegistry`.
6. **Startup Model:** If `general.startup_model` is configured in `sovereign_settings.db`, auto-loads it using `general.default_mode`.

---

## 2. Pull or Import a Model

You can download models from Hugging Face or import local `.gguf` / `.safetensors` checkpoints into `workspace/models/`:

```bash
# Pull a model from Hugging Face
./sovereign pull Qwen/Qwen2.5-3B-Instruct

# Import a local GGUF or model directory
./sovereign import ./path/to/model.gguf

# List installed models
./sovereign list
```

---

## 3. Run Chat (Auto Engine Selection)

By default (`mode="auto"`), `ModelManager` inspects the model with `TaskResolver` and asks `MemoryManager.suggest_mode()` to pick **FullRAM** or **LayerStream**:

```bash
# Interactive CLI chat
./sovereign chat --model Qwen2.5-3B-Instruct

# Single prompt execution
./sovereign run "Explain LayerStream in two sentences."
```

Or via the OpenAI-compatible HTTP endpoint:

```bash
curl -X POST http://127.0.0.1:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen2.5-3B-Instruct",
    "messages": [{"role": "user", "content": "Hello!"}],
    "stream": true
  }'
```

---

## 4. Optional: Switch to Cloud Mode

To route requests to an external provider (OpenAI, Anthropic, Google, Mistral, or any OpenAI-compatible endpoint) without loading local weights:

```bash
# Register a cloud provider (API key is Fernet-encrypted at rest)
./sovereign cloud add --name "OpenAI" --type openai --key "sk-..."

# Test connectivity & list available models
./sovereign cloud test <provider_id>
./sovereign cloud models
```

Switch the active engine at runtime via API:

```bash
curl -X POST "http://127.0.0.1:8000/v1/chat/mode/switch?mode=cloud&model=<provider_id>/gpt-4o-mini"
```

---

## 5. Runtime State Machine

```text
UNINITIALIZED
   │
   ▼  lifespan() startup (DB, FAISS, HardwareDetector, Plugins)
READY_IDLE
   │
   ├──▶ LOADING_MODEL (_load_lock acquired → TaskResolver → EngineFactory)
   │        │
   │        ├── FullRAMEngine.load()
   │        ├── LayerStreamEngine.load()  (splits weights if not cached)
   │        └── CloudAPIEngine.load()    (zero local RAM)
   │
   ▼
READY_LOADED ◀──▶ INFERENCING (prefill → decode / SSE stream)
   │
   ▼  unload() / shutdown
READY_IDLE
```
