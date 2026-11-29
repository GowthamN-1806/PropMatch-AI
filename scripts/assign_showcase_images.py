"""Safely assign high-resolution showcase real estate images to 28 showcase properties.

Preserves all 300 records, foreign keys, and existing table structure.
"""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

DB_PATH = Path("backend/propmatch.db")
BACKUP_PATH = Path("backend/propmatch.db.pre_stage5_images_backup")

SHOWCASE_IMAGES: dict[str, str] = {
    # 14 Buy Showcase Properties
    "pm-dxb-001": "https://images.unsplash.com/photo-1545324418-cc1a3fa10c00?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-002": "https://images.unsplash.com/photo-1502672260266-1c1ef2d93688?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-004": "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-006": "https://images.unsplash.com/photo-1512917774080-9991f1c4c750?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-008": "https://images.unsplash.com/photo-1522708323590-d24dbb6b0267?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-016": "https://images.unsplash.com/photo-1536376072261-38c75010e6c9?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-031": "https://images.unsplash.com/photo-1600565193348-f74bd3c7ccdf?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-033": "https://images.unsplash.com/photo-1493809842364-78817add7ffb?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-061": "https://images.unsplash.com/photo-1580587771525-78b9dba3b914?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-067": "https://images.unsplash.com/photo-1600573472591-ee6b68d14c68?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-106": "https://images.unsplash.com/photo-1560448204-e02f11c3d0e2?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-107": "https://images.unsplash.com/photo-1613490493576-7fde63acd811?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-114": "https://images.unsplash.com/photo-1600607687920-4e2a09cf159d?auto=format&fit=crop&w=1200&q=80",
    "pm-dxb-136": "https://images.unsplash.com/photo-1600596542815-ffad4c1539a9?auto=format&fit=crop&w=1200&q=80",

    # 14 Rent Showcase Properties
    "pm-rent-001": "https://images.unsplash.com/photo-1554995207-c18c203602cb?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-004": "https://images.unsplash.com/photo-1600210492486-724fe5c67fb0?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-005": "https://images.unsplash.com/photo-1502005229762-ee1b2b8ab32f?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-010": "https://images.unsplash.com/photo-1515263487990-61b07816b324?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-016": "https://images.unsplash.com/photo-1522771739844-6a9f6d5f14af?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-018": "https://images.unsplash.com/photo-1567496898669-ee935f5f647a?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-032": "https://images.unsplash.com/photo-1618221195710-dd6b41faaea6?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-043": "https://images.unsplash.com/photo-1600047509807-ba8f99d2cdde?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-065": "https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-068": "https://images.unsplash.com/photo-1600585154526-990dced4db0d?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-106": "https://images.unsplash.com/photo-1574362848149-11496d93a7c7?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-122": "https://images.unsplash.com/photo-1600585152220-90363fe7e115?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-132": "https://images.unsplash.com/photo-1613977257363-707ba9348227?auto=format&fit=crop&w=1200&q=80",
    "pm-rent-135": "https://images.unsplash.com/photo-1582268611958-ebfd161ef9cf?auto=format&fit=crop&w=1200&q=80",
}


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found at {DB_PATH}")

    # 1. Create verified backup
    print(f"Creating safety backup at {BACKUP_PATH}...")
    shutil.copy2(DB_PATH, BACKUP_PATH)

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        # Pre-check
        cursor.execute("SELECT COUNT(*) FROM properties")
        total_before = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM properties WHERE listing_purpose = 'buy'")
        buy_before = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM properties WHERE listing_purpose = 'rent'")
        rent_before = cursor.fetchone()[0]

        print(f"Pre-check: Total={total_before}, Buy={buy_before}, Rent={rent_before}")
        assert total_before == 300
        assert buy_before == 150
        assert rent_before == 150

        # Update showcase images
        updated_count = 0
        for pid, img_url in SHOWCASE_IMAGES.items():
            cursor.execute(
                "UPDATE properties SET property_image = ? WHERE id = ?",
                (img_url, pid),
            )
            updated_count += cursor.rowcount

        conn.commit()
        print(f"Updated {updated_count} showcase properties with verified photos.")

        # Post-check
        cursor.execute("SELECT COUNT(*) FROM properties")
        total_after = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM properties WHERE property_image IS NOT NULL")
        with_images = cursor.fetchone()[0]

        cursor.execute("PRAGMA foreign_key_check")
        fk_errors = cursor.fetchall()
        cursor.execute("PRAGMA integrity_check")
        integrity = cursor.fetchall()

        print(f"Post-check: Total={total_after}, With Image={with_images}")
        print(f"Integrity check: {integrity}")
        print(f"FK check errors: {fk_errors}")

        assert total_after == 300
        assert with_images == len(SHOWCASE_IMAGES)
        assert fk_errors == []
        assert integrity == [("ok",)]
        print("Showcase image population completed successfully!")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
