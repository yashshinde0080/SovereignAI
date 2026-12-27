---
title: Security, Auth & Plugins
description: Fernet encryption, opt-in LAN Bearer auth, and Python importlib plugin system.
---

# Security, Auth & Plugins

---

## 1. Encryption (`backend/app/security/encryption.py`)

`ModelEncryption` uses **Fernet** symmetric encryption with **PBKDF2HMAC** key derivation:
- **Iterations:** `480,000`
- **Machine-bound salt:** Derived from `platform.node()` + `uuid.getnode()`
- **Model files:** Chunked encrypted file format with `SOVEREIGN_ENC_v1` header
- **Cloud API keys:** Encrypted with the same Fernet key and persisted in `sovereign_settings.db` (`cloud_providers` table)

---

## 2. LAN Authentication (`backend/app/security/middleware.py`)

`lan_auth_middleware` provides **opt-in** Bearer token authentication using `secrets.compare_digest`:
- **Localhost (`bind_localhost_only=true`):** Auth-free so Electron, Web UI, and CLI work seamlessly over loopback.
- **LAN (`bind_localhost_only=false` + `api_token` configured):** Requires `Authorization: Bearer <token>` on API requests.

Settings are stored in `sovereign_settings.db` and managed via `SettingsService` (`/v1/settings/*`).

---

## 3. Plugin System (`backend/app/plugins/`)

Users can extend SovereignAI Edge by dropping Python scripts into `./workspace/plugins/`.

- **Interface (`interface.py:PluginInterface`):** ABC requiring:
  - `async initialize()`
  - `async cleanup()`
  - `get_actions()`
  - `async execute(action, params)`
- **Discovery (`manager.py`):** Dynamically loads plugins via `importlib.util`.
- **Sandbox (`sandbox.py:PluginSandbox`):** Enforces a **30-second execution timeout**.

:::warning Sandbox Limitation on Windows
`PluginSandbox` is **timeout-only (30s)**—there is no filesystem, network, or memory isolation on Windows (documented in `backend/tests/test_plugin_sandbox.py`). Only install trusted plugins.
:::
