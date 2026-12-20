"""Models API Endpoints"""
import logging
from typing import Dict, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Request, BackgroundTasks

logger = logging.getLogger(__name__)

from app.schemas.models import (
    ModelInfo,
    PullRequest,
    PullStatus,
    LoadRequest,
    RecommendRequest,
    RecommendResult,
)
from app.services.model_manager import ModelManager  # noqa: E402  (annotation type; avoids import cycle at module load)


def _to_epoch(created_at) -> int:
    """Convert created_at (int, float, ISO string, or None) to Unix epoch seconds."""
    if created_at is None:
        return 0
    if isinstance(created_at, (int, float)):
        return int(created_at)
    try:
        return int(datetime.fromisoformat(str(created_at)).replace(tzinfo=timezone.utc).timestamp())
    except (ValueError, TypeError, OverflowError):
        return 0


router = APIRouter()


@router.get("/")
async def list_models(request: Request):
    """List installed models (OpenAI-compatible shape)."""
    models = await request.app.state.model_manager.list_models()
    return {
        "object": "list",
        "models": models,
        "data": [
            {
                "id": m.get("name", m.get("id", "unknown")),
                "object": "model",
                "created": _to_epoch(m.get("created_at")),
                "owned_by": "local",
            }
            for m in models
        ],
    }


@router.post("/recommend", response_model=list[RecommendResult])
async def recommend_models(
    request: Request,
    rec: RecommendRequest,
):
    """Recommend models for hardware + use case via llmfit.

    Returns top-N models scored by fit, speed, quality.
    Falls back to static list if llmfit unavailable.
    """
    try:
        from llmfit import recommend as llmfit_recommend
        from llmfit.hardware import probe_hardware

        hw = probe_hardware()
        if rec.max_ram_gb:
            hw.ram_total_gb = min(hw.ram_total_gb, rec.max_ram_gb)

        results = llmfit_recommend(
            hardware=hw,
            use_case=rec.use_case,
            prefer_speed=rec.prefer_speed,
            top_n=rec.top_n,
        )
        return [
            RecommendResult(
                name=r.name,
                fit_score=r.fit_score,
                est_tok_s=r.est_tok_s,
                ram_gb=r.ram_gb,
                context=r.context,
                quant=r.quant,
                quality_score=getattr(r, "quality_score", 0.0),
                backend=getattr(r, "backend", "llama.cpp"),
                download_url=getattr(r, "download_url", ""),
                reasoning=getattr(r, "reasoning", ""),
            )
            for r in results
        ]
    except ImportError:
        # llmfit not installed -- return static fallback
        return _fallback_recommendations(rec)
    except Exception as e:
        logger.warning("llmfit recommend failed, using fallback: %s", e)
        return _fallback_recommendations(rec)


def _is_capacity_error(msg: str) -> bool:
    """True for OOM / disk-full style errors — mapped to HTTP 507."""
    lowered = msg.lower()
    return any(
        k in lowered
        for k in ("out of memory", "insufficient memory", "not enough memory",
                  "cuda out of memory", "no space left", "not enough free disk",
                  "disk space", "cannot allocate memory",
                  # LayerStream's split preflight words it this way; without it a
                  # low-RAM load answered 500 "internal error" instead of the
                  # 507 the UI shows as a capacity hint ("use FullRAM mode").
                  "not enough ram")
    )


def _fallback_recommendations(rec: RecommendRequest) -> list[RecommendResult]:
    """Static fallback when llmfit unavailable."""
    fallback = [
        RecommendResult(
            name="Qwen2.5-Coder-7B-Instruct-Q4_K_M",
            fit_score=0.85, est_tok_s=35, ram_gb=5.2, context=32768,
            quant="Q4_K_M", quality_score=0.78, backend="llama.cpp",
            download_url="", reasoning="Well-balanced coding model for most hardware",
        ),
        RecommendResult(
            name="Phi-3.5-mini-instruct-Q4_K_M",
            fit_score=0.92, est_tok_s=50, ram_gb=2.8, context=131072,
            quant="Q4_K_M", quality_score=0.72, backend="llama.cpp",
            download_url="", reasoning="Lightweight, fast, fits nearly any device",
        ),
        RecommendResult(
            name="Llama-3.2-3B-Instruct-Q4_K_M",
            fit_score=0.90, est_tok_s=55, ram_gb=2.2, context=131072,
            quant="Q4_K_M", quality_score=0.69, backend="llama.cpp",
            download_url="", reasoning="Smallest Llama 3, great for low-RAM systems",
        ),
        RecommendResult(
            name="Mistral-7B-Instruct-v0.3-Q4_K_M",
            fit_score=0.87, est_tok_s=38, ram_gb=4.8, context=32768,
            quant="Q4_K_M", quality_score=0.80, backend="llama.cpp",
            download_url="", reasoning="Solid general-purpose 7B with large context",
        ),
    ]
    # Filter by RAM if specified
    if rec.max_ram_gb:
        fallback = [m for m in fallback if m.ram_gb <= rec.max_ram_gb]
    if rec.prefer_speed:
        fallback.sort(key=lambda m: m.est_tok_s, reverse=True)
    else:
        fallback.sort(key=lambda m: m.fit_score, reverse=True)
    return fallback[: rec.top_n]


