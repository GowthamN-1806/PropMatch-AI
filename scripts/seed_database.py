"""Idempotent SQLite database seeder for PropMatch AI.

Reads ``data/raw/dubai_properties_demo.json`` (generating it reproducibly if
missing or when ``--regenerate`` is supplied), initializes database tables,
seeds properties without creating duplicates, records dataset version/hash
metadata, and verifies that the final database holds exactly 150 properties.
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


def load_or_generate_dataset(
    dataset_path: Path = DEFAULT_OUTPUT_PATH,
    seed: int = DEFAULT_SEED,
    regenerate: bool = False,
) -> dict[str, Any]:
    """Load the raw synthetic dataset or generate it reproducibly."""
    if regenerate or not dataset_path.exists():
        return write_dataset(output_path=dataset_path, seed=seed)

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
    if len(properties) != EXPECTED_PROPERTY_COUNT:
        raise ValueError(
            f"Dataset must contain exactly {EXPECTED_PROPERTY_COUNT} properties, "
            f"found {len(properties)}."
        )
    return payload


def seed_properties_session(
    db: Session,
    payload: dict[str, Any],
) -> tuple[int, int, int]:
    """Idempotently seed properties and dataset metadata into a SQLAlchemy session.

    Returns ``(inserted_count, skipped_count, total_count)``.
    """
    properties_data: list[dict[str, Any]] = payload["properties"]
    metadata: dict[str, Any] = payload["metadata"]

    existing_ids = set(db.scalars(select(Property.id)).all())

    inserted_count = 0
    skipped_count = 0

    for item in properties_data:
        if item["id"] in existing_ids:
            skipped_count += 1
            continue
        db.add(Property(**item))
        existing_ids.add(item["id"])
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

    total_count = int(db.scalar(select(func.count(Property.id))) or 0)
    if total_count != EXPECTED_PROPERTY_COUNT:
        raise RuntimeError(
            f"Expected {EXPECTED_PROPERTY_COUNT} properties in database after seeding, "
            f"found {total_count}."
        )

    return inserted_count, skipped_count, total_count


def run_seed(
    dataset_path: Path = DEFAULT_OUTPUT_PATH,
    seed: int = DEFAULT_SEED,
    regenerate: bool = False,
) -> tuple[int, int, int, str]:
    """Initialize schema, load dataset, seed SQLite idempotently, and verify count."""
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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Idempotently seed PropMatch AI SQLite database with 150 demo properties."
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Path to raw JSON dataset.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help="Random seed if dataset needs to be generated.",
    )
    parser.add_argument(
        "--regenerate",
        action="store_true",
        help="Force regeneration of raw JSON dataset before seeding.",
    )
    args = parser.parse_args()

    inserted, skipped, total, sha256_hash = run_seed(
        dataset_path=args.dataset,
        seed=args.seed,
        regenerate=args.regenerate,
    )
    print(
        f"Database seeding complete: inserted={inserted}, skipped={skipped}, "
        f"total_properties={total}, sha256={sha256_hash}"
    )


if __name__ == "__main__":
    main()
