import json

from app.config import settings
from app.core.model_capabilities import resolve_model_capabilities


def test_unknown_capabilities_are_not_assumed(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "workspace_dir", tmp_path)
    capabilities = resolve_model_capabilities("unlisted-model", {})
    assert capabilities["vision"] is None
    assert capabilities["text_generation"] is None
    assert capabilities["context_window"] is None
    assert capabilities["source"] == "unknown"


def test_manual_provider_override_is_applied(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "workspace_dir", tmp_path)
    (tmp_path / "model_capabilities.json").write_text(json.dumps({
        "openai/gpt-vision": {
            "vision": True,
            "text_generation": True,
            "context_window": 128000,
            "provider_compatibility": {"openai": False},
        },
    }), encoding="utf-8")

    capabilities = resolve_model_capabilities(
        "gpt-vision",
        {"supports_vision": None, "is_generative": True},
        provider_type="openai",
    )
    assert capabilities["vision"] is True
    assert capabilities["multimodal_input"] is True
    assert capabilities["context_window"] == 128000
    assert capabilities["provider_compatibility"]["openai"] is False
    assert capabilities["source"] == "manual_override"