@router.post("/pull")
async def pull_model(
    request: Request, 
    pull_request: PullRequest,
    background_tasks: BackgroundTasks
):
    """Pull/download a model"""
    model_manager = request.app.state.model_manager
    
    # Check if already downloading
    if model_manager.is_downloading(pull_request.model):
        return {"status": "already_downloading", "model": pull_request.model}
    
    # Check if already exists
    if await model_manager.model_exists(pull_request.model):
        return {"status": "exists", "model": pull_request.model}
    
    # Start download in background
    background_tasks.add_task(
        model_manager.download_model,
        pull_request.model,
        pull_request.quant
    )
    
    return {"status": "downloading", "model": pull_request.model}


@router.get("/pull/status/{model_name:path}")
async def pull_status(request: Request, model_name: str):
    """Get download status"""
    status = request.app.state.model_manager.get_download_status(model_name)
    return PullStatus(**status)


async def _http_load(manager: ModelManager, model_id: str, mode: str):
    """Run manager.load_model and map failures to HTTP errors."""
    try:
        return await manager.load_model(model_id=model_id, mode=mode)
    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            raise HTTPException(status_code=404, detail=msg)
        raise HTTPException(status_code=400, detail=f"Model configuration error: {msg}")
    except MemoryError as e:
        # Out-of-memory during load — client should pick a smaller quant / LayerStream
        raise HTTPException(status_code=507, detail=f"Insufficient memory: {e}")
    except RuntimeError as e:
        msg = str(e)
        # Full traceback must survive a frozen backend's invisible console.
        logger.exception("Failed to load model %s", model_id)
        # Model files can't run here (unfinished download, format this install
        # can't read) — the user must pick or re-download a model, not retry.
        from app.core.engine_factory import ModelUnavailableError
        if isinstance(e, ModelUnavailableError):
            raise HTTPException(status_code=422, detail=msg)
        # Unsupported arch/format is a client-side model choice issue, not a server crash
        if "not supported" in msg.lower() or "architecture" in msg.lower():
            raise HTTPException(status_code=422, detail=msg)
        # OOM / disk-full are capacity errors, not crashes — 507 so the client
        # can distinguish "try again" from "change what you asked for"
        if _is_capacity_error(msg):
            raise HTTPException(status_code=507, detail=msg)
        raise HTTPException(status_code=500, detail=f"Failed to load model: {msg}")
    except OSError as e:
        # e.g. "No space left on device" mid-download/extract
        if _is_capacity_error(str(e)):
            raise HTTPException(status_code=507, detail=str(e))
        raise HTTPException(status_code=500, detail=f"Failed to load model: {e}")
    except Exception as e:
        logger.exception("Failed to load model %s", model_id)
        raise HTTPException(status_code=500, detail=f"Failed to load model: {str(e)}")


def _resolve_target_mode(app, explicit: Optional[str] = None) -> str:
    """Mode for an explicit load: request > /mode/switch target > settings default."""
    if explicit:
        return explicit
    target = getattr(app.state, "target_mode", None)
    if target:
        return target
    try:
        general = app.state.settings_service.get_general() or {}
        return general.get("default_mode") or "auto"
    except Exception:
        return "auto"


@router.post("/load")
async def load_model(request: Request, load_request: LoadRequest):
    """Load model into RAM/VRAM"""
    manager: ModelManager = request.app.state.model_manager
    mode = load_request.mode
    if not mode or mode == "auto":
        mode = _resolve_target_mode(request.app, None)
    return await _http_load(manager, load_request.model, mode)


@router.post("/unload")
async def unload_model(request: Request):
    """Unload active model"""
    manager: ModelManager = request.app.state.model_manager
    return await manager.unload_model()


def _ram_snapshot() -> Dict[str, Optional[float]]:
    try:
        import psutil
        return {
            "rss_mb": round(psutil.Process().memory_info().rss / (1024 * 1024), 1),
            "available_gb": round(psutil.virtual_memory().available / (1024 ** 3), 2),
        }
    except Exception:
        return {"rss_mb": None, "available_gb": None}


