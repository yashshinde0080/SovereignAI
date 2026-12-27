---
title: System Requirements
description: Hardware, runtime, and storage requirements for FullRAM, LayerStream, and CloudAPI modes.
---

# System Requirements

SovereignAI Edge is engineered to scale from **8 GB consumer laptops** (via LayerStream) up to **multi-GPU workstations** (via FullRAM), or **zero-local-weight** execution via CloudAPI.

---

## Hardware Profiles by Engine

| Mode | Minimum RAM | Recommended RAM / VRAM | Storage | Typical Workload |
| :--- | :--- | :--- | :--- | :--- |
| **LayerStream** | 8 GB System RAM | 8–16 GB RAM | SSD / NVMe (USB 3.0+ for portable) | 3B–8B Q4 models when model exceeds RAM/VRAM |
| **FullRAM (CPU)** | 16 GB System RAM | 16–32 GB RAM | Any | Small/medium models (`fp32` on CPU) |
| **FullRAM (CUDA)** | 8 GB System RAM + 6 GB VRAM | 16 GB+ RAM + 8–24 GB VRAM | Any | Full-speed `fp16` inference |
| **CloudAPI** | 2 GB System RAM | 4 GB RAM | Minimal | Proxying OpenAI, Anthropic, Google, Mistral, vLLM/Ollama |

:::warning Reality Check on 70B Models
The early "70B on 8 GB RAM" claim was formally retracted in `reviews/benchmark-2026-08-14.md`. LayerStream reliably enables **3B–8B Q4 models on ~8 GB RAM**; larger models are bounded by storage I/O bandwidth and CPU dequantization speed.
:::

---

## Software & Toolchain Requirements

### End Users (Portable Windows Release)
- **OS:** 64-bit Windows 10 or Windows 11 (`x64` only).
- **Dependencies:** None. Electron 28 and a frozen CPython backend (`SovereignAIBackend.exe`, CPU `torch`) are bundled.
- **Permissions:** No administrator rights, no registry writes.

### Developers (Running from Source)
- **Python:** 3.10+ (`3.11` used for PyInstaller frozen builds).
- **Package Manager (Backend):** `uv` (canonical, `uv.lock` present) or `pip`.
- **Node.js:** `20.9+` for Next.js 16 build (`23+` required for `npm test` native TypeScript test runner).
- **Package Manager (Frontend / Electron):** `npm` only (`package-lock.json` present).

---

## Network Requirements

SovereignAI Edge operates **100% offline** for local inference once models are present. Network access is only used for:
1. Downloading models from Hugging Face (`sovereign pull` or UI download).
2. First-time download of the local RAG embedding model.
3. CloudAPI requests when `mode=cloud` is explicitly selected.
