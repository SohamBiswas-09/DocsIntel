"""Security, JWT authentication, cross-user authorization, and rate-limit tests."""

import uuid
from datetime import timedelta

import pymupdf
from fastapi.testclient import TestClient

from app.config.settings import Settings
from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token


def _make_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Confidential Invoice")
    raw = doc.tobytes()
    doc.close()
    return raw


def test_register_login_duplicate_and_profile_flow(
    unauthenticated_client: TestClient,
) -> None:
    reg = unauthenticated_client.post(
        "/api/auth/register",
        json={
            "email": "Alice@Example.com",
            "password": "StrongPassword123!",
            "full_name": "Alice Smith",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    assert reg.json()["user"]["email"] == "alice@example.com"

    # Duplicate email -> 409
    dup = unauthenticated_client.post(
        "/api/auth/register",
        json={"email": "alice@example.com", "password": "AnotherPassword123!"},
    )
    assert dup.status_code == 409

    # Wrong password -> 401
    bad_login = unauthenticated_client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # Valid login -> 200
    good_login = unauthenticated_client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert good_login.status_code == 200
    assert good_login.json()["access_token"]

    # /api/auth/me with valid Bearer token
    me = unauthenticated_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


def test_unauthenticated_and_invalid_tokens_rejected(
    unauthenticated_client: TestClient,
    test_settings: Settings,
) -> None:
    assert unauthenticated_client.get("/api/documents").status_code == 401
    assert unauthenticated_client.get("/api/stats/summary").status_code == 401
    assert unauthenticated_client.get(f"/api/jobs/{uuid.uuid4()}").status_code == 401
    assert unauthenticated_client.get("/api/auth/me").status_code == 401

    # Tampered token
    tampered = unauthenticated_client.get(
        "/api/documents", headers={"Authorization": "Bearer not.a.valid.jwt"}
    )
    assert tampered.status_code == 401

    # Expired token
    expired_token = create_access_token(
        subject=str(uuid.uuid4()),
        settings=test_settings,
        expires_delta=timedelta(seconds=-10),
    )
    expired = unauthenticated_client.get(
        "/api/documents", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert expired.status_code == 401


def test_cross_user_document_and_job_isolation(
    unauthenticated_client: TestClient,
) -> None:
    # Register User A and User B
    user_a = unauthenticated_client.post(
        "/api/auth/register",
        json={"email": "user_a@example.com", "password": "PasswordA123!"},
    ).json()
    user_b = unauthenticated_client.post(
        "/api/auth/register",
        json={"email": "user_b@example.com", "password": "PasswordB123!"},
    ).json()

    headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    # User A uploads a document
    up = unauthenticated_client.post(
        "/api/documents/upload",
        files={"file": ("secret_a.pdf", _make_pdf(), "application/pdf")},
        headers=headers_a,
    )
    assert up.status_code == 202
    doc_id = up.json()["document"]["id"]
    job_id = up.json()["job_id"]

    # User B sees 0 documents and 0 stats
    assert unauthenticated_client.get("/api/documents", headers=headers_b).json()["total"] == 0
    assert (
        unauthenticated_client.get("/api/stats/summary", headers=headers_b).json()[
            "total_documents"
        ]
        == 0
    )

    # User B cannot read, download, export, poll job, reprocess, or delete User A's document
    assert (
        unauthenticated_client.get(f"/api/documents/{doc_id}", headers=headers_b).status_code == 404
    )
    assert (
        unauthenticated_client.get(f"/api/documents/{doc_id}/file", headers=headers_b).status_code
        == 404
    )
    assert (
        unauthenticated_client.get(
            f"/api/documents/{doc_id}/export/json", headers=headers_b
        ).status_code
        == 404
    )
    assert unauthenticated_client.get(f"/api/jobs/{job_id}", headers=headers_b).status_code == 404
    assert (
        unauthenticated_client.post(
            f"/api/documents/{doc_id}/reprocess", headers=headers_b
        ).status_code
        == 404
    )
    assert (
        unauthenticated_client.delete(f"/api/documents/{doc_id}", headers=headers_b).status_code
        == 404
    )

    # User A still owns and can access their document
    assert (
        unauthenticated_client.get(f"/api/documents/{doc_id}", headers=headers_a).status_code == 200
    )


def test_rate_limiter_enforces_429_when_enabled(
    unauthenticated_client: TestClient,
    test_settings: Settings,
) -> None:
    rate_limiter.reset()
    test_settings.rate_limit_enabled = True

    # auth_login allows 15 requests/min; 16th should return 429
    for _ in range(15):
        resp = unauthenticated_client.post(
            "/api/auth/login",
            json={"email": "nobody@example.com", "password": "wrong"},
        )
        assert resp.status_code == 401

    limited = unauthenticated_client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "wrong"},
    )
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limit_exceeded"