@router.get("/status")
async def model_status(request: Request):
    """docker-style lifecycle status: unloaded -> loading -> ready -> unloading."""
    app = request.app
    manager = getattr(app.state, "model_manager", None)
    engine = getattr(app.state, "active_engine", None)
    state = getattr(manager, "lifecycle_state", None)
    if not state:
        state = "ready" if engine is not None else "unloaded"
    idle_minutes = 0
    try:
        idle_minutes = int((app.state.settings_service.get_general() or {}).get("idle_unload_minutes") or 0)
    except Exception:
        pass
    general_default = "auto"
    try:
        general_default = (app.state.settings_service.get_general() or {}).get("default_mode") or "auto"
    except Exception:
        pass

    ram_usage = {}
    if engine is not None:
        try:
            ram_usage = engine.get_memory_usage() or {}
        except Exception:
            ram_usage = {}
    model = getattr(app.state, "active_model", None)
    mode = getattr(app.state, "active_mode", None)
    loaded_models = []
    if engine is not None and model:
        loaded_models.append({
            "id": model,
            "mode": mode,
            "state": state,
            "size": ram_usage,
            "loaded_at": getattr(manager, "loaded_at", None),
        })
    return {
        "state": state,
        "loaded": engine is not None,
        "model": model,
        "mode": mode,
        "target_mode": getattr(app.state, "target_mode", None) or general_default,
        "loaded_at": getattr(manager, "loaded_at", None),
        "ram_usage": ram_usage,
        "ram": _ram_snapshot(),
        "idle_unload_minutes": idle_minutes,
        "loaded_models": loaded_models,
    }


@router.post("/{model_id:path}/load")
async def load_model_by_id(request: Request, model_id: str, mode: Optional[str] = None):
    """Explicit load: POST /v1/models/{id}/load (id may contain '/')."""
    manager: ModelManager = request.app.state.model_manager
    target_mode = _resolve_target_mode(request.app, mode)
    return await _http_load(manager, model_id, target_mode)


@router.post("/{model_id:path}/unload")
async def unload_model_by_id(request: Request, model_id: str):
    """Explicit unload: POST /v1/models/{id}/unload."""
    app = request.app
    manager: ModelManager = app.state.model_manager
    active = getattr(app.state, "active_model", None)
    if active is None:
        return {"status": "unloaded", "state": "unloaded", "model": model_id}
    if active != model_id:
        from app.services.model_manager import _fuzzy_match_model
        models = await manager.list_models()
        match = _fuzzy_match_model(models, model_id)
        if not match or match.get("id") != active:
            raise HTTPException(status_code=404, detail=f"Model '{model_id}' is not loaded (active: '{active}')")
    return await manager.unload_model()


@router.post("/refresh")
async def refresh_models(request: Request):
    """Scan models directory and update registry"""
    manager: ModelManager = request.app.state.model_manager
    await manager.scan_installed()
    models = await manager.list_models()
    return {"status": "refreshed", "count": len(models)}


@router.get("/current")
async def get_current_model(request: Request):
    """Get metadata about currently loaded model for dynamic task UI routing"""
    app = request.app
    if not app.state.active_engine:
        return {"loaded": False}
        
    engine = app.state.active_engine
    
    # Try fetching task_metadata
    task_info = getattr(engine, "task_metadata", {})
    if not task_info:
        # Fallback
        from app.core.task_resolver import TaskResolver
        task_info = TaskResolver.resolve(engine.model_path)

    from app.core.model_capabilities import resolve_model_capabilities
    provider_type = getattr(engine, "provider", {}).get("provider_type")
    capabilities = resolve_model_capabilities(
        getattr(engine, "model_id", app.state.active_model),
        task_info,
        provider_type=provider_type,
    )
        
    return {
        "loaded": True,
        "model": app.state.active_model,
        "mode": app.state.active_mode,
        "experimental": getattr(engine, "experimental", False),
        "task_type": task_info.get("task_type", "unknown"),
        "input_modality": task_info.get("input_modality", "text"),
        "is_generative": task_info.get("is_generative", False),
        "supports_vision": capabilities["vision"],
        "capabilities": capabilities,
        "ram_usage": getattr(engine, "get_memory_usage", lambda: {})()
    }


@router.get("/{model_name:path}", response_model=ModelInfo)
async def get_model(request: Request, model_name: str):
    """Get model details"""
    model = await request.app.state.model_manager.get_model(model_name)
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    return ModelInfo(**model)


@router.delete("/{model_name:path}")
async def delete_model(request: Request, model_name: str):
    """Delete a model"""
    model_manager = request.app.state.model_manager
    
    # Check if model is currently loaded
    if request.app.state.active_model == model_name:
        raise HTTPException(
            status_code=400, 
            detail="Cannot delete currently loaded model"
        )
    
    success = await model_manager.delete_model(model_name)
    if not success:
        raise HTTPException(status_code=404, detail="Model not found")
    
    return {"status": "deleted", "model": model_name}