from __future__ import annotations

import sys
import types

import pytest
from fastapi.testclient import TestClient


def _ensure_feedparser_stub() -> None:
    if "feedparser" in sys.modules:
        return
    module = types.ModuleType("feedparser")
    module.parse = lambda *args, **kwargs: {}  # type: ignore[attr-defined]
    sys.modules["feedparser"] = module


_ensure_feedparser_stub()

from src.api.main import create_app
from src.api.routers import frontend_compat


@pytest.fixture()
def client() -> TestClient:
    app = create_app()
    return TestClient(app)


def test_health_cors_preflight_allows_local_vite_origin(client: TestClient):
    response = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code in {200, 204}
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert response.headers.get("access-control-allow-credentials") == "true"


def test_vk_alias_history_routes_return_expected_shape(client: TestClient):
    group_history = client.get("/vk/group/history")
    posts_history = client.get("/vk/posts/history")

    assert group_history.status_code == 200
    assert posts_history.status_code == 200
    assert "items" in group_history.json()
    assert isinstance(group_history.json()["items"], list)
    assert "items" in posts_history.json()
    assert isinstance(posts_history.json()["items"], list)


def test_knowledge_base_files_contract(client: TestClient):
    response = client.get("/api/v1/knowledge-base/files")
    assert response.status_code == 200
    payload = response.json()
    assert "files" in payload
    assert isinstance(payload["files"], list)
    for item in payload["files"]:
        assert "name" in item
        assert "link" in item


def test_chat_endpoint_returns_text_without_kb_context(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(frontend_compat._KNOWLEDGE_STORE, "retrieve_relevant", lambda **kwargs: [])

    response = client.post(
        "/api/v1/chat",
        json={"generation_id": "g-empty", "role": "user", "text": "What do we know?"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert "text" in payload
    assert isinstance(payload["text"], str)
    assert payload["text"].strip()


def test_chat_endpoint_uses_kb_fallback_when_ai_unavailable(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    snippets = [
        {
            "title": "Brand Guide",
            "filename": "brand-guide.txt",
            "snippet": "Use concise copy and keep CTA near the top of the page.",
            "score": 1.0,
        }
    ]
    monkeypatch.setattr(frontend_compat._KNOWLEDGE_STORE, "retrieve_relevant", lambda **kwargs: snippets)
    monkeypatch.setattr(
        frontend_compat,
        "_build_text_ai_client",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("AI unavailable")),
    )

    response = client.post(
        "/api/v1/chat",
        json={"generation_id": "g-snippet", "role": "user", "text": "How to improve CTA?"},
    )

    assert response.status_code == 200
    text = response.json()["text"]
    assert "Brand Guide" in text
    assert "CTA" in text


def test_chat_reset_clears_memory_state(client: TestClient):
    first = client.post(
        "/api/v1/chat",
        json={"generation_id": "to-reset", "role": "user", "text": "hello"},
    )
    assert first.status_code == 200

    reset = client.post("/api/v1/chat/reset")
    assert reset.status_code == 200
    assert reset.json() == {"ok": True}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/seo/test-user"),
        ("GET", "/api/v1/aio/test-generation"),
        ("GET", "/api/v1/results"),
        ("POST", "/api/v1/relinking/check"),
        ("GET", "/api/v1/relinking/history"),
    ],
)
def test_seo_compat_routes_explicitly_not_implemented(client: TestClient, method: str, path: str):
    if method == "POST":
        response = client.post(path, json={})
    else:
        response = client.get(path)
    assert response.status_code == 501
    detail = str(response.json().get("detail") or "")
    assert "not implemented" in detail.lower()
