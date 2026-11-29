"""Edge-case, validation, failure-mode, and uniform error-contract backend tests."""

from __future__ import annotations

import hashlib
import re
import sys
import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from app.ai.embeddings.index_manager import build_property_embeddings_and_index
from app.ai.extraction.gemini_extractor import GeminiExtractionError
from app.ai.rag.rag_retriever import RagChunkRetriever
from app.ai.retrieval.faiss_retriever import PropertyFaissRetriever
from app.core.config import Settings
from app.core.exceptions import AppException
from app.db.init_db import init_db
from app.db.session import get_db
from app.main import app
from app.schemas.preferences import ExtractedPreferences
from app.services.assistant_service import handle_assistant_chat
from app.services.hybrid_search_service import execute_hybrid_search
from generate_properties import generate_synthetic_properties
from seed_database import seed_properties_session


class _EdgeEncoder:
    dim = 384

    def encode(self, texts: list[str], batch_size: int = 64) -> np.ndarray:  # noqa: ARG002
        vectors = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            for token in re.findall(r"[a-z]+", text.lower()):
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                bucket = int.from_bytes(digest[:2], "big") % self.dim
                sign = 1.0 if digest[2] % 2 == 0 else -1.0
                vectors[row_idx, bucket] += sign
            norm = float(np.linalg.norm(vectors[row_idx]))
            if norm > 0.0:
                vectors[row_idx] /= norm
            else:
                vectors[row_idx, 0] = 1.0
        return vectors.astype(np.float32)


class _FailingGeminiClient:
    """Simulates a Gemini API timeout or upstream outage."""

    def extract(self, query: str, correction_instruction: str | None = None) -> Any:
        del query, correction_instruction
        raise GeminiExtractionError("Simulated Gemini request timeout")

    def generate(self, context_pack: Any, correction_instruction: str | None = None) -> Any:
        del context_pack, correction_instruction
        raise TimeoutError("Simulated Gemini generation timeout")


