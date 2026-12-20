<p align="center">
  <img src="./sovereign.png" alt="SovereignAI Edge logo" width="200" />
</p>

<h1 align="center">SovereignAI Edge</h1>

<h3 align="center">The Ultimate Portable AI Platform</h3>

<p align="center">
  <b>Run large language models on your own hardware or straight from a USB drive.</b><br/>
  Offline and private by default. Cloud mode only when <i>you</i> choose it.
</p>

<div align="center">

<br/>

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg?style=for-the-badge)](LICENSE)
[![Python](https://img.shields.io/badge/CPython-3.10+-yellow.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Next.js](https://img.shields.io/badge/Next.js-16-black.svg?style=for-the-badge&logo=next.js)](https://nextjs.org/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.5-ee4c2c.svg?style=for-the-badge&logo=pytorch&logoColor=white)](https://pytorch.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Gateway-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Electron](https://img.shields.io/badge/Electron-28-47848f.svg?style=for-the-badge&logo=electron&logoColor=white)](https://www.electronjs.org/)

[![Stars](https://img.shields.io/github/stars/yashshinde0080/SovereignAI?style=flat-square&logo=github)](https://github.com/yashshinde0080/SovereignAI/stargazers)
[![Issues](https://img.shields.io/github/issues/yashshinde0080/SovereignAI?style=flat-square)](https://github.com/yashshinde0080/SovereignAI/issues)
[![Tests](https://img.shields.io/badge/tests-134-brightgreen?style=flat-square)](#-testing)
[![Offline First](https://img.shields.io/badge/offline-first-success?style=flat-square)](#-privacy-first)

<br/>

**[⚡ Quick Start](#-quick-start)** •
**[🛠️ Developer Setup](#️-developer-setup)** •
**[🏗️ Architecture](#️-system-architecture)** •
**[🚀 Performance](#-performance-the-multi-engine-advantage)** •
**[🔌 API](#-openai-compatible-api)** •
**[🤝 Contributing](#-contributing)**

<br/>

![SovereignAI Edge hero](./Info_docs/assets/hero.png)

</div>

---

## 📖 Table of Contents

- [✨ Why SovereignAI Edge?](#-why-sovereignai-edge)
- [🧩 Key Features](#-key-features)
- [🏗️ System Architecture](#️-system-architecture)
- [🚀 Performance: The Multi-Engine Advantage](#-performance-the-multi-engine-advantage)
- [🖼️ Interface Previews](#️-interface-previews)
- [⚡ Quick Start](#-quick-start)
- [🛠️ Developer Setup](#️-developer-setup)
- [⚙️ Configuration](#️-configuration)
- [🔌 OpenAI-Compatible API](#-openai-compatible-api)
- [📁 Project Layout](#-project-layout)
- [⚠️ Known Limitations](#️-known-limitations)
- [🧪 Testing](#-testing)
- [🛡️ Privacy First](#-privacy-first)
- [🩺 Troubleshooting](#-troubleshooting)
- [🤝 Contributing](#-contributing)
- [📄 License](#-license)

---

## ✨ Why SovereignAI Edge?

|                           |                                                                                       |
| :------------------------ | :------------------------------------------------------------------------------------ |
| 🔐 **You own your data**  | Prompts, documents and chat history live in a local SQLite database. No telemetry.    |
| 🎒 **Truly portable**     | Every path is relative. Clone it, copy it to a USB/SSD, run it anywhere.              |
| 🧠 **Fits your hardware** | Picks the right engine for your machine automatically, from 8 GB laptops to GPU rigs. |
| 🔌 **Drop-in compatible** | Speaks the OpenAI `/v1/chat/completions` protocol. Point any OpenAI SDK at it.        |

---

## 🧩 Key Features

<table>
<tr>
<td width="50%" valign="top">

### 🧠 Three Inference Engines

- **FullRAM**: loads the whole model for maximum speed.
- **LayerStream**: swaps layers in from disk, so 3–8B models run on 8 GB RAM.
- **CloudAPI**: proxies to OpenAI, Anthropic, Google, Mistral or any custom endpoint. Keys are Fernet-encrypted at rest.

</td>
<td width="50%" valign="top">

### 🔒 Offline & Private by Default

Offline mode means zero data leaves your machine. Everything is stored in local SQLite. Cloud mode is opt-in, per provider.

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 📦 Portable by Design

Zero-config execution from any USB drive or SSD. All paths are relative, so you can clone and run.

</td>
<td width="50%" valign="top">

### 🖥️ Three Interfaces

A modern **React Web UI**, an **Electron Desktop App**, and a powerful **CLI**. Pick your workflow.

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 📚 Built-in RAG

Attach documents and let the gateway inject retrieved context (FAISS vector index) into your chats.

</td>
<td width="50%" valign="top">

### 🧩 Plugins & Thinking Mode

User Python plugins (sandboxed) and streamed `<think>` reasoning for models that support it.

</td>
</tr>
</table>

---

## 🏗️ System Architecture

```text
┌────────────────────────────────────────────────────────┐
│                    Client Layer                        │
│   ┌──────────────┐    ┌────────────────────────┐       │
│   │  React Web   │    │  Electron Desktop App  │       │
│   │  (Next.js)   │    │   (Chromium wrapper)   │       │
│   └──────┬───────┘    └──────────┬─────────────┘       │
│          └──────────┬────────────┘                     │
│                     │ REST / WebSocket                 │
├─────────────────────┼──────────────────────────────────┤
│                  Backend Core                          │
│   ┌─────────────────┴──────────────────────┐           │
│   │        FastAPI Gateway (/v1/*)         │           │
│   │  Chat · Models · RAG · Cloud · Bench   │           │
│   └─────────────────┬──────────────────────┘           │
│                     │                                  │
│   ┌─────────────────┴──────────────────────┐           │
│   │      Engine Selection (mode: auto)     │           │
│   │    Hardware profile → llmfit scoring   │           │
│   └──────┬─────────────────┬───────────────┘           │
│          │                 │                           │
│   ┌──────▼──────┐   ┌──────▼───────┐                   │
│   │   FullRAM   │   │  LayerStream │                   │
│   │ (PyTorch +  │   │ (raw PyTorch │                   │
│   │transformers)│   │ layer-by-    │                   │
│   └─────────────┘   │ layer, 8GB)  │                   │
│                     └──────────────┘                   │
│   ┌────────────────────────────────────────┐           │
│   │ CloudAPI (OpenAI / Anthropic / Google  │           │
│   │      / Mistral / custom endpoints)     │           │
│   └────────────────────────────────────────┘           │
│                                                        │
│   ┌────────────────────────────────────────┐           │
│   │  Storage: workspace/{models,db,...}    │           │
│   └────────────────────────────────────────┘           │
└────────────────────────────────────────────────────────┘
```

### 🔄 Request Flow

1. **Client** sends a chat message via REST or WebSocket to `127.0.0.1:8000`.
2. **FastAPI Gateway** injects the system prompt and optional RAG context, then applies the chat template.
3. **Engine** generates or streams tokens (SSE batching at about 96 chars/frame).
   - `mode=auto` picks FullRAM or LayerStream using llmfit memory scoring.
   - `mode=cloud` routes to a provider API and skips local memory checks.
4. **Response** comes back as OpenAI-compatible JSON or Server-Sent Events.

---

## 🚀 Performance: The Multi-Engine Advantage

### 🏎️ FullRAM Engine

Loads the entire model into active memory. Best for machines with plenty of VRAM/RAM (NVIDIA RTX, Apple Silicon). Uses `transformers.AutoModelForCausalLM` with a GGUF fallback via `llama-cpp-python`.

### 🌊 LayerStream Engine

Iteratively loads and unloads individual layers from disk to RAM, so models larger than free RAM can still run. Sweet spot: **3–8B Q4 models on 8 GB RAM**.

> [!WARNING]
> Large models (70B+) run, but slowly. See [`reviews/benchmark-2026-08-14.md`](reviews/benchmark-2026-08-14.md) for honest numbers. The figures below are local-engine only; cloud latency depends on your provider.

> [!NOTE]
> **2026-09-11:** Fixed the hybrid (Qwen3.5) LayerStream path. The cache used the transformers-4.x protocol and crashed on transformers 5.x, and the CPU device cache was disabled (75% of decode time went to re-copying weights). The same model now runs at **1.30 tok/s** instead of 0.48 (**2.7× faster**), with peak RAM of 2.9 GB. The pure-PyTorch GatedDeltaNet fallback is the remaining floor: `fla` / `causal-conv1d` are CUDA-only, so 8 GB CPU boxes without them top out near the FullRAM fp32 control of about 2.2 tok/s.

![Dual Engine Comparison](./Info_docs/assets/dual_engine.png)

### 📊 Benchmarks

| Model               | Engine      | Tokens/sec | Notes                                                                         |
| :------------------ | :---------- | :--------: | :---------------------------------------------------------------------------- |
| Qwen2-0.5B (int4)   | FullRAM     |    0.85    | Fast path                                                                     |
| Qwen2-0.5B (int4)   | LayerStream |    8.0     | After device-cache fix                                                        |
| Qwen3.5-0.8B (int4) | LayerStream |    1.30    | Hybrid; transformers-5.x cache fix + CPU device cache (2026-09-11). Was 0.48. |

### ☁️ CloudAPI Engine

No local weights are loaded. Requests proxy to your configured provider (OpenAI, Anthropic, Google, Mistral, or any OpenAI-compatible endpoint such as Together, Groq, vLLM or Ollama). API keys are Fernet-encrypted at rest and masked in every API response.

---

## 🖼️ Interface Previews

<table>
<tr>
<td align="center" width="33%">

**🌐 React Web UI**

![Web UI](./Info_docs/assets/web-ui-preview.png)

_Chat · Models · Settings_

</td>
<td align="center" width="33%">

**🖥️ Electron Desktop**

![Electron](./Info_docs/assets/electron-preview.png)

_Native desktop experience_

</td>
<td align="center" width="33%">

**⌨️ CLI**

```bash
$ sovereign chat
> Hello, how are you?
╭ assistant
│ I'm doing well, thanks!...
╰─
```

_Terminal-native workflow_

</td>
</tr>
</table>

---

## ⚡ Quick Start

### ✅ Prerequisites

| Requirement         | Version                      | Notes                                                                            |
| :------------------ | :--------------------------- | :------------------------------------------------------------------------------- |
| **CPython**         | **3.10+** (pinned `3.10.19`) | **Must be installed.** See below.                                                |
| **Node.js**         | **20.9+**                    | Required by Next.js 16. Frontend unit tests need **Node 23+**.                   |
| **RAM**             | 8 GB+ recommended            | More for larger local models.                                                    |
| **C/C++ toolchain** | Optional                     | Only if you build `llama-cpp-python` from source (Windows has a prebuilt wheel). |

> [!IMPORTANT]
> **CPython is required, and your virtual environment must be created with it.**
> Install it from [python.org](https://www.python.org/downloads/) or your OS package manager, then make sure `python` / `python3` points to it. **Do not use PyPy**: the ML stack (PyTorch, transformers, safetensors) expects CPython.
> Check with: `python --version`

### 🅰️ Option A: One-Click Launch

```bash
# Windows
launch.bat

# Linux / macOS
./launch.sh
```

The launch scripts create or reuse a local `.venv`, install `backend/requirements.txt` with `pip`, and start the backend (and the frontend on Windows).

### 🅱️ Option B: Manual Setup

```bash
# 1. Clone
git clone https://github.com/yashshinde0080/SovereignAI.git
cd SovereignAI

# 2. Backend: create a CPython venv and install dependencies
#    (see "Developer Setup" below for uv or pip)
cd backend
uv venv --python 3.10 .venv && source .venv/bin/activate
uv sync
python main.py

# 3. Frontend (new terminal)
cd frontend
npm ci
npm run dev

# 4. Electron desktop (optional, new terminal)
cd electron
npm ci
npm start
```

Backend: `http://127.0.0.1:8000` · Frontend: `http://localhost:3000`

### 🅲 Option C: CLI

```bash
cd backend/app
python -m cli.main --help

# Chat with a loaded model
python -m cli.main chat

# Pull a model from Hugging Face
python -m cli.main pull Qwen/Qwen2-0.5B

# Cloud provider helpers
python -m cli.main cloud add --name "OpenAI" --type openai --key "sk-..."
python -m cli.main cloud list
```

---

## 🛠️ Developer Setup

**Workflow in one line:** `clone` → `create CPython venv` → `uv sync` _(or_ `pip install -r requirements.txt`_)_ → `python main.py`

```bash
git clone https://github.com/yashshinde0080/SovereignAI.git
cd SovereignAI/backend
```

### 🐍 Backend (Python / CPython)

- CPython 3.10+ must be installed on your system first (3.10.19 is pinned in `backend/.python-version`).
- The virtual environment must be created with that CPython interpreter.
- Run all backend commands from the `backend/` directory (the entry point is `backend/main.py` and the app imports `app.*`).

#### 🥇 Recommended: `uv` + virtualenv

[`uv`](https://docs.astral.sh/uv/) is the canonical package manager (`backend/uv.lock` is committed).

```bash
# Install uv (once)
# Windows (PowerShell):  irm https://astral.sh/uv/install.ps1 | iex
# macOS / Linux:         curl -LsSf https://astral.sh/uv/install.sh | sh

cd backend

# Create a venv using your installed CPython 3.10
uv venv --python 3.10 .venv

# Activate it
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# Windows (cmd):         .venv\Scripts\activate.bat
# macOS / Linux:         source .venv/bin/activate

# Install dependencies (pyproject.toml + uv.lock)
uv sync

# Run the dev server (reads host/port from the settings DB)
python main.py
```

Hot reload:

```bash
# PowerShell
$env:SOVEREIGN_RELOAD="1"; python main.py

# macOS / Linux
SOVEREIGN_RELOAD=1 python main.py
```

#### 🥈 Fallback: `pip` + `venv` (`requirements.txt`)

```bash
cd backend

# Create and activate a venv (MUST use your installed CPython)
python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# macOS / Linux:         source .venv/bin/activate

# Confirm the venv is CPython
python -c "import platform; print(platform.python_implementation(), platform.python_version())"
# Expected: CPython 3.10.x

# Install
python -m pip install --upgrade pip
pip install -r requirements.txt

# Run
python main.py
```

> [!NOTE]
>
> - `pyproject.toml` + `uv.lock` are the canonical dependency metadata. `requirements.txt` is kept for pip and the launch scripts.
> - `launch.bat` / `launch.sh` hardcode `127.0.0.1:8000` when starting uvicorn. To honor host/port from the settings DB, run `python main.py` from `backend/`.
> - GPU acceleration depends on your local PyTorch/CUDA build. The default dependencies are CPU-compatible; install the matching PyTorch wheel for your GPU if needed.

### 🌐 Frontend (Next.js)

```bash
cd frontend
npm ci
npm run dev          # dev server
npm run lint         # ESLint
npm test             # node --test "lib/*.test.ts"  (Node 23+)
npm run build        # static export -> frontend/out
```

### 🖥️ Electron Desktop

```bash
cd electron
npm ci
npm start            # loads localhost:3000 in dev when USE_DEV_SERVER=true
npm run build:win    # Windows (nsis)
npm run build:mac    # macOS (dmg)
npm run build:linux  # Linux (AppImage + deb)
```

---

## ⚙️ Configuration

Everything works with sensible defaults, so no configuration is required. To override anything:

```bash
cd backend
cp .env.example .env        # Windows: copy .env.example .env
```

| Variable                          | Purpose                                                                                                                                                                 |
| :-------------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `SOVEREIGN_DATA_ROOT`             | Root for `workspace/`, models, databases and caches. Point it at one folder to keep everything (including SQLite DBs) on one drive. Set automatically in portable mode. |
| `SOVEREIGN_LOG_LEVEL`             | App log level: `DEBUG` / `INFO` / `WARNING` / `ERROR`.                                                                                                                  |
| `SOVEREIGN_MAX_RAM_USAGE_PERCENT` | Fraction of RAM the engines may use.                                                                                                                                    |
| `SOVEREIGN_TRUST_REMOTE_CODE`     | Runs model-repo Python. Leave `false` unless you trust the source.                                                                                                      |
| `SOVEREIGN_API_BASE`              | Server URL used by the `sovereign` CLI.                                                                                                                                 |
| `SOVEREIGN_RELOAD`                | Set to `1` to enable hot reload in dev.                                                                                                                                 |

> [!CAUTION]
> `.env` is git-ignored. **Never commit real credentials.** Settings changed in the UI are stored in the settings DB and take precedence over this file.

---

## 🔌 OpenAI-Compatible API

SovereignAI Edge exposes a drop-in OpenAI `/chat/completions` endpoint:

```bash
curl http://127.0.0.1:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role": "user", "content": "Hello!"}],
    "stream": true
  }'
```

**Supported params:** `messages` · `model` · `max_tokens` · `temperature` · `top_p` · `stream` · `use_rag` · `enable_thinking`

**Using the OpenAI SDK:**

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8000/v1", api_key="not-needed")
resp = client.chat.completions.create(
    messages=[{"role": "user", "content": "Hello!"}],
)
print(resp.choices[0].message.content)
```

No API key is needed on localhost.

**🧠 Thinking mode:** Models that support it stream `<think>` reasoning in `choices[0].delta.reasoning` alongside `content`. Standard OpenAI clients ignore the extra key. Shapes are pinned by `backend/tests/test_openai_compat.py`.

**☁️ Cloud mode:** add a provider once, then switch.

```bash
sovereign cloud add --name "OpenAI" --type openai --key "sk-..."
curl -X POST "http://127.0.0.1:8000/v1/chat/mode/switch?mode=cloud"
```

Provider CRUD and connectivity tests are also available over REST under `/v1/cloud/*`.

---

## 📁 Project Layout

```text
SovereignAI/
├── backend/            # FastAPI + inference (Python 3.10+, PyTorch, transformers)
├── frontend/           # Next.js 16 + React 19 (static export)
├── electron/           # Desktop wrapper (Electron 28)
├── workspace/          # Runtime data root
│   ├── models/         # Model checkpoints (.gguf, .safetensors)
│   ├── database/       # SQLite (sovereign.db + sovereign_settings.db)
│   ├── offload_cache/  # LayerStream per-layer chunks
│   ├── sessions/       # Chat snapshots
│   ├── data/
│   │   └── vector_index/   # FAISS vector index
│   └── plugins/        # User Python plugins
└── Info_docs/          # Obsidian wiki (31 pages)
```

---

## ⚠️ Known Limitations

| Area                   | Status                                                                                                                                                       |
| :--------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **LayerStream speed**  | Under 1.5 tok/s on CPU for larger or hybrid models. `fla` / `causal-conv1d` fast kernels are CUDA-only, so CPU uses the pure-PyTorch GatedDeltaNet fallback. |
| **TurboQuant**         | Parked and default-off. 4/4 eval gates failed. See `reviews/eval_gate_*.json`.                                                                               |
| **FullRAM on low RAM** | Needs enough RAM for the entire model. Use `mode=auto` for automatic engine selection.                                                                       |
| **Model formats**      | Primary: safetensors (transformers). GGUF fallback via `llama-cpp-python`. BitNet IQ2_BN via `ik-llama-cpp-python`.                                          |

---

## 🧪 Testing

```bash
# Fast backend tests (~25-50s), recommended during development
cd backend && python -m pytest -m "not slow"

# Full backend suite (includes real-engine round-trips, @slow)
cd backend && python -m pytest

# Frontend unit tests (Node 23+)
cd frontend && node --test "lib/*.test.ts"
```

**134 tests** across 17 files (129 fast + 5 slow) covering the CLI, SSE streaming, think-strip, fuzzy model match, plugin sandbox, cloud engine, FullRAM executor, engine-factory mode resolution, auth middleware and OpenAI compatibility.

---

## 🛡️ Privacy First

![Privacy: zero data leaves your machine](./Info_docs/assets/privacy.png)

In offline mode (the default), **zero bytes** leave your machine. All prompts, documents and chat histories are stored in your local SQLite instance. Cloud mode sends requests only to the provider you configure.

---

## 🩺 Troubleshooting

<details>
<summary><b>The venv is not using CPython (or I see PyPy)</b></summary>

Recreate it with a CPython interpreter:

```bash
rm -rf .venv
uv venv --python 3.10 .venv      # or: python3.10 -m venv .venv
python -c "import platform; print(platform.python_implementation())"   # -> CPython
```

</details>

<details>
<summary><b><code>uv sync</code> cannot find Python 3.10</b></summary>

Install CPython 3.10 from [python.org](https://www.python.org/downloads/) (or let uv fetch it with `uv python install 3.10`), then rerun `uv venv --python 3.10 .venv`.
</details>

<details>
<summary><b><code>llama-cpp-python</code> fails to build on Windows</b></summary>

Use the prebuilt wheel noted in `backend/requirements.txt`, or install a C/C++ toolchain to build from source.
</details>

<details>
<summary><b>Frontend tests fail to start</b></summary>

`npm test` executes `.ts` files with Node's built-in TypeScript support and needs **Node 23+**. The app itself only needs Node 20.9+.
</details>

<details>
<summary><b>Generation is slow on CPU</b></summary>

Expected for large or hybrid models on LayerStream. Try a smaller quantized model, use `mode=auto`, or switch to a GPU-enabled PyTorch build. See [Known Limitations](#️-known-limitations).
</details>

---

## 🤝 Contributing

1. 🍴 Fork the repo
2. 🌿 Create a branch: `git checkout -b feat/amazing-feature`
3. ✅ Run tests: `python -m pytest -m "not slow"`
4. 📬 Open a Pull Request

See [AGENTS.md](AGENTS.md) for architecture details and code conventions.

---

## 📄 License

Released under the [MIT License](LICENSE). Built with ❤️ for the Open Source AI community.

<div align="center">

⭐ **If SovereignAI Edge helps you, please star the repo!** ⭐

**[⬆ Back to top](#sovereignai-edge)**

</div>
