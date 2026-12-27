---
title: Known Gaps & Engineering Notes
description: Documented limitations, experimental modules, and non-obvious behaviors.
---

# Known Gaps & Engineering Notes

This page tracks known architectural constraints and experimental features in SovereignAI Edge.

---

## 1. TurboQuant KV-Cache Compression (Default OFF)
- `turboquant_enabled` defaults to `False` in `backend/app/config.py`.
- The eval gate (`python -m benchmarks.accuracy_eval --smoke`) fails on Qwen2-0.5B and Pythia-70m across all bit rates because the shipped codebook uses uniform centroids (not Beta Lloyd-Max) and QJL decode scaling is a near-no-op (`~0.98x`).

---

## 2. Plugin Sandbox Scope
- `PluginSandbox` (`backend/app/plugins/sandbox.py`) enforces a **30-second execution timeout** only.
- On Windows, there is no filesystem, network, or memory isolation for loaded Python plugins.

---

## 3. Launch Scripts vs. `backend/main.py` Host/Port
- `launch.bat` and `launch.sh` hardcode `--host 127.0.0.1 --port 8000` when invoking `uvicorn app.main:app`.
- `backend/main.py:get_server_config()` reads `security.api_port` and `security.bind_localhost_only` from `sovereign_settings.db`. Run `python main.py` from `backend/` when you need LAN binding or custom ports.

---

## 4. LayerStream CPU Hybrid Fallback & Cache Budget
- `fla` / `causal-conv1d` kernels are CUDA-only; CPU inference for hybrid models (e.g., Qwen3.5) uses the pure-PyTorch GatedDeltaNet fallback.
- The `LayerWeightLoader` device-cache budget must cover the full per-token working set; partial budgets cause store → evict → re-copy churn that is slower than running without a cache.

---

## 5. Optional `config/storage.toml`
- `backend/app/main.py` references `config/storage.toml`, which does not exist by default; the backend falls back cleanly to `Settings` defaults.
