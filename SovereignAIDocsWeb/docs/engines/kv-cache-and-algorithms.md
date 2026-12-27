---
title: KV Cache, Sampling & TurboQuant
description: KV cache placement strategies, Top-K/Top-P sampling, and experimental TurboQuant status.
---

# KV Cache, Sampling & TurboQuant

---

## 1. KV Cache Placement

Key-Value caching avoids recomputing attention keys and values for previously processed tokens. Both local engines manage KV cache differently:

- **FullRAM:** KV cache resides alongside model weights in **VRAM** (CUDA) or **RAM** (CPU).
- **LayerStream:** `KVCacheManager` + `HFProxyCache` (or `StatefulCache` for hybrid models) keep KV state in **system RAM**, so VRAM/active memory only needs to hold the active layer's tensors.

### Memory Growth Formula

```text
ΔKV ≈ 4 * L_ctx * N_layers * D_hidden * Precision_Bytes
```

For a 7B model (`N_layers = 32`, `D_hidden = 4096`, `fp16`), a 2048-token context requires ~2 GB for KV state alone.

---

## 2. Sampling (`engines/layerstream/sampler.py`)

`Sampler.sample()` performs **non-destructive** logit filtering:
1. Applies temperature scaling.
2. Applies Top-K filtering.
3. Applies Top-P (nucleus) filtering.
4. Draws the next token via `torch.multinomial`.

---

## 3. TurboQuant (`engines/shared/turboquant/`)

:::warning Experimental — Default OFF
`turboquant_enabled` defaults to `False` in `backend/app/config.py`. **Do not enable in production.**
:::

The TurboQuant KV-cache compression module currently **fails** the accuracy evaluation gate (`cd backend && python -m benchmarks.accuracy_eval --smoke`) on Qwen2-0.5B and Pythia-70m across all bit rates:
- The shipped codebook uses uniform centroids rather than Beta Lloyd-Max centroids.
- QJL decode scaling is a near-no-op (`~0.98x` instead of `6x` compression).

A separate vendored reference implementation lives in `llama-cpp-tq/` with its own independent test suite (`~32` test files) and `pyproject.toml`.
