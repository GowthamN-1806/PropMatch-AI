"""Safe, transactional SQLite migration for Buy & Rent dual-purpose schema.

Creates a verified pre-migration SQLite backup, disables PRAGMA foreign_keys
outside the transaction, rebuilds ``properties`` to allow nullable Buy-only
columns while adding ``listing_purpose`` and rental lease attributes, preserves
all existing 150 Buy rows and indexes, re-enables foreign keys, verifies
PRAGMA integrity_check and PRAGMA foreign_key_check, and supports full rollback.
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = REPO_ROOT / "backend" / "propmatch.db"
DEFAULT_BACKUP_SUFFIX = ".pre_buy_rent.bak"

_EXISTING_BUY_COLUMNS = (
    "id",
    "title",
    "community",
    "location",
    "property_type",
    "bedrooms",
    "bathrooms",
    "price_aed",
    "size_sqft",
    "metro_distance_m",
    "nearby_facilities",
    "lifestyle_description",
    "noise_level",
    "rental_yield",
    "estimated_annual_rent",
    "service_charge",
    "investment_category",
    "property_image",
    "is_demo_data",
    "created_at",
    "updated_at",
)

_PROPERTIES_V2_DDL = """
CREATE TABLE properties_v2 (
    id VARCHAR(64) NOT NULL PRIMARY KEY,
    listing_purpose VARCHAR(16) NOT NULL DEFAULT 'buy',
    title VARCHAR(200) NOT NULL,
    community VARCHAR(100) NOT NULL,
    location VARCHAR(255) NOT NULL,
    property_type VARCHAR(50) NOT NULL,
    bedrooms INTEGER NOT NULL,
    bathrooms INTEGER NOT NULL,
    price_aed INTEGER,
    size_sqft INTEGER NOT NULL,
    metro_distance_m INTEGER NOT NULL,
    nearby_facilities JSON NOT NULL,
    lifestyle_description TEXT NOT NULL,
    noise_level VARCHAR(30) NOT NULL,
    rental_yield FLOAT,
    estimated_annual_rent INTEGER,
    service_charge FLOAT,
    investment_category VARCHAR(60),
    monthly_rent INTEGER,
    annual_rent INTEGER,
    lease_duration_type VARCHAR(20),
    minimum_lease_months INTEGER,
    maximum_lease_months INTEGER,
    furnishing_status VARCHAR(24),
    payment_frequency VARCHAR(20),
    property_image VARCHAR(255),
    is_demo_data BOOLEAN NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_properties_bedrooms_non_negative CHECK (bedrooms >= 0),
    CONSTRAINT ck_properties_bathrooms_positive CHECK (bathrooms >= 1),
    CONSTRAINT ck_properties_size_positive CHECK (size_sqft > 0),
    CONSTRAINT ck_properties_metro_non_negative CHECK (metro_distance_m >= 0),
    CONSTRAINT ck_properties_valid_listing_purpose CHECK (listing_purpose IN ('buy', 'rent')),
    CONSTRAINT ck_properties_price_positive CHECK (price_aed IS NULL OR price_aed > 0),
    CONSTRAINT ck_properties_yield_non_negative CHECK (rental_yield IS NULL OR rental_yield >= 0),
    CONSTRAINT ck_properties_annual_rent_non_negative CHECK (estimated_annual_rent IS NULL OR estimated_annual_rent >= 0),
    CONSTRAINT ck_properties_service_charge_non_negative CHECK (service_charge IS NULL OR service_charge >= 0),
    CONSTRAINT ck_properties_monthly_rent_positive CHECK (monthly_rent IS NULL OR monthly_rent > 0),
    CONSTRAINT ck_properties_annual_contract_rent_positive CHECK (annual_rent IS NULL OR annual_rent > 0),
    CONSTRAINT ck_properties_valid_lease_duration_type CHECK (lease_duration_type IS NULL OR lease_duration_type IN ('short_term', 'long_term', 'flexible')),
    CONSTRAINT ck_properties_valid_furnishing_status CHECK (furnishing_status IS NULL OR furnishing_status IN ('furnished', 'semi_furnished', 'unfurnished')),
    CONSTRAINT ck_properties_valid_payment_frequency CHECK (payment_frequency IS NULL OR payment_frequency IN ('monthly', 'quarterly', 'semi_annual', 'annual')),
    CONSTRAINT ck_properties_min_lease_positive CHECK (minimum_lease_months IS NULL OR minimum_lease_months >= 1),
    CONSTRAINT ck_properties_max_lease_valid CHECK (maximum_lease_months IS NULL OR (minimum_lease_months IS NOT NULL AND maximum_lease_months >= minimum_lease_months)),
    CONSTRAINT ck_properties_buy_integrity CHECK (
        (listing_purpose != 'buy') OR (
            price_aed IS NOT NULL AND rental_yield IS NOT NULL AND
            estimated_annual_rent IS NOT NULL AND service_charge IS NOT NULL AND
            investment_category IS NOT NULL AND
            monthly_rent IS NULL AND annual_rent IS NULL AND
            lease_duration_type IS NULL AND minimum_lease_months IS NULL AND
            maximum_lease_months IS NULL AND furnishing_status IS NULL AND
            payment_frequency IS NULL
        )
    ),
    CONSTRAINT ck_properties_rent_integrity CHECK (
        (listing_purpose != 'rent') OR (
            price_aed IS NULL AND
            (monthly_rent IS NOT NULL OR annual_rent IS NOT NULL) AND
            lease_duration_type IS NOT NULL AND minimum_lease_months IS NOT NULL AND
            maximum_lease_months IS NOT NULL AND furnishing_status IS NOT NULL AND
            payment_frequency IS NOT NULL
        )
    )
);
"""

_INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS ix_properties_listing_purpose ON properties (listing_purpose)",
    "CREATE INDEX IF NOT EXISTS ix_properties_community ON properties (community)",
    "CREATE INDEX IF NOT EXISTS ix_properties_property_type ON properties (property_type)",
    "CREATE INDEX IF NOT EXISTS ix_properties_bedrooms ON properties (bedrooms)",
    "CREATE INDEX IF NOT EXISTS ix_properties_price_aed ON properties (price_aed)",
    "CREATE INDEX IF NOT EXISTS ix_properties_investment_category ON properties (investment_category)",
    "CREATE INDEX IF NOT EXISTS ix_properties_community_type_price ON properties (community, property_type, price_aed)",
    "CREATE INDEX IF NOT EXISTS ix_properties_bedrooms_price ON properties (bedrooms, price_aed)",
    "CREATE INDEX IF NOT EXISTS ix_properties_purpose_community_type ON properties (listing_purpose, community, property_type)",
    "CREATE INDEX IF NOT EXISTS ix_properties_purpose_rent_monthly ON properties (listing_purpose, monthly_rent)",
    "CREATE INDEX IF NOT EXISTS ix_properties_purpose_rent_annual ON properties (listing_purpose, annual_rent)",
)


def create_verified_backup(db_path: Path, backup_path: Path) -> Path:
    """Create a consistent SQLite hot backup and run PRAGMA integrity_check on it."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    backup_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as src, sqlite3.connect(backup_path) as dst:
        src.backup(dst)
        check_rows = dst.execute("PRAGMA integrity_check").fetchall()
    if check_rows != [("ok",)]:
        raise RuntimeError(f"Backup integrity check failed: {check_rows}")
    return backup_path


