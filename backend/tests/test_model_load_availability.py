"""Model-file problems must be reported as client errors, never a 500.

Two real failures from the field:

1. A model folder holding a GGUF (registry path points at the GGUF) plus a
   complete HF checkpoint. Qwen3.5's GGUF arch ``qwen35`` isn't in
   transformers and llama.cpp may be absent, so the GGUF can't load — but the
   HF weights beside it load fine. Load the HF checkpoint.
2. A half-finished download: config.json only, no weights. Nothing can load
   it; say so instead of an opaque 500.
"""
from pathlib import Path

import pytest

from app.core.engine_factory import (
    ModelUnavailableError,
    resolve_loadable_path,
)


def test_gguf_path_with_supported_hf_checkpoint_uses_the_checkpoint(tmp_path):
    # "llama" exists in every transformers version this project ships against.
    (tmp_path / "config.json").write_text('{"model_type": "llama"}')
    (tmp_path / "model.safetensors").write_bytes(b"\0")
    gguf = tmp_path / "model-Q4_0.gguf"
    gguf.write_bytes(b"\0")

    assert resolve_loadable_path(str(gguf)) == str(tmp_path)


def test_gguf_wins_when_installed_transformers_cannot_read_the_checkpoint(tmp_path):
    """The field bug: transformers lacked the family, llama.cpp read the GGUF.

    A ``model_type`` no transformers release knows stands in for whatever
    family a given install predates (``qwen3_5`` on 4.45.2).
    """
    (tmp_path / "config.json").write_text('{"model_type": "no_such_family_xyz"}')
    (tmp_path / "model.safetensors").write_bytes(b"\0")
    gguf = tmp_path / "model-Q4_0.gguf"
    gguf.write_bytes(b"\0")

    assert resolve_loadable_path(str(gguf)) == str(gguf)
    # Requesting the folder instead of the file makes the same call.
    assert resolve_loadable_path(str(tmp_path)) == str(gguf)


def test_lone_gguf_is_loaded_directly(tmp_path):
    gguf = tmp_path / "model-Q4_K_M.gguf"
    gguf.write_bytes(b"\0")

    assert resolve_loadable_path(str(gguf)) == str(gguf)
    # A folder whose only weights are GGUF resolves to that file too.
    assert resolve_loadable_path(str(tmp_path)) == str(gguf)


def test_hf_checkpoint_dir_is_used_as_is(tmp_path):
    (tmp_path / "config.json").write_text("{}")
    (tmp_path / "model.safetensors").write_bytes(b"\0")

    assert resolve_loadable_path(str(tmp_path)) == str(tmp_path)


def test_pytorch_bin_counts_as_weights(tmp_path):
    (tmp_path / "config.json").write_text("{}")
    (tmp_path / "pytorch_model.bin").write_bytes(b"\0")

    assert resolve_loadable_path(str(tmp_path)) == str(tmp_path)


def test_unfinished_download_raises_a_clear_error(tmp_path):
    (tmp_path / "config.json").write_text('{"model_type": "llama"}')
    (tmp_path / ".cache").mkdir()

    with pytest.raises(ModelUnavailableError, match="no model weights"):
        resolve_loadable_path(str(tmp_path))


def test_missing_path_raises_rather_than_returning_it(tmp_path):
    with pytest.raises(ModelUnavailableError):
        resolve_loadable_path(str(tmp_path / "not-downloaded"))


def test_load_endpoint_maps_unavailable_model_to_422(tmp_path, monkeypatch):
    """The 500 from the field: half-finished model, no weights."""
    import asyncio

    from app.api.models import load_model as load_endpoint
    from app.schemas.models import LoadRequest
    from app.services.model_manager import ModelManager

    engine_dir = tmp_path / "tinyllama-1b"
    engine_dir.mkdir()
    (engine_dir / "config.json").write_text('{"model_type": "llama"}')

    class _Registry:
        async def list_models(self):
            return [{"id": "tinyllama-1b", "name": "tinyllama-1b",
                     "path": str(engine_dir), "size_gb": 0.0}]

        async def bulk_upsert(self, models):
            pass

    manager = object.__new__(ModelManager)
    manager.registry = _Registry()
    manager.models_dir = tmp_path
    manager._load_lock = asyncio.Lock()
    manager._download_tasks = {}
    app_state = type("S", (), {})()
    app_state.hardware_profile = {}
    app_state.model_manager = manager
    app_state.active_engine = None
    app_state.active_model = None
    app_state.active_mode = None
    manager.app = type("A", (), {"state": app_state})()

    request = type("R", (), {"app": type("A", (), {"state": app_state})()})()

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        asyncio.run(load_endpoint(request, LoadRequest(model="tinyllama-1b", mode="auto")))

    assert exc.value.status_code == 422
    assert "no model weights" in exc.value.detail
