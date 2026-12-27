---
title: Data Flow & Request Lifecycle
description: End-to-end trace of chat completions, streaming SSE, model loading, and mode switching.
---

# Data Flow & Request Lifecycle

This page traces how a request moves from the client through FastAPI, `ModelManager`, and the active inference engine.

---

## 1. Chat Completion Flow (`POST /v1/chat/completions`)

Implemented in `backend/app/api/chat.py:chat_completions()`:

1. **System Prompt Injection:** Fetches the active system prompt from `SettingsService.get_system_prompt()`.
2. **Optional RAG Context:** If RAG is enabled for the request, queries `vector_store.build_context(top_k=5)` against the FAISS index and prepends retrieved chunks.
3. **Chat Template Formatting:** Applies the model's tokenizer template (`apply_chat_template`) with the `enable_thinking` toggle.
4. **Execution Dispatch:**
   - **Non-streaming (`stream=false`):** Calls `await engine.generate(...)` and returns an OpenAI-compatible JSON payload.
   - **Streaming (`stream=true`):** Returns a `StreamingResponse` wrapping `stream_response()` async generator:
     - Batches chunks (~96 chars/frame) to reduce SSE framing overhead.
     - Separates `<think>...</think>` reasoning blocks using `_split_think` and `_trim_tag_prefix`.
     - Polls `request.is_disconnected()` to abort generation immediately if the client disconnects.
     - Works identically across `FullRAMEngine`, `LayerStreamEngine`, and `CloudAPIEngine`.

---

## 2. Task Execution & Mode Switching

- **`POST /v1/chat/execute`:** Delegates structured task input directly to `engine.generate()`.
- **`POST /v1/chat/mode/switch?mode=cloud`:** Unloads any local engine and switches `app.state.active_engine` to a `CloudAPIEngine` instance bound to `{provider_id}/{model_id}`.

---

## 3. Model Loading Pipeline (`ModelManager._load_model_locked`)

Model loading is serialized with an `asyncio.Lock` (`_load_lock`) to prevent concurrent loads from racing on VRAM/RAM:

```text
ModelManager.load_model(model_name, mode)
  ├─ 1. _fuzzy_match_model()   → resolves display name to base model (not split cache)
  ├─ 2. split: prefix handling → resolves offload_cache/ path; redirects split+fullram to base path
  ├─ 3. Disk-full preflight    → verifies free disk space before splitting/downloading
  ├─ 4. EngineFactory.create_engine()
  │      ├─ mode == "cloud"    → CloudAPIEngine (skips TaskResolver & MemoryManager)
  │      ├─ TaskResolver.resolve() (AutoConfig introspection; GGUF fallback → causal_lm)
  │      └─ mode == "auto"     → MemoryManager.suggest_mode()
  ├─ 5. await engine.load()
  └─ 6. Update app.state.{active_engine, active_model, active_mode}
```

---

## 4. Dependency Injection via `app.state`

`backend/app/main.py:lifespan()` attaches all singletons to `app.state`:

| Attribute | Type / Role |
| :--- | :--- |
| `app.state.db` | `DatabaseManager` (`sovereign.db`) |
| `app.state.vector_store` | FAISS RAG manager |
| `app.state.hardware_profile` | Detected CPU / RAM / GPU / disk profile |
| `app.state.model_manager` | `ModelManager` singleton |
| `app.state.settings_service` | `SettingsService` (`sovereign_settings.db`) |
| `app.state.plugin_manager` | `PluginManager` (`workspace/plugins/`) |
| `app.state.active_engine` | Current `BaseEngine` instance |
| `app.state.active_model` | Active model identifier |
| `app.state.active_mode` | `"fullram"`, `"layerstream"`, or `"cloud"` |
