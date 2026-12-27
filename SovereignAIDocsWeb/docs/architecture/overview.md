---
title: System Architecture
description: High-level component architecture, engine selection boundary, and USB-portable workspace layout.
---

# System Architecture

SovereignAI Edge is a monolithic local service composed of decoupled micro-layers, contained within `127.0.0.1` by default. Three clients—**React Web (Next.js 16)**, **Electron 28 Desktop**, and **Typer CLI**—communicate with a unified **FastAPI Gateway** (`/v1/*` and `/ws/metrics`).

---

## High-Level Component Diagram

```text
┌─────────────────────────────────────────────────────────────────────────┐
│ Clients                                                                 │
│   Next.js 16 + React 19 (Web)  │  Electron 28 (Desktop)  │  Typer CLI   │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │ REST / SSE / WebSocket (127.0.0.1:8000)
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ FastAPI Gateway (backend/app/api/router.py → /v1/*)                     │
│   chat · models · system · benchmark · rag · plugins · workspace        │
│   settings · cloud                                                      │
└──────────────┬───────────────────────────────────────┬──────────────────┘
               │                                       │
               ▼                                       ▼
┌──────────────────────────────────┐   ┌──────────────────────────────────┐
│ ModelManager (_load_lock)        │   │ Services & Persistence           │
│  └─ EngineFactory.create_engine  │   │  ├─ FAISS VectorStore (RAG)      │
│      ├─ TaskResolver (AutoConfig)│   │  ├─ SettingsService (SQLite)     │
│      └─ MemoryManager (llmfit)   │   │  ├─ PluginManager (importlib)    │
└──────────────┬───────────────────┘   │  └─ CloudProviderRegistry        │
               │                       └──────────────────────────────────┘
   ┌───────────┼───────────────────────────────┐
   ▼           ▼                               ▼
┌──────────┐ ┌──────────────────┐ ┌───────────────────────────────────────┐
│ FullRAM  │ │ LayerStream      │ │ CloudAPI                              │
│          │ │                  │ │                                       │
│ AutoModel│ │ WeightSplitter   │ │ OpenAI / Anthropic / Google /         │
│ or GGUF  │ │ LayerWeightLoader│ │ Mistral / Custom HTTP SSE             │
│ fallback │ │ LayerExecutor    │ │ (Fernet-encrypted API keys)           │
└──────────┘ └──────────────────┘ └───────────────────────────────────────┘
   │                   │
   └─────────┬─────────┘
             ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ ./workspace/ (100% relative paths — USB portable)                       │
│   models/ · offload_cache/ · database/ · data/vector_index/ · plugins/  │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Key Architectural Principles

### 1. Engine Selection Lives in `ModelManager`, Not Engines
Engines (`FullRAMEngine`, `LayerStreamEngine`, `CloudAPIEngine`) never decide which mode to use. All selection happens in `ModelManager._load_model_locked()` → `EngineFactory.create_engine()`:
- `TaskResolver.resolve()` inspects `AutoConfig.from_pretrained` to determine `is_generative` and `task_type` (`causal_lm`, `seq2seq_lm`, `masked_lm`, `classification`, `vision2seq`).
- For `mode="auto"`, `MemoryManager.suggest_mode()` scores fit via `llmfit.score_model_fit` with threshold fallback.
- Non-generative models suggested for LayerStream are forced to `fullram`.
- `mode="cloud"` bypasses `TaskResolver` and `MemoryManager` entirely.

### 2. Unified `BaseEngine` Contract
Every engine implements `backend/app/engines/base.py:BaseEngine`:
- `async load()`
- `async unload()`
- `async generate(input_data, **kwargs) -> Dict`
- `async generate_stream(input_data, **kwargs) -> AsyncGenerator[Dict, None]`
- `get_memory_usage() -> Dict`
- Concrete `get_stats()`

### 3. Relative-Path Portability
All runtime paths are derived via `Path(__file__).parent...` and `pydantic-settings` (`SOVEREIGN_` prefix). `HF_HOME` is forced to `workspace/hf_cache` so nothing leaks into user home directories when running from a USB drive.

```text
workspace/
├── models/             # .gguf checkpoints, HF cache, installed/ (import target)
├── offload_cache/      # LayerStream per-layer .safetensors + quant_config.json
├── database/
│   ├── sovereign.db            # models, sessions, documents, hardware_profiles, plugins, benchmarks
│   └── sovereign_settings.db   # settings JSON blobs, agents, cloud_providers, audit_log
├── data/
│   └── vector_index/   # FAISS index.faiss + metadata.db
├── sessions/           # chat snapshots
├── plugins/            # user Python plugin scripts
└── logs/               # server_cli.log
```
