---
title: FullRAM Engine
description: High-speed monolithic inference via transformers.AutoModelForCausalLM and GGUF fallback.
---

# FullRAM Engine

`FullRAMEngine` (`backend/app/engines/fullram/executor.py`) is SovereignAI Edge's fast-path inference engine. It loads all model weights into VRAM or system RAM simultaneously to eliminate disk I/O during token generation.

---

## Architecture & Loading

1. **Primary Loader (`transformers`):**
   - Instantiates `AutoTokenizer` and `AutoModelForCausalLM` (or task-specific `AutoModel*` resolved by `TaskResolver`).
   - Uses `accelerate` `device_map="auto"` when CUDA is available (`torch.float16`), or `torch.float32` on CPU.
   - For GGUF checkpoints supported by `transformers`, passes `gguf_file=` directly.
2. **GGUF Fallback (`llama-cpp-python` / `ik-llama-cpp-python`):**
   - Used **only** when `transformers` cannot load an architecture (for example, BitNet `IQ2_BN` GGUF models).
   - `TaskResolver` treats GGUF fallback models as `causal_lm` + `is_generative=True`.

---

## Generation & Streaming

### Standard Generation (`generate`)
`model.generate()` is CPU/GPU-blocking. `FullRAMEngine` wraps it in `asyncio.to_thread(_generate)` so the FastAPI event loop remains responsive for health checks, WebSocket `/ws/metrics` broadcasts, and cancellation.

### Streaming (`generate_stream`)
Uses Hugging Face `TextIteratorStreamer` on a background `threading.Thread` and yields decoded token deltas asynchronously to `stream_response()` for SSE framing.

---

## Unloading & Memory Reclamation

When switching models or modes, `FullRAMEngine.unload()`:
1. Deletes `self.model` and `self.tokenizer` references.
2. Invokes `gc.collect()`.
3. Calls `torch.cuda.empty_cache()` when CUDA is active to reclaim VRAM immediately.

---

## Memory Formula

```text
V_full ≈ S_model + (2 * L_ctx * N_layers * D_hidden * B_precision)
```

Where `S_model` is the weight footprint and `L_ctx` is active context length.
