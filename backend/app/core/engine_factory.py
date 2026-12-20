"""Engine Factory"""
import logging
from typing import Dict, Any, Optional
from pathlib import Path
import json
import os

from app.core.memory_manager import MemoryManager
from app.engines.base import BaseEngine
from app.engines.fullram.executor import FullRAMEngine
from app.engines.layerstream.executor import LayerStreamEngine

logger = logging.getLogger(__name__)


class ModelUnavailableError(RuntimeError):
    """The model's files can't run on this install — not a server crash."""


def _weight_files(path: Path) -> list:
    """Weight files an engine can actually read from ``path``."""
    if path.is_file():
        return [path]
    if not path.is_dir():
        return []
    patterns = ("*.safetensors", "*.safetensors.enc", "*.bin",
                "*.gguf", "*.gguf.enc", "*.pt", "*.pth")
    found = []
    for pattern in patterns:
        found.extend(path.glob(pattern))
    return found


def _is_gguf(p: Path) -> bool:
    return p.name.endswith((".gguf", ".gguf.enc"))


def _transformers_reads_checkpoint(folder: Path) -> bool:
    """Does the installed transformers know this checkpoint's ``model_type``?

    Decides whether the HF weights beside a GGUF are a real alternative or a
    dead end. transformers without the family (e.g. 4.45.2 vs a ``qwen3_5``
    checkpoint) fails on load with "does not recognize this architecture".
    """
    try:
        model_type = json.loads(
            (folder / "config.json").read_text(encoding="utf-8")
        ).get("model_type", "")
    except (OSError, ValueError):
        return False
    if not model_type:
        return False
    from transformers import CONFIG_MAPPING
    return model_type in CONFIG_MAPPING


def resolve_loadable_path(model_path: str) -> str:
    """Pick what we should actually load, or raise if there is nothing.

    A model folder can hold a GGUF (the registry path may point straight at it)
    plus a complete HF checkpoint. Either backend may be the only one that
    works: a GGUF arch can be missing from transformers (Qwen3.5's ``qwen35``)
    while llama.cpp reads it, or the HF checkpoint can use a family this
    install's transformers predates. Whichever the local install can run wins.

    A half-finished download has no weights at all — reported as an unavailable
    model so the API answers 422, not 500.
    """
    path = Path(model_path)
    weights = _weight_files(path)
    if not weights:
        raise ModelUnavailableError(
            f"'{path.name}' has no model weights on disk (no .safetensors, .bin "
            "or .gguf). The download probably didn't finish — re-download it "
            "from Models."
        )

    folder = path.parent if path.is_file() else path
    # Look in the folder, not just at ``weights``: a registry path points at
    # one file, and what matters is everything beside it.
    folder_weights = _weight_files(folder)
    gguf = [p for p in folder_weights if _is_gguf(p)]
    hf_weights = [p for p in folder_weights if not _is_gguf(p)]
    if gguf and hf_weights and not _transformers_reads_checkpoint(folder):
        logger.info(
            "LOAD: transformers can't read %s; using the GGUF %s instead",
            folder.name,
            gguf[0].name,
        )
        return str(gguf[0])
    if hf_weights:
        if path.is_file():
            logger.info(
                "LOAD: %s has an HF checkpoint beside it; using that instead",
                path.name,
            )
        return str(folder)
    return str(gguf[0]) if gguf else str(folder)


