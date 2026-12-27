---
title: Inference Engines Overview
description: Comparison of FullRAM, LayerStream, and CloudAPI engines and the BaseEngine interface.
---

# Inference Engines Overview

SovereignAI Edge routes all inference through three implementations of a single abstract base class (`backend/app/engines/base.py:BaseEngine`):

1. **`FullRAMEngine`** (`engines/fullram/executor.py`) — Loads the entire model into RAM/VRAM for maximum throughput.
2. **`LayerStreamEngine`** (`engines/layerstream/executor.py`) — Streams individual layers from disk per forward pass for low-RAM machines.
3. **`CloudAPIEngine`** (`engines/cloud/engine.py`) — Proxies requests to external cloud APIs with Fernet-encrypted API keys and zero local model weights.

---

## Comparison Matrix

| Property | FullRAM | LayerStream | CloudAPI |
| :--- | :--- | :--- | :--- |
| **Primary Goal** | Maximum tok/s speed | Run 3B–8B Q4 models on ~8 GB RAM | Offload inference to cloud providers |
| **Weights in RAM/VRAM** | Entire model | Active layer + pinned embed/norm/head + device cache | Zero local weights |
| **Pre-processing** | None (direct load) | One-time `WeightSplitter` into `offload_cache/` | Provider registration + API key encryption |
| **Precision** | `fp16` (CUDA) / `fp32` (CPU) | `none` / `int8` / `int4` per-layer `.safetensors` | Provider-managed |
| **Streaming** | `TextIteratorStreamer` thread | Rolling-window `_stream_delta` in `_gen_loop` | Provider HTTP SSE translation |
| **GGUF Support** | `transformers` `gguf_file=` or `llama_cpp` fallback | Safetensors split cache | N/A |
| **Memory Selection** | `llmfit > 0.85` & RAM `< 70%` (or 1.1x threshold) | `llmfit > 0.6` (or 0.1x RAM threshold) | Explicit `mode="cloud"` |

---

## The `BaseEngine` Contract

All engines implement the same 5 abstract methods in `backend/app/engines/base.py`:

```python
class BaseEngine(ABC):
    @abstractmethod
    async def load(self) -> None: ...

    @abstractmethod
    async def unload(self) -> None: ...

    @abstractmethod
    async def generate(self, input_data: Dict[str, Any], **kwargs) -> Dict[str, Any]: ...

    @abstractmethod
    async def generate_stream(
        self, input_data: Dict[str, Any], **kwargs
    ) -> AsyncGenerator[Dict[str, Any], None]: ...

    @abstractmethod
    def get_memory_usage(self) -> Dict[str, Any]: ...
```

`ModelManager` and `/v1/chat/completions` never branch on engine-specific internals during generation—they call `engine.generate()` or `engine.generate_stream()` uniformly.
