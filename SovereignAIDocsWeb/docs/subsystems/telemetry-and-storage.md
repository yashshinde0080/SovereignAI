---
title: Telemetry & Storage
description: WebSocket /ws/metrics live telemetry and dual SQLite WAL databases.
---

# Telemetry & Storage

---

## 1. Real-Time Metrics (`backend/app/websocket/metrics.py`)

SovereignAI Edge broadcasts live system and engine telemetry every **1 second** over WebSocket at `/ws/metrics`:
- CPU utilization and per-core load
- System RAM usage (used / available / percent)
- CUDA VRAM usage (when GPU is active)
- Active model, active engine mode (`fullram` / `layerstream` / `cloud`), and engine memory stats (`engine.get_memory_usage()`)

---

## 2. Dual SQLite Databases

All persistence uses SQLite in **WAL mode** (`synchronous=NORMAL`, `mmap_size=256MB`) with thread-local connection pooling (`backend/app/database/connection.py`).

### `workspace/database/sovereign.db`
Managed by `DatabaseManager` and async `ModelRegistry` (`aiosqlite`):
- `models` — Installed local/GGUF/HF models and metadata
- `sessions` — Chat session history
- `documents` — Ingested RAG documents
- `hardware_profiles` — Detected hardware snapshots
- `plugins` — Discovered plugin registry
- `benchmark_results` — Saved engine benchmark runs
- `audit_log` & `schema_version`

### `workspace/database/sovereign_settings.db`
Managed by `SettingsDatabase`:
- `settings` — JSON blob per configuration section (`general`, `security`, etc.)
- `agents` — Custom agent/system-prompt presets
- `cloud_providers` — Registered cloud providers and Fernet-encrypted API keys
- `audit_log`
