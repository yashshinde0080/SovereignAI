---
title: Tech Stack
description: Backend, frontend, desktop, CLI, and storage technologies used in SovereignAI Edge.
---

# Tech Stack

SovereignAI Edge combines a Python async inference backend with a static-exported Next.js frontend and an Electron desktop shell.

---

## Backend (`backend/`)

| Layer | Technology | Notes |
| :--- | :--- | :--- |
| **API Gateway** | FastAPI + Uvicorn | REST under `/v1/*` and WebSocket at `/ws/metrics` |
| **Configuration** | `pydantic-settings` (`BaseSettings`) | Env prefix `SOVEREIGN_`, reads `backend/.env` |
| **Primary Inference** | PyTorch + Hugging Face `transformers` | `AutoModelForCausalLM`, `safetensors`, `accelerate` |
| **GGUF Fallback** | `llama-cpp-python` / `ik-llama-cpp-python` | Used only when `transformers` cannot load an architecture (e.g. BitNet IQ2_BN) |
| **Vector Search (RAG)** | FAISS + `metadata.db` | Local index at `workspace/data/vector_index/` |
| **Persistence** | SQLite (WAL mode, `aiosqlite`) | `sovereign.db` + `sovereign_settings.db` |
| **Encryption** | `cryptography` (Fernet + PBKDF2HMAC) | 480k iterations, machine-salt (`platform.node()` + `uuid.getnode()`) |
| **CLI** | Typer | `./sovereign` / `sovereign.bat` (`chat`, `run`, `serve`, `pull`, `import`, `benchmark`, `cloud`) |
| **Package Manager** | `uv` (canonical) / `pip` | `uv.lock` + `requirements.txt` |

---

## Frontend (`frontend/`)

| Layer | Technology | Notes |
| :--- | :--- | :--- |
| **Framework** | Next.js 16 + React 19 | App Router, `output: 'export'` static HTML → `frontend/out/` |
| **State Management** | Zustand v5 | Client-side stores |
| **Styling** | Tailwind CSS v4 (`@tailwindcss/postcss`) + shadcn/ui | `@theme inline` CSS variables in `app/globals.css` (`new-york` style, `lucide-react` icons) |
| **Testing** | Node native test runner | `npm test` → `node --test "lib/*.test.ts"` (requires Node 23+) |

:::note Legacy Tailwind v3 Config
`frontend/tailwind.config.js` is a legacy v3 leftover. `frontend/app/globals.css` (`@theme inline`) is the authoritative Tailwind v4 configuration.
:::

---

## Desktop (`electron/`)

| Layer | Technology | Notes |
| :--- | :--- | :--- |
| **Shell** | Electron 28 | `main.js`, `preload.js`, `menu.js`, `tray.js` |
| **Packaging** | `electron-builder` | Bundles `backend/` + `frontend/out/` as `extraResources` (`appId: com.sovereignai.edge`) |
| **Protocol** | Custom `app://` protocol | Serves `frontend/out/` in production; `localhost:3000` when `USE_DEV_SERVER=true` |