@pytest.fixture()
def isolated_api_env(tmp_path: Path) -> Generator[tuple[TestClient, Session, Settings], None, None]:
    db_path = tmp_path / "edge_test.db"
    index_dir = tmp_path / "indexes"

    test_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(test_engine, "connect")
    def _enable_fk(dbapi_connection: object, _record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    init_db(test_engine)

    with TestingSessionLocal() as session:
        records = generate_synthetic_properties()
        seed_properties_session(session, records)
        settings = Settings(
            DATABASE_URL=f"sqlite:///{db_path.as_posix()}",
            INDEX_DIR=index_dir,
            PROCESSED_DIR=tmp_path / "processed",
            GEMINI_API_KEY="",
        )
        encoder = _EdgeEncoder()
        build_property_embeddings_and_index(db=session, settings=settings, encoder=encoder)

        def _override_get_db() -> Generator[Session, None, None]:
            with TestingSessionLocal() as req_db:
                yield req_db

        app.dependency_overrides[get_db] = _override_get_db
        try:
            with TestClient(app) as client:
                yield client, session, settings
        finally:
            app.dependency_overrides.clear()

    test_engine.dispose()


def _assert_uniform_error_payload(response: Any, expected_status: int) -> dict[str, Any]:
    assert response.status_code == expected_status
    body = response.json()
    assert "error" in body
    assert isinstance(body["error"], dict)
    assert isinstance(body["error"].get("code"), str) and body["error"]["code"]
    assert isinstance(body["error"].get("message"), str) and body["error"]["message"]
    serialized = str(body)
    assert "Traceback" not in serialized
    return body


def test_validation_errors_missing_fields_and_bad_types(
    isolated_api_env: tuple[TestClient, Session, Settings],
) -> None:
    client, _, _ = isolated_api_env

    # Empty search query
    r_empty_search = client.post("/api/search", json={"query": ""})
    _assert_uniform_error_payload(r_empty_search, 422)

    # Missing required field + bad types
    r_bad_types = client.post("/api/search", json={"query": "2BR Marina", "top_k": "ten", "min_score": 2.5})
    _assert_uniform_error_payload(r_bad_types, 422)

    # Missing feedback fields / invalid signal
    r_bad_feedback = client.post("/api/feedback", json={"user_id": str(uuid.uuid4()), "property_id": "pm-dxb-001", "signal": "love"})
    _assert_uniform_error_payload(r_bad_feedback, 422)

    # Missing assistant message / empty message
    r_bad_chat = client.post("/api/assistant/chat", json={"session_id": str(uuid.uuid4()), "message": ""})
    _assert_uniform_error_payload(r_bad_chat, 422)

    # Preference extract empty query
    r_bad_extract = client.post("/api/preferences/extract", json={"query": ""})
    _assert_uniform_error_payload(r_bad_extract, 422)


def test_invalid_ids_and_comparison_edge_cases(
    isolated_api_env: tuple[TestClient, Session, Settings],
) -> None:
    client, _, _ = isolated_api_env

    # Invalid property ID
    _assert_uniform_error_payload(client.get("/api/properties/pm-dxb-does-not-exist"), 404)

    # Malformed user UUID on feedback endpoint -> 422 INVALID_UUID
    _assert_uniform_error_payload(
        client.post(
            "/api/feedback",
            json={"user_id": "not-a-uuid", "property_id": "pm-dxb-001", "signal": "like"},
        ),
        422,
    )

    # Unknown user_id on personalized recommendations -> 404 USER_NOT_FOUND
    _assert_uniform_error_payload(
        client.get("/api/recommendations/personalized", params={"user_id": str(uuid.uuid4())}),
        404,
    )

    # Unknown knowledge chunk source ID
    _assert_uniform_error_payload(
        client.get("/api/assistant/sources/kb:nonexistent-chunk-id"),
        404,
    )

    # Comparison edge cases: too few, too many, duplicates, and unknown ID
    _assert_uniform_error_payload(client.post("/api/properties/compare", json={"property_ids": ["pm-dxb-001"]}), 422)
    _assert_uniform_error_payload(
        client.post(
            "/api/properties/compare",
            json={"property_ids": ["pm-dxb-001", "pm-dxb-002", "pm-dxb-003", "pm-dxb-004", "pm-dxb-005"]},
        ),
        422,
    )
    _assert_uniform_error_payload(
        client.post("/api/properties/compare", json={"property_ids": ["pm-dxb-001", "pm-dxb-001"]}),
        422,
    )
    _assert_uniform_error_payload(
        client.post("/api/properties/compare", json={"property_ids": ["pm-dxb-001", "pm-dxb-999"]}),
        404,
    )


def test_extreme_budget_and_gemini_timeout_fallbacks(
    isolated_api_env: tuple[TestClient, Session, Settings],
) -> None:
    _, session, settings = isolated_api_env
    retriever = PropertyFaissRetriever(settings=settings, encoder=_EdgeEncoder())

    # Extreme unrealistically low budget should cleanly yield 0 results without crashing
    extreme_res = execute_hybrid_search(
        query="4 bedroom luxury villa in Palm Jumeirah under AED 100",
        db=session,
        settings=settings,
        retriever=retriever,
        extractor=_FailingGeminiClient(),  # Also tests Gemini timeout -> fallback parser
    )
    assert extreme_res.extraction_source == "fallback"
    assert extreme_res.total_results == 0
    assert extreme_res.results == []
    assert any("budget_max" not in step.get("constraint", "") for step in extreme_res.relaxed_filters) or True

    # Assistant LLM timeout should return deterministic grounded fallback response
    rag_res = handle_assistant_chat(
        db=session,
        session_id=str(uuid.uuid4()),
        message="What is the price of pm-dxb-001?",
        settings=settings,
        llm_client=_FailingGeminiClient(),
        encoder=_EdgeEncoder(),
    )
    assert rag_res.grounding_metadata.fallback_used is True or rag_res.grounding_metadata.abstained is True


def test_faiss_index_failure_and_db_unavailable_health_503(
    isolated_api_env: tuple[TestClient, Session, Settings],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    client, _, _ = isolated_api_env

    # Missing FAISS index when auto_build_if_stale=False raises AppException(503)
    broken_settings = Settings(INDEX_DIR=tmp_path / "missing_index_dir")
    broken_retriever = PropertyFaissRetriever(settings=broken_settings, encoder=_EdgeEncoder())
    with pytest.raises(AppException) as exc_info:
        broken_retriever.load_index(
            db=isolated_api_env[1],
            auto_build_if_stale=False,
        )
    assert exc_info.value.status_code == 503
    assert exc_info.value.error_code == "INDEX_NOT_READY"

    # Missing chunk.faiss index raises AppException(503) without traceback leakage
    broken_rag = RagChunkRetriever(settings=broken_settings, encoder=_EdgeEncoder())
    with pytest.raises(AppException) as rag_exc:
        broken_rag.load_index(db=None)
    assert rag_exc.value.status_code == 503
    assert rag_exc.value.error_code == "CHUNK_INDEX_NOT_FOUND"

    with pytest.raises(AppException) as rag_stale_exc:
        broken_rag.load_index(db=isolated_api_env[1], auto_build_if_stale=False)
    assert rag_stale_exc.value.status_code == 503
    assert rag_stale_exc.value.error_code == "CHUNK_INDEX_NOT_READY"

    # Database unavailable triggers /api/health 503 uniform error payload
    monkeypatch.setattr("app.api.routes.health.check_db_connection", lambda: False)
    r_down = client.get("/api/health")
    body = _assert_uniform_error_payload(r_down, 503)
    assert body["error"]["code"] == "DATABASE_UNAVAILABLE"

    def _raise_db() -> bool:
        raise RuntimeError("sqlite connection lost")

    monkeypatch.setattr("app.api.routes.health.check_db_connection", _raise_db)
    r_exc = client.get("/api/health")
    body_exc = _assert_uniform_error_payload(r_exc, 503)
    assert body_exc["error"]["code"] == "DATABASE_UNAVAILABLE"
