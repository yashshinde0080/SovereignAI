---
title: API & CLI Reference
description: FastAPI /v1/* REST endpoints, WebSocket /ws/metrics, and Typer CLI commands.
---

# API & CLI Reference

---

## 1. REST & WebSocket Endpoints

All REST routers are mounted under `/v1` in `backend/app/api/router.py`:

| Prefix / Path | Module | Purpose |
| :--- | :--- | :--- |
| `POST /v1/chat/completions` | `api/chat.py` | OpenAI-compatible chat completions (streaming SSE + non-streaming, RAG, `<think>` separation) |
| `POST /v1/chat/execute` | `api/chat.py` | Task-based input execution via `engine.generate()` |
| `POST /v1/chat/mode/switch` | `api/chat.py` | Switch engine mode (e.g. `?mode=cloud&model=<provider>/<model>`) |
| `/v1/models/*` | `api/models.py` | List, fuzzy-resolve, load, unload, pull (HF), and import local models |
| `/v1/cloud/*` | `api/cloud.py` | Cloud provider CRUD, connectivity test, model refresh (keys masked in GET) |
| `/v1/system/*` | `api/system.py` | Hardware profile, health, memory status |
| `/v1/rag/*` | `api/rag.py` | Document upload, indexing, retrieval, deletion |
| `/v1/plugins/*` | `api/plugins.py` | List, enable/disable, and execute plugin actions |
| `/v1/settings/*` | `api/settings.py` | Per-section settings CRUD, system prompt, security/LAN auth config |
| `/v1/benchmark/*` | `api/benchmark.py` | Run and inspect inference benchmarks |
| `/v1/workspace/*` | `api/workspace.py` | Workspace storage inspection |
| `WS /ws/metrics` | `websocket/metrics.py` | 1-second real-time CPU, RAM, VRAM, and engine telemetry stream |

---

## 2. Typer CLI (`backend/app/cli/main.py`)

Invoke via `./sovereign` (Linux/macOS) or `sovereign.bat` (Windows):

| Command | Description |
| :--- | :--- |
| `sovereign serve` | Start the FastAPI server |
| `sovereign chat` | Interactive terminal chat session |
| `sovereign run "<prompt>"` | Single-shot prompt inference |
| `sovereign pull <repo_id>` | Download a model from Hugging Face into `workspace/models/` |
| `sovereign import <path>` | Import a local `.gguf` or Hugging Face model directory |
| `sovereign list` | List installed local models |
| `sovereign system` | Print hardware profile and engine readiness |
| `sovereign benchmark` | Run local engine benchmark |
| `sovereign cloud add` | Register a cloud provider (`--name`, `--type`, `--key`, optional `--url`) |
| `sovereign cloud list` | List configured cloud providers (keys masked) |
| `sovereign cloud test <id>` | Test provider connectivity |
| `sovereign cloud models` | List available models from configured cloud providers |
| `sovereign cloud remove <id>` | Remove a cloud provider |

---

## 3. Running Tests & Benchmarks

```bash
# Fast backend suite (26 files, skips @slow real-engine round-trips)
cd backend && python -m pytest -m "not slow"

# Full backend suite (includes @slow synthesized model round-trips)
cd backend && python -m pytest

# Accuracy & LayerStream benchmarks (not pytest-collected)
cd backend && python -m benchmarks.accuracy_eval --smoke
cd backend && python benchmark_layerstream.py

# Frontend tests (requires Node 23+)
cd frontend && npm test
```