def rollback_sqlite_migration(db_path: Path, backup_path: Path) -> dict[str, Any]:
    """Restore the SQLite database from a verified pre-migration backup."""
    if not backup_path.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_path}")

    with sqlite3.connect(backup_path) as src, sqlite3.connect(db_path) as dst:
        src.backup(dst)
        integrity = dst.execute("PRAGMA integrity_check").fetchall()
        dst.execute("PRAGMA foreign_keys = ON")
        fk_check = dst.execute("PRAGMA foreign_key_check").fetchall()
        prop_count = dst.execute("SELECT COUNT(*) FROM properties").fetchone()[0]

    if integrity != [("ok",)] or fk_check:
        raise RuntimeError(f"Rollback verification failed: integrity={integrity}, fk={fk_check}")

    return {
        "status": "rolled_back",
        "restored_from": str(backup_path),
        "property_count": int(prop_count),
        "integrity_check": "ok",
        "foreign_key_violations": 0,
    }


def migrate_sqlite_buy_rent(
    db_path: Path = DEFAULT_DB_PATH,
    backup_path: Path | None = None,
) -> dict[str, Any]:
    """Safely migrate an existing SQLite properties table to support Buy and Rent."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    resolved_backup = backup_path or Path(f"{db_path}{DEFAULT_BACKUP_SUFFIX}")

    # Check schema state BEFORE creating backup so an idempotent re-run never overwrites
    # the original pre-migration backup snapshot.
    check_conn = sqlite3.connect(db_path, isolation_level=None)
    try:
        cols = [row[1] for row in check_conn.execute("PRAGMA table_info(properties)").fetchall()]
        if "listing_purpose" in cols:
            check_conn.execute("PRAGMA foreign_keys = ON")
            integrity = check_conn.execute("PRAGMA integrity_check").fetchall()
            fk_check = check_conn.execute("PRAGMA foreign_key_check").fetchall()
            buy_count = check_conn.execute(
                "SELECT COUNT(*) FROM properties WHERE listing_purpose = 'buy'"
            ).fetchone()[0]
            rent_count = check_conn.execute(
                "SELECT COUNT(*) FROM properties WHERE listing_purpose = 'rent'"
            ).fetchone()[0]
            return {
                "status": "already_migrated",
                "backup_path": str(resolved_backup) if resolved_backup.exists() else None,
                "buy_count": int(buy_count),
                "rent_count": int(rent_count),
                "integrity_check": integrity[0][0] if integrity else "unknown",
                "foreign_key_violations": len(fk_check),
            }
    finally:
        check_conn.close()

    create_verified_backup(db_path, resolved_backup)
    conn = sqlite3.connect(db_path, isolation_level=None)
    try:

        pre_props = int(conn.execute("SELECT COUNT(*) FROM properties").fetchone()[0])
        pre_feedback = int(conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0])
        pre_chunks = int(conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])

        # PRAGMA foreign_keys must be set BEFORE entering a transaction in SQLite.
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("BEGIN")
        try:
            conn.execute("DROP TABLE IF EXISTS properties_v2")
            conn.execute(_PROPERTIES_V2_DDL)

            col_csv = ", ".join(_EXISTING_BUY_COLUMNS)
            conn.execute(
                f"INSERT INTO properties_v2 ({col_csv}, listing_purpose) "
                f"SELECT {col_csv}, 'buy' FROM properties"
            )
            copied_count = int(
                conn.execute("SELECT COUNT(*) FROM properties_v2").fetchone()[0]
            )
            if copied_count != pre_props:
                raise RuntimeError(
                    f"Row count mismatch during copy: expected {pre_props}, got {copied_count}"
                )

            conn.execute("DROP TABLE properties")
            conn.execute("ALTER TABLE properties_v2 RENAME TO properties")
            for idx_sql in _INDEX_STATEMENTS:
                conn.execute(idx_sql)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.execute("PRAGMA foreign_keys = ON")

        integrity = conn.execute("PRAGMA integrity_check").fetchall()
        fk_violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        if integrity != [("ok",)]:
            raise RuntimeError(f"Post-migration PRAGMA integrity_check failed: {integrity}")
        if fk_violations:
            raise RuntimeError(f"Post-migration PRAGMA foreign_key_check failed: {fk_violations}")

        post_buy = int(
            conn.execute(
                "SELECT COUNT(*) FROM properties "
                "WHERE listing_purpose = 'buy' AND price_aed IS NOT NULL "
                "AND monthly_rent IS NULL AND annual_rent IS NULL"
            ).fetchone()[0]
        )
        post_feedback = int(conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0])
        post_chunks = int(conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])
        post_indexes = [
            row[1] for row in conn.execute("PRAGMA index_list(properties)").fetchall()
        ]

        if post_buy != pre_props:
            raise RuntimeError(
                f"Buy integrity mismatch after migration: expected {pre_props}, got {post_buy}"
            )
        if post_feedback != pre_feedback or post_chunks != pre_chunks:
            raise RuntimeError("Dependent table counts changed unexpectedly during migration.")

        return {
            "status": "migrated",
            "backup_path": str(resolved_backup),
            "buy_count": post_buy,
            "rent_count": 0,
            "feedback_count": post_feedback,
            "chunks_count": post_chunks,
            "index_count": len(post_indexes),
            "integrity_check": "ok",
            "foreign_key_violations": 0,
        }
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Safely migrate SQLite properties table for Buy & Rent support."
    )
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--backup-path", type=Path, default=None)
    parser.add_argument(
        "--rollback",
        action="store_true",
        help="Restore database from pre-migration backup instead of migrating.",
    )
    args = parser.parse_args()

    resolved_backup = args.backup_path or Path(f"{args.db_path}{DEFAULT_BACKUP_SUFFIX}")
    if args.rollback:
        result = rollback_sqlite_migration(args.db_path, resolved_backup)
    else:
        result = migrate_sqlite_buy_rent(args.db_path, resolved_backup)

    import json

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
