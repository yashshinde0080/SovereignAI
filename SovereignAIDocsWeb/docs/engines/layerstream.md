---
title: LayerStream Engine
description: Memory-bounded inference via WeightSplitter, ThreadPoolExecutor prefetch, LRU device cache, and StatefulCache.
---

# LayerStream Engine

`LayerStreamEngine` (`backend/app/engines/layerstream/executor.py`) is SovereignAI Edge's single low-RAM inference engine. It enables **3B–8B Q4 models on ~8 GB RAM** by keeping only the active neural network layer's weights in memory during each forward pass.

:::info Single Routed Engine
Legacy duplicates (`eviction.py`, `layer_by_layer_inference.py`, `ManualStreamEngine`) were removed. `engines/layerstream/executor.py:LayerStreamEngine` is the sole LayerStream implementation.
:::

---

## Core Components (`backend/app/engines/layerstream/`)

| Module | Responsibility |
| :--- | :--- |
| `splitter.py` (`WeightSplitter`) | One-time split of monolithic weights into `embed`, `layer_N`, `norm`, `lm_head` `.safetensors` + `quant_config.json` (`none` / `int8` / `int4`). |
| `introspection.py` | Scans an `accelerate.init_empty_weights()` meta-scaffold to map transformer blocks and hybrid layers. |
| `loader.py` (`LayerWeightLoader`) | `ThreadPoolExecutor(prefetch_depth=3)` disk prefetch + LRU byte-budget device cache (pinned paths `embed`, `norm`, `lm_head` are exempt from eviction). |
| `layer_executor.py` (`LayerExecutor`) | Runs `execute_forward(prefill/decode)` layer-by-layer, dequantizing `int8`/`int4` on-device, with cached attention masks and pre-computed RoPE. |
| `kv_cache.py` | `KVCacheManager` + `HFProxyCache` for standard attention, and `StatefulCache` for hybrid architectures (e.g. Qwen3.5). |
| `sampler.py` (`Sampler`) | Non-destructive Top-K + Top-P + multinomial sampling. |
| `executor.py` (`LayerStreamEngine`) | `_gen_loop` thread orchestrating prefill → decode and rolling-window `_stream_delta` output. |

---

## Execution Pipeline

```text
1. WeightSplitter (one-time)
   Model weights ──▶ workspace/offload_cache/<model>/
                       ├── embed.safetensors       (pinned)
                       ├── layer_0..N.safetensors  (streamed + LRU cached)
                       ├── norm.safetensors        (pinned)
                       ├── lm_head.safetensors     (pinned)
                       └── quant_config.json

2. Prefill & Decode Loop (_gen_loop)
   Prompt tokens ──▶ Prefill (all prompt tokens through layers 0..N)
                       └─ populates KVCacheManager / StatefulCache
                 ──▶ Decode  (1 token/step through layers 0..N → Sampler.sample)
```

---

## Device-Cache Budget & Performance

`LayerWeightLoader` maintains an LRU device-cache budget to avoid re-reading and re-copying layers on every token when spare RAM/VRAM exists:

- **CUDA:** Budget = **50% of free VRAM**.
- **CPU:** Budget = **50% of total RAM (floor 512 MB)**.

:::warning Partial Cache Budget Churn
The device-cache budget **must cover the full per-token working set** to help. A partial budget causes store → evict → re-copy churn on every layer per token, which measured **~2x slower than no cache**.
:::

### Measured Throughput (8 GB Dev Box)
- **Qwen2-0.5B int4:** `8.0 tok/s` (after device-cache fix)
- **Qwen3.5-0.8B hybrid:** `0.48 → 1.30 tok/s` with cache resident (vs `~2.2 tok/s` FullRAM `fp32` control). On CPU, `fla`/`causal-conv1d` are CUDA-only, so LayerStream uses the pure-PyTorch GatedDeltaNet fallback.

---

## Hybrid Model Support (`StatefulCache`)

Hybrid models such as **Qwen3.5** use `StatefulCache`, which implements the **transformers 5.x hybrid protocol**:
- `has_previous_state(layer_idx)` method
- Per-layer `layers[i].conv_states` and `layers[i].recurrent_states`
- `update_conv_state()` and `update_recurrent_state()`

(The older transformers 4.x property + flat-list shape caused `TypeError: 'bool' object is not callable`, fixed 2026-09-11.)
