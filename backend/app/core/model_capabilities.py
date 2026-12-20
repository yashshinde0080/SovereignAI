"""Conservative model capability resolution with explicit local overrides."""

import json
import logging

from app.config import settings
from app.schemas.models import ModelCapabilities

logger = logging.getLogger(__name__)
_CAPABILITY_KEYS = {
    "text_generation",
    "vision",
    "multimodal_input",
    "context_window",
    "provider_compatibility",
}


def _manual_override(model_id: str, provider_type: str | None) -> dict:
    path = settings.workspace_dir / "model_capabilities.json"
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        logger.warning("Cannot read model capability overrides from %s: %s", path, exc)
        return {}
    if not isinstance(entries, dict):
        logger.warning("Ignoring invalid capability overrides in %s", path)
        return {}
    keys = [f"{provider_type}/{model_id}", model_id] if provider_type else [model_id]
    override = next((entries[key] for key in keys if isinstance(entries.get(key), dict)), {})
    valid = {}
    for key, value in override.items():
        if key not in _CAPABILITY_KEYS:
            continue
        if key in {"text_generation", "vision", "multimodal_input"} and isinstance(value, bool):
            valid[key] = value
        elif key == "context_window" and isinstance(value, int) and 0 < value <= 1_000_000_000:
            valid[key] = value
        elif key == "provider_compatibility" and isinstance(value, dict):
            valid[key] = {name: flag for name, flag in value.items() if isinstance(flag, bool)}
    return valid


def resolve_model_capabilities(
    model_id: str,
    task_metadata: dict | None = None,
    *,
    provider_type: str | None = None,
) -> dict:
    """Return known capabilities; unknown vision support remains unknown/false."""
    metadata = task_metadata or {}
    context_window = metadata.get("context_window")
    override = _manual_override(model_id, provider_type)
    compatibility = dict(override.get("provider_compatibility", {}))
    capabilities = {
        "model_id": model_id,
        "text_generation": metadata.get("is_generative"),
        "vision": metadata.get("supports_vision"),
        "multimodal_input": metadata.get(
            "multimodal_input",
            metadata.get("input_modality") == "multimodal" if metadata else None,
        ),
        "context_window": context_window if isinstance(context_window, int) and context_window > 0 else None,
        "provider_compatibility": compatibility,
        "source": "model_config" if metadata.get("supports_vision") is not None else "unknown",
    }

    for key in _CAPABILITY_KEYS:
        if key in override:
            capabilities[key] = override[key]
            capabilities["source"] = "manual_override"
    if "vision" in override and override["vision"] and "multimodal_input" not in override:
        capabilities["multimodal_input"] = override["vision"]

    if provider_type:
        if provider_type not in capabilities["provider_compatibility"]:
            capabilities["provider_compatibility"][provider_type] = (
                provider_type in {"openai", "anthropic", "google", "mistral", "custom"}
            )
    return ModelCapabilities(**capabilities).model_dump()
