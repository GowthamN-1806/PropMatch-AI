"""Idempotent SQLite database seeder for PropMatch AI Buy & Rent listings.

Reads ``data/raw/dubai_properties_demo.json`` (150 Buy listings) and optionally
``data/raw/dubai_rentals_demo.json`` (150 Rent listings), generating missing
datasets reproducibly, verifying SHA-256 hashes, seeding SQLite without
duplicates, and validating Buy/Rent counts.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
SCRIPTS_DIR = REPO_ROOT / "scripts"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from app.db.init_db import init_db
from app.db.session import SessionLocal, engine
from app.models.dataset_metadata import DatasetMetadata
from app.models.property import Property
from generate_properties import (
    DEFAULT_OUTPUT_PATH,
    DEFAULT_SEED,
    EXPECTED_PROPERTY_COUNT,
    compute_dataset_hash,
    write_dataset,
)
from generate_rentals import (
    DEFAULT_RENTAL_OUTPUT_PATH,
    DEFAULT_RENTAL_SEED,
    EXPECTED_RENTAL_COUNT,
    write_rental_dataset,
)


def _validate_loaded_dataset(
    dataset_path: Path,
    expected_count: int,
) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(dataset_path.read_text(encoding="utf-8"))
    properties = payload.get("properties", [])
    metadata = payload.get("metadata", {})
    computed_hash = compute_dataset_hash(properties)
    recorded_hash = metadata.get("sha256_hash")

    if recorded_hash and recorded_hash != computed_hash:
        raise ValueError(
            f"Dataset integrity check failed for {dataset_path}: "
            f"expected {recorded_hash}, got {computed_hash}."
        )
    if len(properties) != expected_count:
        raise ValueError(
            f"Dataset must contain exactly {expected_count} properties, "
            f"found {len(properties)}."
        )
    return payload


def load_or_generate_dataset(
    dataset_path: Path = DEFAULT_OUTPUT_PATH,
    seed: int = DEFAULT_SEED,
    regenerate: bool = False,
) -> dict[str, Any]:
    """Load the raw synthetic Buy dataset or generate it reproducibly."""
    if regenerate or not dataset_path.exists():
        return write_dataset(output_path=dataset_path, seed=seed)
    return _validate_loaded_dataset(dataset_path, EXPECTED_PROPERTY_COUNT)


def load_or_generate_rental_dataset(
    dataset_path: Path = DEFAULT_RENTAL_OUTPUT_PATH,
    seed: int = DEFAULT_RENTAL_SEED,
    regenerate: bool = False,
) -> dict[str, Any]:
    """Load the raw synthetic Rent dataset or generate it reproducibly."""
    if regenerate or not dataset_path.exists():
        return write_rental_dataset(output_path=dataset_path, seed=seed)
    return _validate_loaded_dataset(dataset_path, EXPECTED_RENTAL_COUNT)


def _seed_listings_session(
    db: Session,
    payload: dict[str, Any],
    purpose: str,
    expected_purpose_count: int,
) -> tuple[int, int, int]:
    """Idempotently seed Buy or Rent listings into SQLite without duplicates."""
    properties_data: list[dict[str, Any]] = payload["properties"]
    metadata: dict[str, Any] = payload["metadata"]

    existing_ids = set(db.scalars(select(Property.id)).all())

    inserted_count = 0
    skipped_count = 0

    for item in properties_data:
        if item["id"] in existing_ids:
            skipped_count += 1
            continue
        record = dict(item)
        record.setdefault("listing_purpose", purpose)
        db.add(Property(**record))
        existing_ids.add(record["id"])
        inserted_count += 1

    dataset_name = str(metadata["dataset_name"])
    existing_meta = db.get(DatasetMetadata, dataset_name)
    if existing_meta is None:
        db.add(
            DatasetMetadata(
                dataset_name=dataset_name,
                version=str(metadata["version"]),
                sha256_hash=str(metadata["sha256_hash"]),
                record_count=int(metadata["record_count"]),
                seed=int(metadata["seed"]),
            )
        )
    else:
        existing_meta.version = str(metadata["version"])
        existing_meta.sha256_hash = str(metadata["sha256_hash"])
        existing_meta.record_count = int(metadata["record_count"])
        existing_meta.seed = int(metadata["seed"])

    db.commit()

    purpose_count = int(
        db.scalar(
            select(func.count(Property.id)).where(Property.listing_purpose == purpose)
        )
        or 0
    )
    if purpose_count != expected_purpose_count:
        raise RuntimeError(
            f"Expected {expected_purpose_count} '{purpose}' properties in database after seeding, "
            f"found {purpose_count}."
        )

    return inserted_count, skipped_count, purpose_count


def seed_properties_session(
    db: Session,
    payload: dict[str, Any],
) -> tuple[int, int, int]:
    """Idempotently seed 150 Buy properties and dataset metadata."""
    return _seed_listings_session(
        db=db,
        payload=payload,
        purpose="buy",
        expected_purpose_count=EXPECTED_PROPERTY_COUNT,
    )


def seed_rentals_session(
    db: Session,
    payload: dict[str, Any],
) -> tuple[int, int, int]:
    """Idempotently seed 150 Rent properties and rental dataset metadata."""
    return _seed_listings_session(
        db=db,
        payload=payload,
        purpose="rent",
        expected_purpose_count=EXPECTED_RENTAL_COUNT,
    )


def run_seed(
    dataset_path: Path = DEFAULT_OUTPUT_PATH,
    seed: int = DEFAULT_SEED,
    regenerate: bool = False,
) -> tuple[int, int, int, str]:
    """Initialize schema, load Buy dataset, seed SQLite idempotently, and verify count."""
    init_db(engine)
    payload = load_or_generate_dataset(
        dataset_path=dataset_path,
        seed=seed,
        regenerate=regenerate,
    )
    with SessionLocal() as db:
        inserted, skipped, total = seed_properties_session(db, payload)
    sha256_hash = str(payload["metadata"]["sha256_hash"])
    return inserted, skipped, total, sha256_hash


def run_rental_seed(
    dataset_path: Path = DEFAULT_RENTAL_OUTPUT_PATH,
    seed: int = DEFAULT_RENTAL_SEED,
    regenerate: bool = False,
) -> tuple[int, int, int, str]:
    """Load synthetic Rent dataset, seed SQLite idempotently, and verify count."""
    init_db(engine)
    payload = load_or_generate_rental_dataset(
        dataset_path=dataset_path,
        seed=seed,
        regenerate=regenerate,
    )
    with SessionLocal() as db:
        inserted, skipped, total = seed_rentals_session(db, payload)
    sha256_hash = str(payload["metadata"]["sha256_hash"])
    return inserted, skipped, total, sha256_hash


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Idempotently seed PropMatch AI SQLite database with demo Buy & Rent listings."
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Path to raw Buy JSON dataset.",
    )
    parser.add_argument(
        "--rental-dataset",
        type=Path,
        default=DEFAULT_RENTAL_OUTPUT_PATH,
        help="Path to raw Rent JSON dataset.",
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--rental-seed", type=int, default=DEFAULT_RENTAL_SEED)
    parser.add_argument("--regenerate", action="store_true")
    parser.add_argument(
        "--with-rentals",
        action="store_true",
        help="Also generate/seed the 150 synthetic Rent listings.",
    )
    parser.add_argument(
        "--rentals-only",
        action="store_true",
        help="Seed only the 150 synthetic Rent listings.",
    )
    args = parser.parse_args()

    if not args.rentals_only:
        inserted, skipped, total, sha256_hash = run_seed(
            dataset_path=args.dataset,
            seed=args.seed,
            regenerate=args.regenerate,
        )
        print(
            f"Buy seeding complete: inserted={inserted}, skipped={skipped}, "
            f"total_buy={total}, sha256={sha256_hash}"
        )

    if args.with_rentals or args.rentals_only:
        r_ins, r_skip, r_total, r_hash = run_rental_seed(
            dataset_path=args.rental_dataset,
            seed=args.rental_seed,
            regenerate=args.regenerate,
        )
        print(
            f"Rent seeding complete: inserted={r_ins}, skipped={r_skip}, "
            f"total_rent={r_total}, sha256={r_hash}"
        )


if __name__ == "__main__":
    main()
