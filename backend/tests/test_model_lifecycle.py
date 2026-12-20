"""Explicit model lifecycle (docker-style): load/unload/status, no auto-load.

Tests the HTTP surface without lifespan (like test_files_upload.py): a fake
model manager records load calls so we can assert that chat send, mode switch
and settings save never trigger a hidden load.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app


class _FakeEngine:
    mode = "fullram"
    is_generating = False
    task_metadata = {"task_type": "causal_lm", "is_generative": True}

    def __init__(self):
        self.unloaded = False

    async def unload(self):
        self.unloaded = True

    def get_memory_usage(self):
        return {"ram_gb": 1.0}


class _FakeManager:
    def __init__(self):
        self.loads = []
        self.lifecycle_state = "unloaded"
        self.loaded_at = None
        self.last_activity = 0.0

    async def load_model(self, model_id, mode="auto"):
        self.loads.append((model_id, mode))
        app.state.active_engine = _FakeEngine()
        app.state.active_model = model_id
        app.state.active_mode = "fullram" if mode in ("auto", "fullram") else mode
        self.lifecycle_state = "ready"
        self.loaded_at = 1700000000.0
        return {"status": "loaded", "state": "ready", "model": model_id, "mode": app.state.active_mode}

    async def unload_model(self):
        engine = app.state.active_engine
        if engine is not None:
            await engine.unload()
        app.state.active_engine = None
        app.state.active_model = None
        app.state.active_mode = None
        self.lifecycle_state = "unloaded"
        self.loaded_at = None
        return {
            "status": "unloaded",
            "state": "unloaded",
            "ram_before_mb": 100.0,
            "ram_after_mb": 50.0,
            "ram_dropped_mb": 50.0,
        }

    async def list_models(self):
        return []


class _FakeSettings:
    def get_general(self):
        return {"default_mode": "auto", "idle_unload_minutes": 0}

    def build_system_prompt(self, agent=None):
        return ""

    def get_system_prompt(self):
        return ""

    def get_parental_controls(self):
        return None


@pytest.fixture()
def client(monkeypatch):
    manager = _FakeManager()
    app.state.model_manager = manager
    app.state.settings_service = _FakeSettings()
    app.state.active_engine = None
    app.state.active_model = None
    app.state.active_mode = None
    app.state.target_mode = None
    app.state.vector_store = None
    app.state.hardware_profile = {}
    monkeypatch.setattr("app.files.store.FileStore", lambda *a, **k: None)
    yield TestClient(app), manager
    app.state.active_engine = None
    app.state.active_model = None
    app.state.active_mode = None


def test_status_starts_unloaded(client):
    http, _ = client
    r = http.get("/v1/models/status")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["state"] == "unloaded"
    assert body["loaded"] is False
    assert body["loaded_models"] == []


def test_send_without_loaded_model_is_blocked_with_load_message(client):
    http, manager = client
    r = http.post("/v1/chat/completions", json={
        "messages": [{"role": "user", "content": "hi"}],
        "stream": False,
    })
    assert r.status_code == 400, r.text
    message = r.json()["error"]["message"]
    assert "No model loaded" in message
    assert "Load a model" in message
    assert manager.loads == []  # never auto-loads on send


def test_load_by_id_with_slash_and_unload(client):
    http, manager = client
    model_id = "Qwen/Qwen2.5-0.5B-Instruct"
    r = http.post(f"/v1/models/{model_id}/load?mode=fullram")
    assert r.status_code == 200, r.text
    assert manager.loads == [(model_id, "fullram")]

    status = http.get("/v1/models/status").json()
    assert status["state"] == "ready"
    assert status["loaded"] is True
    assert status["model"] == model_id
    assert status["loaded_models"][0]["id"] == model_id

    engine = app.state.active_engine
    r = http.post(f"/v1/models/{model_id}/unload")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["state"] == "unloaded"
    assert body["ram_dropped_mb"] == 50.0
    assert engine.unloaded is True
    assert http.get("/v1/models/status").json()["state"] == "unloaded"


def test_mode_switch_only_sets_target_for_next_load(client):
    http, manager = client
    model_id = "Qwen/Qwen2.5-0.5B-Instruct"
    http.post(f"/v1/models/{model_id}/load?mode=fullram")
    assert manager.loads == [(model_id, "fullram")]

    r = http.post("/v1/chat/mode/switch?mode=layerstream")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "target_set"
    assert body["reloaded"] is False
    assert manager.loads == [(model_id, "fullram")]  # no reload on engine switch
    assert app.state.active_mode == "fullram"
    assert http.get("/v1/models/status").json()["target_mode"] == "layerstream"

    # Next explicit load without mode uses the target mode.
    http.post(f"/v1/models/{model_id}/load")
    assert manager.loads[-1] == (model_id, "layerstream")


def test_unload_unknown_model_is_404(client):
    http, manager = client
    http.post("/v1/models/Qwen/Model-A/load")
    r = http.post("/v1/models/Qwen/Other-Model/unload")
    assert r.status_code == 404
    assert app.state.active_model == "Qwen/Model-A"
