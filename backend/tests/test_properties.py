"""Tests for Phase 2 database models, seeding idempotency, and property API endpoints."""

from __future__ import annotations

import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from app.db.init_db import init_db
from app.db.session import get_db
from app.main import app
from app.models import DatasetMetadata, Feedback, Property, Search, User
from generate_properties import (
    COMMUNITY_PROFILES,
    EXPECTED_PROPERTY_COUNT,
    generate_synthetic_properties,
)
from seed_database import seed_properties_session


@pytest.fixture()
def seeded_db(tmp_path: Path) -> Generator[Session, None, None]:
    """Create an isolated SQLite database, initialize schema, and seed 150 properties."""
    db_path = tmp_path / "test_propmatch.db"
    test_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(test_engine, "connect")
    def _enable_fk(dbapi_connection: object, _record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )

    init_db(test_engine)
    payload = generate_synthetic_properties()

    with TestingSessionLocal() as session:
        seed_properties_session(session, payload)
        yield session

    test_engine.dispose()


@pytest.fixture()
def api_client(seeded_db: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient backed by the isolated seeded SQLite session."""

    def _override_get_db() -> Generator[Session, None, None]:
        yield seeded_db

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def test_database_initialization_creates_expected_tables(seeded_db: Session) -> None:
    inspector = inspect(seeded_db.get_bind())
    table_names = set(inspector.get_table_names())
    assert {"properties", "users", "searches", "feedback", "dataset_metadata"}.issubset(
        table_names
    )


def test_exactly_150_seeded_properties_and_metadata(seeded_db: Session) -> None:
    count = seeded_db.scalar(select(func.count(Property.id)))
    assert count == EXPECTED_PROPERTY_COUNT == 150

    demo_count = seeded_db.scalar(
        select(func.count(Property.id)).where(Property.is_demo_data.is_(True))
    )
    assert demo_count == 150

    meta = seeded_db.get(DatasetMetadata, "dubai_properties_demo")
    assert meta is not None
    assert meta.record_count == 150
    assert len(meta.sha256_hash) == 64


def test_seed_is_idempotent_and_prevents_duplicates(seeded_db: Session) -> None:
    payload = generate_synthetic_properties()
    inserted, skipped, total = seed_properties_session(seeded_db, payload)
    assert inserted == 0
    assert skipped == 150
    assert total == 150


def test_property_creation_and_retrieval(seeded_db: Session) -> None:
    custom = Property(
        id="pm-test-custom-001",
        title="Custom Test Marina Suite (Demo)",
        community="Dubai Marina",
        location="Marina Gate Precinct, Dubai Marina, Dubai",
        property_type="Apartment",
        bedrooms=2,
        bathrooms=2,
        price_aed=2_150_000,
        size_sqft=1320,
        metro_distance_m=420,
        nearby_facilities=["DMCC Metro Station", "Marina Walk Promenade"],
        lifestyle_description="Test description for property persistence verification.",
        noise_level="Moderate",
        rental_yield=6.2,
        estimated_annual_rent=133_300,
        service_charge=22_440.0,
        investment_category="Balanced Growth",
        property_image=None,
        is_demo_data=True,
    )
    seeded_db.add(custom)
    seeded_db.commit()

    fetched = seeded_db.get(Property, "pm-test-custom-001")
    assert fetched is not None
    assert fetched.title == "Custom Test Marina Suite (Demo)"
    assert fetched.nearby_facilities == ["DMCC Metro Station", "Marina Walk Promenade"]


def test_user_search_and_feedback_duplicate_prevention(seeded_db: Session) -> None:
    user = User()
    seeded_db.add(user)
    seeded_db.flush()

    search = Search(
        user_id=user.id,
        raw_query="2 bedroom apartment near metro in Dubai Marina",
        extracted_filters={"community": "Dubai Marina", "bedrooms": 2},
        result_count=5,
    )
    seeded_db.add(search)

    like_signal = Feedback(
        user_id=user.id,
        property_id="pm-dxb-001",
        feedback_type="like",
    )
    save_signal = Feedback(
        user_id=user.id,
        property_id="pm-dxb-001",
        feedback_type="save",
    )
    seeded_db.add_all([like_signal, save_signal])
    seeded_db.commit()

    # Duplicate reaction (e.g., second 'like' or simultaneous 'dislike') must fail.
    duplicate_reaction = Feedback(
        user_id=user.id,
        property_id="pm-dxb-001",
        feedback_type="dislike",
    )
    seeded_db.add(duplicate_reaction)
    with pytest.raises(IntegrityError):
        seeded_db.commit()
    seeded_db.rollback()


def test_list_properties_pagination(api_client: TestClient) -> None:
    page1 = api_client.get("/api/properties?page=1&page_size=20")
    assert page1.status_code == 200
    body1 = page1.json()
    assert body1["total"] == 150
    assert body1["page"] == 1
    assert body1["page_size"] == 20
    assert body1["total_pages"] == 8
    assert len(body1["items"]) == 20

    page8 = api_client.get("/api/properties?page=8&page_size=20")
    assert page8.status_code == 200
    body8 = page8.json()
    assert len(body8["items"]) == 10

    page1_ids = {item["id"] for item in body1["items"]}
    page8_ids = {item["id"] for item in body8["items"]}
    assert page1_ids.isdisjoint(page8_ids)


def test_property_detail_endpoint(api_client: TestClient) -> None:
    response = api_client.get("/api/properties/pm-dxb-001")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "pm-dxb-001"
    assert data["is_demo_data"] is True
    assert data["property_image"] is None
    assert isinstance(data["nearby_facilities"], list)
    assert len(data["nearby_facilities"]) >= 4


def test_invalid_property_id_returns_404(api_client: TestClient) -> None:
    response = api_client.get("/api/properties/non-existent-id-999")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "PROPERTY_NOT_FOUND"


def test_communities_endpoint_returns_all_10_communities(api_client: TestClient) -> None:
    response = api_client.get("/api/communities")
    assert response.status_code == 200
    body = response.json()
    expected_names = {profile.name for profile in COMMUNITY_PROFILES}
    returned_names = {item["community"] for item in body["communities"]}

    assert body["total_communities"] == 10
    assert body["total_properties"] == 150
    assert returned_names == expected_names
    assert all(item["property_count"] == 15 for item in body["communities"])


def test_price_filtering_and_invalid_range(api_client: TestClient) -> None:
    min_price = 1_500_000
    max_price = 3_000_000
    response = api_client.get(
        f"/api/properties?min_price={min_price}&max_price={max_price}&page_size=100"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] > 0
    assert all(
        min_price <= item["price_aed"] <= max_price for item in body["items"]
    )

    invalid_range = api_client.get("/api/properties?min_price=5000000&max_price=1000000")
    assert invalid_range.status_code == 422
    assert invalid_range.json()["error"]["code"] == "INVALID_PRICE_RANGE"


def test_bedroom_community_and_type_filtering(api_client: TestClient) -> None:
    bed_response = api_client.get("/api/properties?bedrooms=2&page_size=100")
    assert bed_response.status_code == 200
    bed_items = bed_response.json()["items"]
    assert len(bed_items) > 0
    assert all(item["bedrooms"] == 2 for item in bed_items)

    combo_response = api_client.get(
        "/api/properties?community=Dubai%20Marina&property_type=Apartment&page_size=50"
    )
    assert combo_response.status_code == 200
    combo_items = combo_response.json()["items"]
    assert len(combo_items) == 10
    assert all(
        item["community"] == "Dubai Marina" and item["property_type"] == "Apartment"
        for item in combo_items
    )
