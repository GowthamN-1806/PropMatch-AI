"""Deployment verification tests for Vercel serverless entrypoint, PostgreSQL URL normalization, routing, and core APIs."""

from __future__ import annotations

import os
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.pool import NullPool

from api.index import app as vercel_app
from app.ai.embeddings.embedding_service import EmbeddingUnavailableError
from app.ai.rag.rag_retriever import RagChunkRetriever
from app.ai.ranking.personalization_service import _user_vector_cache_path
from app.ai.retrieval.faiss_retriever import PropertyFaissRetriever
from app.core.config import Settings
from app.db.session import _build_engine, check_db_connection, resolve_database_url
from app.main import app
from app.services.hybrid_search_service import execute_hybrid_search


def test_vercel_entrypoint_exports_fastapi_app():
    assert vercel_app is app


def test_database_url_resolution_for_postgres_and_sqlite():
    assert (
        resolve_database_url("postgres://user:pass@ep-demo.neon.tech/propmatch?sslmode=require")
        == "postgresql+psycopg://user:pass@ep-demo.neon.tech/propmatch?sslmode=require"
    )
    assert (
        resolve_database_url("postgresql://user:pass@ep-demo.neon.tech/propmatch")
        == "postgresql+psycopg://user:pass@ep-demo.neon.tech/propmatch"
    )
    sqlite_resolved = resolve_database_url("sqlite:///./propmatch.db")
    assert sqlite_resolved.startswith("sqlite:///")
    assert sqlite_resolved.endswith("/backend/propmatch.db")


def test_core_health_docs_openapi_and_cors_headers():
    with TestClient(vercel_app) as client:
        assert check_db_connection() is True

        r_health = client.get("/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "healthy"

        r_api_health = client.get("/api/health")
        assert r_api_health.status_code == 200
        assert r_api_health.json()["status"] == "healthy"

        r_docs = client.get("/docs")
        assert r_docs.status_code == 200

        r_openapi = client.get("/openapi.json")
        assert r_openapi.status_code == 200
        assert "/api/search" in r_openapi.json()["paths"]

        # Verify default Settings includes Vercel frontend origin
        default_cfg = Settings(_env_file=None)
        assert "https://propmatch-ai-frontend.vercel.app" in default_cfg.CORS_ORIGINS


def test_buy_rent_search_comparison_saved_assistant_and_auth_smoke():
    with TestClient(vercel_app) as client:
        # Buy search
        buy_res = client.post(
            "/api/search",
            json={"query": "2 bedroom apartment in Dubai Marina under 3M", "listing_purpose": "buy", "top_k": 3},
        )
        assert buy_res.status_code == 200
        buy_data = buy_res.json()
        assert len(buy_data["results"]) >= 1
        assert all(item["property"]["listing_purpose"] == "buy" for item in buy_data["results"])

        # Rent search
        rent_res = client.post(
            "/api/search",
            json={"query": "furnished apartment in Downtown Dubai", "listing_purpose": "rent", "top_k": 3},
        )
        assert rent_res.status_code == 200
        rent_data = rent_res.json()
        assert len(rent_data["results"]) >= 1
        assert all(item["property"]["listing_purpose"] == "rent" for item in rent_data["results"])

        # Comparison
        if len(buy_data["results"]) >= 2:
            ids = [buy_data["results"][0]["property"]["id"], buy_data["results"][1]["property"]["id"]]
            cmp_res = client.post("/api/properties/compare", json={"property_ids": ids})
            assert cmp_res.status_code == 200

        # Saved properties (feedback)
        anon_res = client.post("/api/users/anonymous")
        assert anon_res.status_code == 201
        anon_user = anon_res.json()["user_id"]
        save_res = client.post(
            "/api/feedback",
            json={
                "user_id": anon_user,
                "property_id": buy_data["results"][0]["property"]["id"],
                "signal": "save",
            },
        )
        assert save_res.status_code in (200, 201)

        # AI Assistant
        asst_res = client.post(
            "/api/assistant/chat",
            json={
                "session_id": str(uuid.uuid4()),
                "message": "What is the price of pm-dxb-001?",
                "active_property_ids": ["pm-dxb-001"],
                "listing_purpose": "buy",
            },
        )
        assert asst_res.status_code == 200
        assert len(asst_res.json()["citations"]) >= 1

        # Auth magic-link validation
        auth_res = client.post(
            "/api/auth/magic-link",
            json={"email": "vercel-smoke@example.com"},
        )
        assert auth_res.status_code == 200


def test_controlled_fallback_when_embeddings_and_gemini_unavailable(monkeypatch):
    from app.db.session import SessionLocal

    class UnavailableEncoder:
        def encode(self, texts, batch_size=64):
            raise EmbeddingUnavailableError("Simulated missing HF_TOKEN on serverless.")

    no_gemini_settings = Settings(_env_file=None, GEMINI_API_KEY=None, HF_TOKEN=None)
    enc = UnavailableEncoder()
    prop_retriever = PropertyFaissRetriever(settings=no_gemini_settings, encoder=enc)
    rag_retriever = RagChunkRetriever(settings=no_gemini_settings, encoder=enc)

    with SessionLocal() as db:
        # 1. Buy search still works via SQL + deterministic attribute scoring with explicit warning
        search_res = execute_hybrid_search(
            query="2 bedroom apartment in Dubai Marina under 3M",
            db=db,
            listing_purpose="buy",
            top_k=3,
            settings=no_gemini_settings,
            retriever=prop_retriever,
        )
        assert len(search_res.results) >= 1
        assert any("semantic query embeddings unavailable" in w.lower() for w in search_res.warnings)

        # 2. Property-scoped RAG still retrieves forced property_facts without embeddings
        scoped_rag = rag_retriever.retrieve(
            question="What is the price of pm-dxb-001?",
            db=db,
            property_ids=["pm-dxb-001"],
            listing_purpose="buy",
        )
        assert not scoped_rag.requires_abstention
        assert len(scoped_rag.chunks) >= 1

        # 3. Open-ended RAG abstains cleanly instead of using misleading random embeddings
        open_rag = rag_retriever.retrieve(
            question="Tell me about Dubai Marina lifestyle",
            db=db,
            listing_purpose="buy",
        )
        assert open_rag.requires_abstention is True
        assert "unavailable" in (open_rag.abstention_reason or "").lower()


def test_serverless_env_uses_tmp_cache_and_nullpool(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    cfg = Settings(_env_file=None)
    cache_path = _user_vector_cache_path(cfg, "user-123")
    assert "propmatch_user_vectors" in str(cache_path)

    pg_engine = _build_engine("postgresql://user:pass@ep-demo.neon.tech/propmatch?sslmode=require")
    assert isinstance(pg_engine.pool, NullPool)
    pg_engine.dispose()