class EngineFactory:
    """Factory for creating inference engines"""

    # ponytail: single MemoryManager per session — hardware doesn't change
    _shared_memory_manager: Optional[MemoryManager] = None

    def __init__(self, hardware_profile: Dict[str, Any]):
        self.hardware = hardware_profile
        if EngineFactory._shared_memory_manager is None:
            EngineFactory._shared_memory_manager = MemoryManager()
        self.memory_manager = EngineFactory._shared_memory_manager
    
    async def create_engine(
        self,
        model_path: str,
        mode: str = "auto",
        model_metadata: Optional[Dict[str, Any]] = None,
    ) -> BaseEngine:
        """Create appropriate engine"""

        # Cloud mode has no local files — model_path is "{provider_id}/{model_id}".
        # Resolve the provider from the registry and return early (before any
        # filesystem path handling mangles the provider/model id).
        if mode == "cloud":
            parts = str(model_path).split("/", 1)
            if len(parts) != 2 or not parts[0] or not parts[1]:
                raise ValueError(
                    f"Cloud model must be '<provider_id>/<model_id>', got: {model_path}"
                )
            provider_id, model_id = parts
            from app.engines.cloud import registry as cloud_registry
            # ponytail: fresh registry per load — one sqlite conn, GC'd after.
            provider = cloud_registry.CloudProviderRegistry().get_provider(provider_id)
            if provider is None:
                raise ValueError(f"Provider '{provider_id}' not found")
            from app.engines.cloud.engine import CloudAPIEngine
            return CloudAPIEngine(
                model_path=str(model_path),
                hardware=self.hardware,
                memory_manager=self.memory_manager,
                provider=provider,
                model_id=model_id,
            )

        model_path = Path(model_path)
        # Nothing loadable on disk (unfinished download) → clear error, or a
        # GGUF the installed runtime can't read while a complete HF checkpoint
        # sits next to it → load that instead. Resolved first so the size and
        # task-resolution branches below see the path we'll actually load.
        model_path = Path(resolve_loadable_path(str(model_path)))
        engine_model_path_str = str(model_path)

        # Use size_gb from registry metadata when available — avoids an O(n)
        # rglob scan across the entire model directory.
        model_size = 0
        if model_metadata and model_metadata.get("size_gb"):
            try:
                model_size = int(float(model_metadata["size_gb"]) * (1024**3))
            except (TypeError, ValueError):
                pass

        # If directory, determine model size correctly and ensure we pass the correct directory
        if model_path.is_dir():
             # If config.json exists, this is a standard HuggingFace repo
             if (model_path / "config.json").exists():
                 engine_model_path_str = str(model_path)
                 if not model_size:
                     # ponytail: os.scandir 2-level is faster than rglob for shallow HF repos
                     for entry in os.scandir(model_path):
                         if entry.is_file(follow_symlinks=False):
                             model_size += entry.stat().st_size
                         elif entry.is_dir(follow_symlinks=False):
                             for sub in os.scandir(entry):
                                 if sub.is_file(follow_symlinks=False):
                                     model_size += sub.stat().st_size
             else:
                 # Try to find GGUF or SafeTensors as fallback for size calculations
                 gguf_files = list(model_path.glob("*.gguf")) + list(model_path.glob("*.gguf.enc"))
                 if gguf_files:
                     engine_model_path_str = str(gguf_files[0])
                     if not model_size:
                         model_size = gguf_files[0].stat().st_size
                 else:
                     st_files = list(model_path.glob("*.safetensors")) + list(model_path.glob("*.safetensors.enc"))
                     if st_files:
                         engine_model_path_str = str(model_path)
                         if not model_size:
                             model_size = sum(f.stat().st_size for f in st_files)
        else:
            if not model_size:
                model_size = model_path.stat().st_size if model_path.exists() and model_path.is_file() else 0
            engine_model_path_str = str(model_path)
            
        # 1. Resolve task to determine if streaming is possible
        # For GGUF files, resolve from the parent dir (config.json lives there)
        from app.core.task_resolver import TaskResolver
        resolve_path = engine_model_path_str
        if engine_model_path_str.endswith(('.gguf', '.gguf.enc')):
            resolve_path = str(model_path.parent)
        task_metadata = TaskResolver.resolve(resolve_path)
        is_generative = task_metadata.get("is_generative", False)

        # Determine mode
        if mode == "auto":
            # Use llmfit scoring when metadata available, else legacy size-based
            if model_metadata:
                suggested = self.memory_manager.suggest_mode(
                    model_size, model_metadata=model_metadata
                )
            else:
                suggested = self.memory_manager.suggest_mode(model_size)
            if suggested == "layerstream" and task_metadata.get("supports_vision"):
                mode = "fullram"
            elif suggested == "layerstream" and not is_generative:
                # Fallback to fullram for non-generative tasks if layerstream suggested
                mode = "fullram"
            elif (suggested == "layerstream"
                  and engine_model_path_str.endswith((".gguf", ".gguf.enc"))
                  and not _transformers_reads_checkpoint(model_path.parent)):
                # LayerStream splits by loading the checkpoint through
                # transformers; a GGUF whose arch this install predates (e.g.
                # qwen35) can only be read by llama.cpp, so a "layerstream"
                # pick here dies in the splitter before any layer is written.
                # fullram hands the file to llama.cpp instead.
                logger.info(
                    "LOAD: %s is a GGUF transformers cannot read; fullram instead of layerstream",
                    model_path.name,
                )
                mode = "fullram"
            else:
                mode = suggested
                
            if mode == "insufficient":
                raise RuntimeError("Insufficient memory for any execution mode")
        
        if mode == "layerstream" and task_metadata.get("supports_vision"):
            raise ValueError("Vision models require FullRAM; LayerStream does not support image processors.")

        # Read quant_method from model metadata (set during download).
        # Maps GGUF quant strings (Q4_K_M, Q5_K_M, Q8_0) to quant_method="gguf".
        quant_method = "none"
        metadata_path = model_path / "metadata.json" if isinstance(model_path, Path) else None
        if metadata_path and metadata_path.exists():
            try:
                with open(metadata_path) as f:
                    metadata = json.load(f)
                quant_method = metadata.get("quant_method", "none")
            except Exception:
                quant_method = "none"

        # Create engine
        if mode == "fullram":
            engine = FullRAMEngine(
                model_path=engine_model_path_str,
                hardware=self.hardware,
                memory_manager=self.memory_manager,
                task_metadata=task_metadata,
            )
        elif mode == "layerstream":
            engine = LayerStreamEngine(
                model_path=engine_model_path_str,
                hardware=self.hardware,
                memory_manager=self.memory_manager,
                quant_method=quant_method
            )
        else:
            raise ValueError(f"Unknown mode: {mode}")
        
        return engine
    
    def get_recommended_mode(self, model_size_bytes: int) -> str:
        """Get recommended mode for model"""
        return self.memory_manager.suggest_mode(model_size_bytes)