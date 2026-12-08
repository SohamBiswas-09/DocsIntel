"""API tests for health probes, request ID propagation, and centralized error handling."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import NotFoundError


def test_health_endpoint_returns_metadata_and_request_id(client: TestClient) -> None:
    response = client.get("/api/health", headers={"X-Request-ID": "req-test-123"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-test-123"
    body = response.json()
    assert body["status"] == "ok"
    assert body["app_name"] == "DocIntel"
    assert body["environment"] == "testing"


def test_readiness_endpoint_healthy(client: TestClient) -> None:
    response = client.get("/api/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}


def test_readiness_endpoint_returns_503_when_db_unreachable(
    app: FastAPI, client: TestClient, monkeypatch
) -> None:
    monkeypatch.setattr("app.api.routes.health.check_db_connection", lambda _db: False)
    response = client.get("/api/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unreachable"}


def test_custom_app_error_returns_structured_envelope(app: FastAPI, client: TestClient) -> None:
    @app.get("/api/_test/not-found")
    def _raise_not_found() -> None:
        raise NotFoundError("Document was not found", details={"document_id": "abc"})

    response = client.get("/api/_test/not-found")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"] == "Document was not found"
    assert body["error"]["details"] == {"document_id": "abc"}
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]


def test_unhandled_exception_hides_stack_trace(app: FastAPI) -> None:
    @app.get("/api/_test/boom")
    def _raise_boom() -> None:
        raise RuntimeError("sensitive internal db credentials")

    with TestClient(app, raise_server_exceptions=False) as safe_client:
        response = safe_client.get("/api/_test/boom")
        assert response.status_code == 500
        body = response.json()
        assert body["error"]["code"] == "internal_server_error"
        assert "sensitive" not in response.text
