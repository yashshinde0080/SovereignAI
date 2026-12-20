"""Memory Management"""
import psutil
from typing import Dict, Any, Optional


class MemoryManager:
    """Manage execution-mode selection based on available memory.

    Zone bookkeeping (allocate/release/get_stats) was deleted: no engine or
    service ever called it — each engine computes its own budget. Only
    ``suggest_mode`` remains (used by EngineFactory).
    """

    def __init__(self, max_usage_percent: float = 0.75):
        self.max_usage_percent = max_usage_percent
        self._llmfit_hw = None  # cached hardware probe — hardware doesn't change mid-session

    def _get_llmfit_hw(self):
        """Lazy-init cached llmfit hardware probe."""
        if self._llmfit_hw is None:
            from llmfit.hardware import probe_hardware
            self._llmfit_hw = probe_hardware()
        return self._llmfit_hw

    def suggest_mode(self, model_size_bytes: int, model_metadata: Optional[Dict[str, Any]] = None) -> str:
        """Suggest execution mode based on memory, VRAM, and optional llmfit score.

        When model_metadata includes a name, tries llmfit for fit-scored selection.
        Falls back to simple threshold-based selection.
        """
        import torch

        # Try llmfit scoring when model metadata available
        if model_metadata and (model_metadata.get("name") or model_metadata.get("id")):
            try:
                from llmfit import score_model_fit

                model_name = (
                    model_metadata.get("name")
                    or model_metadata.get("id")
                    or ""
                )
                hw = self._get_llmfit_hw()
                fit = score_model_fit(model_name, hw)
                if fit.fit_score > 0.85 and fit.ram_required_gb < hw.ram_total_gb * 0.7:
                    return "fullram"
                elif fit.fit_score > 0.6:
                    return "layerstream"
                else:
                    return "insufficient"
            except (ImportError, Exception):
                pass

        # Legacy threshold-based selection.
        #
        # FullRAM residency: transformers materializes weights in the compute
        # dtype, so RAM usage is a multiple of the on-disk size. Measured
        # 2026-08-16 (benchmark_fullram.py): a 469 MB Q4_K_M GGUF -> ~2 GB RSS
        # delta (~4x) on the fp32 path (the GGUF dequant happens on CPU before
        # any device transfer). GGUF is detected from registry metadata
        # (quant_method == "gguf" / family == "gguf"). Full fp16/fp32 repos are
        # loaded with torch_dtype=float16 on CPU and CUDA (fullram/executor.py),
        # so their residency is the on-disk size -- the old 2x here made a
        # 0.93 GB checkpoint claim 2.1 GB and sent it to LayerStream, whose very
        # first load splits the model in RAM and died with "Not enough RAM to
        # split model (need ~1.9 GB, have 1.5 GB free)" on an 8 GB box where
        # FullRAM loads fine. The 1.15 headroom covers tokenizer + runtime
        # overhead. This is what makes "auto" mean FullRAM for models that
        # actually fit, and LayerStream otherwise.
        is_gguf = bool(
            model_metadata
            and (
                model_metadata.get("quant_method") == "gguf"
                or model_metadata.get("family") == "gguf"
            )
        )
        ram_residency = 4.0 if is_gguf else 1.0
        vram_residency = 2.0 if is_gguf else 1.0  # fp16 storage on device

        if torch.cuda.is_available():
            try:
                free_vram, _ = torch.cuda.mem_get_info()
                if model_size_bytes * vram_residency * 1.15 < free_vram:
                    return "fullram"
            except Exception:
                pass

        available_ram = psutil.virtual_memory().available

        if model_size_bytes * ram_residency * 1.15 < available_ram:
            return "fullram"
        # LayerStream: only the working set is resident once the model is split
        # (0.1x). A cold split materializes the whole model and its own
        # preflight refuses below 2x -- that load now surfaces as a capacity
        # error instead of being picked for a model FullRAM can hold.
        elif model_size_bytes * 0.1 < available_ram:
            return "layerstream"
        else:
            return "insufficient"
