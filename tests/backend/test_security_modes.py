import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import security
from app.config import get_settings
from app.models import User
from conftest import EMP


def test_security_headers(client):
    r = client.get("/api/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]


def test_body_size_limit(client, monkeypatch):
    r = client.post("/api/chat", content=b"x" * 7_000_000, headers={**EMP, "Content-Type": "application/json"})
    assert r.status_code == 413


def test_rate_limit(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "3")
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        codes = [c.get("/api/me", headers=EMP).status_code for _ in range(5)]
    get_settings.cache_clear()
    assert codes[:3] == [200, 200, 200] and codes[3] == 429


def test_demo_mode_rejects_non_loopback(client, monkeypatch):
    monkeypatch.setattr(security, "_is_loopback", lambda host: False)
    assert client.get("/api/me", headers=EMP).status_code == 403


@pytest.mark.parametrize("host,ok", [("127.0.0.1", True), ("::1", True), ("10.0.0.5", False), ("example.com", False), (None, False)])
def test_is_loopback(host, ok):
    assert security._is_loopback(host) is ok


def test_production_mode_requires_bearer_token(monkeypatch, session):
    token = security.new_token()
    user = session.scalar(select(User).where(User.email == "alex.employee@lakeshore.example"))
    user.api_token_hash = security.hash_token(token)
    session.commit()
    monkeypatch.setenv("APP_MODE", "production")
    get_settings.cache_clear()
    from app.main import create_app

    try:
        with TestClient(create_app()) as c:
            assert c.get("/api/me", headers=EMP).status_code == 401  # demo header ignored
            assert c.get("/api/me", headers={"Authorization": "Bearer wrong"}).status_code == 401
            assert c.get("/api/me", headers={"Authorization": f"Bearer {token}"}).json()["email"] == user.email
            assert c.get("/api/demo-users").status_code == 404
    finally:
        user.api_token_hash = None
        session.commit()
        monkeypatch.setenv("APP_MODE", "demo")
        get_settings.cache_clear()


def test_tokens_are_stored_hashed():
    t = security.new_token()
    assert t.startswith("rag_") and security.hash_token(t) != t and len(security.hash_token(t)) == 64


def test_html_in_documents_is_returned_as_text_not_markup(client):
    docs = client.get("/api/documents", headers=EMP).json()
    guide = next(d for d in docs if d["family_key"] == "office-guide")
    chunks = client.get(f"/api/documents/{guide['id']}/chunks", headers=EMP).json()
    assert all("<script" not in c["text"] and "alert(" not in c["text"] for c in chunks)
    assert any(c["injection_flagged"] for c in chunks)
