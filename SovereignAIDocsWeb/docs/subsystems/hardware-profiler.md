---
title: Hardware Profiler & Memory Manager
description: Runtime hardware detection, TaskResolver AutoConfig introspection, and llmfit engine selection.
---

# Hardware Profiler & Memory Manager

SovereignAI Edge automatically adapts to the host machine at startup and on every `mode="auto"` model load.

---

## 1. Hardware Detection (`core/hardware_detector.py`)

`HardwareDetector.detect()` runs during `lifespan()` startup and records a profile into `app.state.hardware_profile` (and `hardware_profiles` in `sovereign.db`):
- **CPU:** Core count, architecture, instruction set info.
- **System RAM:** Total and available memory via `psutil`.
- **GPU / VRAM:** CUDA device name, count, and free VRAM.
- **Disk I/O:** Sequential read/write benchmark on `./workspace/` (critical for estimating LayerStream throughput on USB vs NVMe).

---

## 2. Task Resolution (`core/task_resolver.py`)

Before selecting an engine, `TaskResolver.resolve()` inspects the model's `AutoConfig.from_pretrained`:
- Determines `is_generative` and `task_type` (`causal_lm`, `seq2seq_lm`, `masked_lm`, `classification`, `vision2seq`).
- GGUF fallback models default to `causal_lm` with `is_generative=True`.
- Non-generative models that `MemoryManager` would otherwise route to LayerStream are forced to `fullram`.

---

## 3. Mode Selection (`core/memory_manager.py`)

When `mode="auto"`, `EngineFactory.create_engine()` calls `MemoryManager.suggest_mode()`:

1. **Primary (`llmfit.score_model_fit` in `core/hardware_llmfit.py`):**
   - `fit > 0.85` **and** RAM utilization `< 70%` → **`fullram`**
   - `fit > 0.60` → **`layerstream`**
   - Otherwise → insufficient memory error
2. **Threshold Fallback:**
   - CUDA free VRAM `>= 1.1x` model size → **`fullram`**
   - System RAM `>= 1.1x` model size → **`fullram`**
   - System RAM `>= 0.1x` model size → **`layerstream`**

---

## 4. Safe Model Conversion (`engines/shared/safetensors.py`)

To mitigate pickle deserialization risks (`CVE-2025-32434`) in legacy `.bin` PyTorch checkpoints, `engines/shared/safetensors.py` provides `.bin` → `.safetensors` conversion utilities.
