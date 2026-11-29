"""Stage 1 tests: Buy & Rent SQLite migration safety, rollback, validation, seeding, and compatibility."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
import uuid
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from app.ai.embeddings.document_builder import build_property_semantic_document
from app.ai.embeddings.index_manager import (
    build_property_embeddings_and_index,
    check_index_status,
)
from app.ai.retrieval.faiss_retriever import PropertyFaissRetriever
from app.core.config import Settings
from app.core.exceptions import AppException
from app.db.init_db import init_db
from app.db.session import get_db
from app.main import app
from app.models import Chunk, DatasetMetadata, Feedback, Property, User
from app.schemas.property import PropertyResponse
from generate_properties import generate_synthetic_properties
from generate_rentals import (
    EXPECTED_RENTAL_COUNT,
    generate_synthetic_rentals,
)
from migrate_buy_rent_schema import (
    migrate_sqlite_buy_rent,
    rollback_sqlite_migration,
)
from seed_database import seed_properties_session, seed_rentals_session


class _Stage1DummyEncoder:
    dim = 384

    def encode(self, texts: list[str], batch_size: int = 64) -> np.ndarray:  # noqa: ARG002
        vectors = np.zeros((len(texts), self.dim), dtype=np.float32)
        for idx, text in enumerate(texts):
            for tok in re.findall(r"[a-z]+", text.lower()):
                digest = hashlib.sha256(tok.encode("utf-8")).digest()
                vectors[idx, int.from_bytes(digest[:2], "big") % self.dim] += 1.0
            norm = float(np.linalg.norm(vectors[idx]))
            if norm > 0:
                vectors[idx] /= norm
            else:
                vectors[idx, 0] = 1.0
        return vectors.astype(np.float32)


def _create_legacy_sqlite_db(db_path: Path) -> None:
    """Create an isolated pre-migration Phase-7 SQLite database with 150 Buy rows + FKs."""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(
            """
            CREATE TABLE properties (
                id VARCHAR(64) NOT NULL PRIMARY KEY,
                title VARCHAR(200) NOT NULL,
                community VARCHAR(100) NOT NULL,
                location VARCHAR(255) NOT NULL,
                property_type VARCHAR(50) NOT NULL,
                bedrooms INTEGER NOT NULL,
                bathrooms INTEGER NOT NULL,
                price_aed INTEGER NOT NULL,
                size_sqft INTEGER NOT NULL,
                metro_distance_m INTEGER NOT NULL,
                nearby_facilities JSON NOT NULL,
                lifestyle_description TEXT NOT NULL,
                noise_level VARCHAR(30) NOT NULL,
                rental_yield FLOAT NOT NULL,
                estimated_annual_rent INTEGER NOT NULL,
                service_charge FLOAT NOT NULL,
                investment_category VARCHAR(60) NOT NULL,
                property_image VARCHAR(255),
                is_demo_data BOOLEAN NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX ix_properties_community ON properties (community);
            CREATE INDEX ix_properties_property_type ON properties (property_type);
            CREATE INDEX ix_properties_bedrooms ON properties (bedrooms);
            CREATE INDEX ix_properties_price_aed ON properties (price_aed);
            CREATE INDEX ix_properties_investment_category ON properties (investment_category);
            CREATE INDEX ix_properties_community_type_price ON properties (community, property_type, price_aed);
            CREATE INDEX ix_properties_bedrooms_price ON properties (bedrooms, price_aed);

            CREATE TABLE users (
                id VARCHAR(36) NOT NULL PRIMARY KEY,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_active_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE feedback (
                id VARCHAR(36) NOT NULL PRIMARY KEY,
                user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                property_id VARCHAR(64) NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
                feedback_type VARCHAR(20) NOT NULL,
                signal_category VARCHAR(20) NOT NULL,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE chunks (
                chunk_id VARCHAR(120) NOT NULL PRIMARY KEY,
                source_type VARCHAR(30) NOT NULL,
                source_id VARCHAR(120) NOT NULL,
                title VARCHAR(255) NOT NULL,
                content TEXT NOT NULL,
                property_id VARCHAR(64) REFERENCES properties(id) ON DELETE CASCADE,
                community VARCHAR(100),
                token_estimate INTEGER NOT NULL,
                content_hash VARCHAR(64) NOT NULL,
                dataset_version VARCHAR(50) NOT NULL,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE dataset_metadata (
                dataset_name VARCHAR(100) NOT NULL PRIMARY KEY,
                version VARCHAR(50) NOT NULL,
                sha256_hash VARCHAR(64) NOT NULL,
                record_count INTEGER NOT NULL,
                seed INTEGER NOT NULL,
                seeded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        buy_payload = generate_synthetic_properties()["properties"]
        for item in buy_payload:
            conn.execute(
                """
                INSERT INTO properties (
                    id, title, community, location, property_type, bedrooms, bathrooms,
                    price_aed, size_sqft, metro_distance_m, nearby_facilities,
                    lifestyle_description, noise_level, rental_yield, estimated_annual_rent,
                    service_charge, investment_category, property_image, is_demo_data
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["id"],
                    item["title"],
                    item["community"],
                    item["location"],
                    item["property_type"],
                    item["bedrooms"],
                    item["bathrooms"],
                    item["price_aed"],
                    item["size_sqft"],
                    item["metro_distance_m"],
                    json.dumps(item["nearby_facilities"]),
                    item["lifestyle_description"],
                    item["noise_level"],
                    item["rental_yield"],
                    item["estimated_annual_rent"],
                    item["service_charge"],
                    item["investment_category"],
                    item["property_image"],
                    1,
                ),
            )

        uid = str(uuid.uuid4())
        conn.execute("INSERT INTO users (id) VALUES (?)", (uid,))
        conn.execute(
            "INSERT INTO feedback (id, user_id, property_id, feedback_type, signal_category) "
            "VALUES (?, ?, ?, 'like', 'reaction')",
            (str(uuid.uuid4()), uid, "pm-dxb-001"),
        )
        conn.execute(
            "INSERT INTO chunks (chunk_id, source_type, source_id, title, content, property_id, community, token_estimate, content_hash, dataset_version) "
            "VALUES (?, 'property_facts', 'pm-dxb-001', 'Facts', 'Price info', 'pm-dxb-001', 'Dubai Marina', 20, 'abc', '1.0.0')",
            ("prop:pm-dxb-001#facts",),
        )
        conn.commit()
    finally:
        conn.close()


def test_isolated_sqlite_migration_fk_preservation_and_rollback(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy_propmatch.db"
    backup_path = tmp_path / "legacy_propmatch.db.bak"
    _create_legacy_sqlite_db(db_path)

    # 1. Migrate legacy DB safely
    report = migrate_sqlite_buy_rent(db_path=db_path, backup_path=backup_path)
    assert report["status"] == "migrated"
    assert report["buy_count"] == 150
    assert report["feedback_count"] == 1
    assert report["chunks_count"] == 1
    assert report["integrity_check"] == "ok"
    assert report["foreign_key_violations"] == 0
    assert backup_path.exists()

    # 2. Idempotent re-run reports already_migrated
    second = migrate_sqlite_buy_rent(db_path=db_path, backup_path=backup_path)
    assert second["status"] == "already_migrated"
    assert second["buy_count"] == 150

    # 3. Verify Buy records have populated buy fields, NULL rent fields, and intact FKs
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        fk_violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        assert fk_violations == []
        indexes = {row[1] for row in conn.execute("PRAGMA index_list(properties)").fetchall()}
        for expected_idx in (
            "ix_properties_listing_purpose",
            "ix_properties_community_type_price",
            "ix_properties_bedrooms_price",
            "ix_properties_purpose_community_type",
            "ix_properties_purpose_rent_monthly",
            "ix_properties_purpose_rent_annual",
        ):
            assert expected_idx in indexes
    finally:
        conn.close()

    # 4. Seed 150 rentals via SQLAlchemy into migrated DB, verify total=300, then test rollback
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
    SessionCls = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    with SessionCls() as db:
        rentals = generate_synthetic_rentals()
        ins, skip, rent_total = seed_rentals_session(db, rentals)
        assert ins == 150
        assert skip == 0
        assert rent_total == 150
        assert db.scalar(select(func.count(Property.id))) == 300
    eng.dispose()

    # 5. Rollback restores exact 150-property pre-migration snapshot & FKs cleanly
    rb = rollback_sqlite_migration(db_path=db_path, backup_path=backup_path)
    assert rb["status"] == "rolled_back"
    assert rb["property_count"] == 150
    assert rb["foreign_key_violations"] == 0

    conn_after = sqlite3.connect(db_path)
    try:
        cols = [row[1] for row in conn_after.execute("PRAGMA table_info(properties)").fetchall()]
        assert "listing_purpose" not in cols
        assert conn_after.execute("SELECT COUNT(*) FROM feedback").fetchone()[0] == 1
        assert conn_after.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 1
    finally:
        conn_after.close()


def test_buy_rent_price_isolation_and_lease_validation(tmp_path: Path) -> None:
    db_path = tmp_path / "validation.db"
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
    init_db(eng)
    SessionCls = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    # Buy row cannot set monthly_rent
    with SessionCls() as db:
        bad_buy = Property(
            id="pm-bad-buy",
            listing_purpose="buy",
            title="Invalid Buy With Rent",
            community="Dubai Marina",
            location="Marina Gate",
            property_type="Apartment",
            bedrooms=1,
            bathrooms=1,
            price_aed=1_500_000,
            size_sqft=800,
            metro_distance_m=300,
            nearby_facilities=["Metro"],
            lifestyle_description="Test",
            noise_level="Moderate",
            rental_yield=6.0,
            estimated_annual_rent=90_000,
            service_charge=12_000.0,
            investment_category="Balanced Growth",
            monthly_rent=8000,
        )
        db.add(bad_buy)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Rent row cannot set price_aed
        bad_rent_price = Property(
            id="pm-bad-rent-price",
            listing_purpose="rent",
            title="Invalid Rent With Purchase Price",
            community="Dubai Marina",
            location="Marina Gate",
            property_type="Apartment",
            bedrooms=1,
            bathrooms=1,
            price_aed=1_500_000,
            size_sqft=800,
            metro_distance_m=300,
            nearby_facilities=["Metro"],
            lifestyle_description="Test",
            noise_level="Moderate",
            monthly_rent=9000,
            annual_rent=98000,
            lease_duration_type="long_term",
            minimum_lease_months=12,
            maximum_lease_months=24,
            furnishing_status="furnished",
            payment_frequency="quarterly",
        )
        db.add(bad_rent_price)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Rent row with max < min lease months rejected
        bad_lease = Property(
            id="pm-bad-lease",
            listing_purpose="rent",
            title="Invalid Lease Bounds",
            community="Dubai Marina",
            location="Marina Gate",
            property_type="Studio",
            bedrooms=0,
            bathrooms=1,
            price_aed=None,
            size_sqft=450,
            metro_distance_m=300,
            nearby_facilities=["Metro"],
            lifestyle_description="Test",
            noise_level="Moderate",
            monthly_rent=7000,
            annual_rent=75000,
            lease_duration_type="short_term",
            minimum_lease_months=6,
            maximum_lease_months=3,
            furnishing_status="furnished",
            payment_frequency="monthly",
        )
        db.add(bad_lease)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Valid Rent with long_term lease + quarterly payments succeeds independently
        valid_rent = Property(
            id="pm-valid-rent",
            listing_purpose="rent",
            title="Valid 1BR Rental (Demo)",
            community="Dubai Marina",
            location="Marina Promenade, Dubai Marina, Dubai",
            property_type="Apartment",
            bedrooms=1,
            bathrooms=2,
            price_aed=None,
            size_sqft=850,
            metro_distance_m=280,
            nearby_facilities=["DMCC Metro"],
            lifestyle_description="Synthetic demo rental listing.",
            noise_level="Moderate",
            monthly_rent=9500,
            annual_rent=105000,
            lease_duration_type="long_term",
            minimum_lease_months=12,
            maximum_lease_months=24,
            furnishing_status="semi_furnished",
            payment_frequency="quarterly",
        )
        db.add(valid_rent)
        db.commit()
        validated = PropertyResponse.model_validate(valid_rent)
        assert validated.listing_purpose == "rent"
        assert validated.price_aed is None
        assert validated.monthly_rent == 9500
        assert validated.annual_rent == 105000
        # Qualitative embedding text builds safely without investment_category
        sem_doc = build_property_semantic_document(valid_rent)
        assert "semi furnished long term residential rental" in sem_doc

    # Pydantic model_validator rejects Buy carrying rent fields
    with pytest.raises(ValidationError):
        PropertyResponse(
            id="pm-x",
            listing_purpose="buy",
            title="X",
            community="Dubai Marina",
            location="Dubai Marina",
            property_type="Studio",
            bedrooms=0,
            bathrooms=1,
            price_aed=900000,
            size_sqft=450,
            metro_distance_m=200,
            nearby_facilities=[],
            lifestyle_description="X",
            noise_level="Quiet",
            rental_yield=6.5,
            estimated_annual_rent=58500,
            service_charge=7000,
            investment_category="High Yield",
            monthly_rent=5000,
            property_image=None,
            is_demo_data=True,
            created_at="2026-01-01T00:00:00Z",  # type: ignore[arg-type]
            updated_at="2026-01-01T00:00:00Z",  # type: ignore[arg-type]
        )

    eng.dispose()


def test_rental_dataset_idempotency_api_compat_and_stale_faiss_guard(tmp_path: Path) -> None:
    db_path = tmp_path / "dual_inventory.db"
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
    init_db(eng)
    SessionCls = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    buy_payload = generate_synthetic_properties()
    rent_payload = generate_synthetic_rentals()
    assert len(rent_payload["properties"]) == EXPECTED_RENTAL_COUNT
    assert len({r["community"] for r in rent_payload["properties"]}) == 10
    assert all(r["listing_purpose"] == "rent" and r["price_aed"] is None and r["is_demo_data"] for r in rent_payload["properties"])

    settings = Settings(
        DATABASE_URL=f"sqlite:///{db_path.as_posix()}",
        INDEX_DIR=tmp_path / "indexes",
        PROCESSED_DIR=tmp_path / "processed",
        GEMINI_API_KEY="",
    )

    with SessionCls() as db:
        # Build 150-property FAISS index BEFORE adding rentals
        seed_properties_session(db, buy_payload)
        build_property_embeddings_and_index(
            db=db, settings=settings, encoder=_Stage1DummyEncoder()
        )

        # Now seed 150 rentals & verify idempotent re-run
        ins1, skip1, tot1 = seed_rentals_session(db, rent_payload)
        ins2, skip2, tot2 = seed_rentals_session(db, rent_payload)
        assert (ins1, skip1, tot1) == (150, 0, 150)
        assert (ins2, skip2, tot2) == (0, 150, 150)
        assert db.scalar(select(func.count(Property.id))) == 300
        assert db.get(DatasetMetadata, "dubai_properties_demo").record_count == 150  # type: ignore[union-attr]
        assert db.get(DatasetMetadata, "dubai_rentals_demo").record_count == 150  # type: ignore[union-attr]

        # Safeguard: 150-vector index MUST be flagged stale against 300-listing DB
        status_info = check_index_status(db=db, settings=settings)
        assert status_info.is_stale is True
        assert status_info.is_ready is False
        assert status_info.expected_count == 300
        assert status_info.indexed_count == 150

        retriever = PropertyFaissRetriever(settings=settings, encoder=_Stage1DummyEncoder())
        with pytest.raises(AppException) as stale_exc:
            retriever.load_index(db=db, auto_build_if_stale=False)
        assert stale_exc.value.status_code == 503
        assert stale_exc.value.error_code == "INDEX_NOT_READY"

        # Backward-compatible API endpoints default to Buy (150) while allowing ?listing_purpose=rent
        def _override_db():
            with SessionCls() as req_db:
                yield req_db

        app.dependency_overrides[get_db] = _override_db
        try:
            with TestClient(app) as client:
                r_default = client.get("/api/properties", params={"page_size": 10})
                assert r_default.status_code == 200
                assert r_default.json()["total"] == 150
                assert all(item["listing_purpose"] == "buy" for item in r_default.json()["items"])

                r_rent = client.get(
                    "/api/properties", params={"listing_purpose": "rent", "page_size": 10}
                )
                assert r_rent.status_code == 200
                assert r_rent.json()["total"] == 150
                assert all(
                    item["listing_purpose"] == "rent" and item["price_aed"] is None
                    for item in r_rent.json()["items"]
                )

                r_comms = client.get("/api/communities")
                assert r_comms.status_code == 200
                assert r_comms.json()["total_properties"] == 150

                r_mixed_cmp = client.post(
                    "/api/properties/compare",
                    json={"property_ids": ["pm-dxb-001", "pm-rent-001"]},
                )
                assert r_mixed_cmp.status_code == 422
                assert r_mixed_cmp.json()["error"]["code"] == "MIXED_LISTING_PURPOSE"
        finally:
            app.dependency_overrides.clear()

    eng.dispose()
