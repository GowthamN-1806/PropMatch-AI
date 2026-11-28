"""Tests for health-check endpoint, CORS headers, and database probe."""

from fastapi.testclient import TestClient

from app.db.session import check_db_connection
from app.main import app

client = TestClient(app)


def test_health_check_returns_expected_payload() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": "PropMatch AI",
        "version": "1.0.0",
    }


def test_cors_allows_local_frontend() -> None:
    response = client.get(
        "/api/health",
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_database_probe_succeeds() -> None:
    assert check_db_connection() is True
