---
title: CloudAPI Engine
description: Online mode proxying OpenAI, Anthropic, Google, Mistral, and custom endpoints with Fernet-encrypted keys.
---

# CloudAPI Engine

`CloudAPIEngine` (`backend/app/engines/cloud/engine.py`) enables **online mode** inside SovereignAI Edge. It implements `BaseEngine` so chat, system prompt injection, RAG context, and SSE streaming work identically to local models—without loading local weights.

---

## Supported Providers

Managed by `CloudProviderRegistry` (`backend/app/engines/cloud/registry.py`) and translated by `backend/app/engines/cloud/providers.py`:

| Provider Type | Target APIs | Notes |
| :--- | :--- | :--- |
| `openai` | OpenAI API | Native chat completions + SSE |
| `anthropic` | Anthropic Messages API | Translates system/messages + streaming events |
| `google` | Google Gemini API | Translates contents/parts + streaming |
| `mistral` | Mistral API | Chat completions + SSE |
| `custom` | Together, Groq, vLLM, Ollama, self-hosted | Any OpenAI-compatible `base_url` |

---

## Security & Key Storage

- **At Rest:** API keys are encrypted with **Fernet + PBKDF2HMAC** (480,000 iterations, machine-bound salt from `platform.node()` + `uuid.getnode()`) and stored in the `cloud_providers` table in `workspace/database/sovereign_settings.db`.
- **In Responses:** `GET /v1/cloud/*` endpoints always return masked keys (e.g. `****sk-...xxxx`). Raw keys are never returned in GET responses and never logged.
- **Memory & Engine Selection:** `mode="cloud"` bypasses `TaskResolver` and `MemoryManager` completely. `CloudAPIEngine.get_memory_usage()` returns zeros.

---

## Usage (CLI & API)

```bash
# Add a provider
./sovereign cloud add --name "OpenAI" --type openai --key "sk-..."

# Add a self-hosted / custom OpenAI-compatible endpoint
./sovereign cloud add --name "Local vLLM" --type custom --url "http://192.168.1.50:8001/v1" --key "token"

# List, test, and inspect available models
./sovereign cloud list
./sovereign cloud test <provider_id>
./sovereign cloud models
```

Model identifiers in Cloud mode use the format `{provider_id}/{model_id}` (for example, `openai_1/gpt-4o-mini`).
